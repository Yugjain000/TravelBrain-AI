"""
OpenWeather adapter.

Uses the free 5-day / 3-hour forecast, so it can only describe the next
~5 days. For trip dates beyond that it says so instead of guessing; typical
climate for the month is a later phase.

NOTE: written from OpenWeather's documented response shape and unit-tested
against sample payloads, not yet run against the live API. OpenWeather takes
the key as a query parameter, so URLs must never be logged.
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from src.domain.errors import NotConfigured, ProviderError
from src.domain.models import SourceInfo, WeatherData, WeatherDay

BASE_URL = "https://api.openweathermap.org/data/2.5"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# (url, params, timeout) -> (status_code, parsed_json)
HttpGet = Callable[[str, dict, float], "tuple[int, Any]"]


def load_climate(path: Optional[Path] = None) -> dict:
    """Load monthly climate averages for when travel dates are beyond 5-day forecast reach."""
    file_path = path or (DATA_DIR / "climate.json")
    if not file_path.exists():
        return {}

    with open(file_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    return data.get("places", {})


def _requests_get(url: str, params: dict, timeout: float):
    import requests  # imported lazily so tests need no third-party packages

    response = requests.get(url, params=params, timeout=timeout)

    try:
        payload = response.json()
    except ValueError:
        payload = None

    return response.status_code, payload


class OpenWeatherProvider:
    name = "openweather"

    def __init__(
        self,
        api_key: Optional[str],
        http_get: HttpGet = _requests_get,
        climate_table: Optional[dict] = None,
    ):
        self._api_key = api_key
        self._http_get = http_get
        self._climate_table = climate_table

    async def _get(self, path: str, params: dict) -> Any:
        if not self._api_key:
            raise NotConfigured("OPENWEATHER_API_KEY is not set.")

        query = {**params, "appid": self._api_key, "units": "metric"}

        status, payload = await asyncio.to_thread(
            self._http_get, f"{BASE_URL}/{path}", query, 10.0
        )

        if status == 200 and isinstance(payload, dict):
            return payload

        message = payload.get("message") if isinstance(payload, dict) else None
        transient = status == 429 or status >= 500

        # Deliberately no URL in the message: it contains the API key.
        raise ProviderError(
            f"OpenWeather returned HTTP {status}" + (f": {message}" if message else ""),
            transient=transient,
        )

    def _climate_days(self, place: str, start: date, end: date) -> list[WeatherDay]:
        if not self._climate_table:
            return []

        key = place.lower().strip()
        entry = self._climate_table.get(key)
        if not entry:
            for k, v in self._climate_table.items():
                if k in key or key in k:
                    entry = v
                    break

        if not entry or "months" not in entry:
            return []

        months = entry["months"]
        days = []
        cur = start
        while cur <= end:
            m_key = str(cur.month)
            if m_key in months:
                row = months[m_key]
                days.append(
                    WeatherDay(
                        day=cur,
                        summary=f"{row[2]} (climate average)",
                        temp_min_c=float(row[0]),
                        temp_max_c=float(row[1]),
                        precip_chance=float(row[3]) if row[3] is not None else None,
                        kind="climate_average",
                    )
                )
            cur += timedelta(days=1)

        return days

    async def get_weather(
        self,
        place: str,
        lat: float,
        lon: float,
        start: Optional[date],
        end: Optional[date],
        today: date,
    ) -> WeatherData:
        now = datetime.now(timezone.utc)
        source = SourceInfo(provider=self.name, fetched_at=now)
        coords = {"lat": lat, "lon": lon}

        if start and end and (start - today).days > 5:
            climate_days = self._climate_days(place, start, end)
            if climate_days:
                return WeatherData(
                    place=place,
                    days=climate_days,
                    current=WeatherDay(
                        day=today,
                        summary=f"{climate_days[0].summary}",
                        temp_min_c=climate_days[0].temp_min_c,
                        temp_max_c=climate_days[0].temp_max_c,
                        precip_chance=climate_days[0].precip_chance,
                        kind="climate_average",
                    ),
                    notes=[
                        f"Live forecast is not yet available for your travel dates (starts in {(start - today).days} days). "
                        "Showing typical monthly climate averages instead."
                    ],
                    source=source,
                )

        forecast = await self._get("forecast", coords)
        current_payload = await self._get("weather", coords)

        daily = parse_forecast(forecast)
        notes: list[str] = []

        if start and end:
            days = [d for d in daily if start <= d.day <= end]

            if not days:
                last = max((d.day for d in daily), default=None)
                reach = f" (the forecast reaches {last.isoformat()})" if last else ""
                climate_days = self._climate_days(place, start, end)
                if climate_days:
                    days = climate_days
                    notes.append(
                        f"Live forecast is not yet available for your travel dates{reach}. "
                        "Showing typical monthly climate averages instead."
                    )
                else:
                    notes.append(
                        "No forecast is available for your travel dates"
                        f"{reach}. Check again closer to departure."
                    )
            elif len(days) < (end - start).days + 1:
                last_forecast_day = max(d.day for d in days)
                missing_start = last_forecast_day + timedelta(days=1)
                climate_days = self._climate_days(place, missing_start, end)
                if climate_days:
                    covered = len(days)
                    days.extend(climate_days)
                    notes.append(
                        f"Forecast covers {covered} of your "
                        f"{(end - start).days + 1} travel days; typical monthly climate averages are used for the rest."
                    )
                else:
                    notes.append(
                        f"Forecast covers {len(days)} of your "
                        f"{(end - start).days + 1} travel days; the rest is too far ahead."
                    )
        else:
            days = []
            notes.append(
                "No travel dates were given, so only current conditions are shown."
            )

        return WeatherData(
            place=place,
            days=days,
            current=parse_current(current_payload, today),
            source=source,
            notes=notes,
        )


def parse_forecast(payload: dict) -> list[WeatherDay]:
    """Collapse 3-hourly entries into one summary per calendar day (UTC)."""

    buckets: dict[date, list[dict]] = {}

    for item in payload.get("list", []) or []:
        try:
            day = datetime.strptime(item["dt_txt"], "%Y-%m-%d %H:%M:%S").date()
            item["main"]["temp"]  # noqa: B018 - validate shape
        except (KeyError, TypeError, ValueError):
            continue

        buckets.setdefault(day, []).append(item)

    days = []

    for day in sorted(buckets):
        items = buckets[day]
        temps_min = [i["main"].get("temp_min", i["main"]["temp"]) for i in items]
        temps_max = [i["main"].get("temp_max", i["main"]["temp"]) for i in items]
        descriptions = [
            i["weather"][0]["description"]
            for i in items
            if i.get("weather") and i["weather"][0].get("description")
        ]
        pops = [i["pop"] for i in items if isinstance(i.get("pop"), (int, float))]

        days.append(
            WeatherDay(
                day=day,
                summary=Counter(descriptions).most_common(1)[0][0] if descriptions else "no description",
                temp_min_c=round(min(temps_min), 1),
                temp_max_c=round(max(temps_max), 1),
                precip_chance=round(max(pops), 2) if pops else None,
                kind="forecast",
            )
        )

    return days


def parse_current(payload: dict, today: date) -> Optional[WeatherDay]:
    try:
        temp = float(payload["main"]["temp"])
        description = payload["weather"][0]["description"]
    except (KeyError, IndexError, TypeError, ValueError):
        return None

    return WeatherDay(today, description, round(temp, 1), round(temp, 1), None, "current")
