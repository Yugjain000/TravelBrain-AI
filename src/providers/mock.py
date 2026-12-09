"""
Sample-data providers for demos and tests.

Everything these return is fabricated and carries provider "mock", which
the renderer shows as "SAMPLE DATA". They exist so the whole pipeline can
run, and be tested, with no API keys and no network.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from src.domain.models import (
    Airport,
    FlightOffer,
    HotelOption,
    Money,
    SourceInfo,
    WeatherData,
    WeatherDay,
)

_FIXED_NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def _source(note: str) -> SourceInfo:
    return SourceInfo(provider="mock", fetched_at=_FIXED_NOW, note=note)


def _seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()
    return int(digest[:8], 16)


class MockFlightProvider:
    name = "mock"

    async def search_offers(
        self,
        origin: Airport,
        destination: Airport,
        depart: date,
        return_date: Optional[date],
        travellers: int,
    ) -> list[FlightOffer]:
        seed = _seed(origin.iata, destination.iata)
        base = 300 + seed % 500
        offers = []

        for index, (airline, stops) in enumerate([("Sample Air", 0), ("Demo Airways", 1)]):
            departs = datetime.combine(depart, datetime.min.time()) + timedelta(hours=7 + 4 * index)
            duration = 420 + 150 * stops + seed % 60

            offers.append(
                FlightOffer(
                    airline=airline,
                    flight_numbers=[f"SA{100 + index}"],
                    departs_at=departs,
                    arrives_at=departs + timedelta(minutes=duration),
                    duration_minutes=duration,
                    stops=stops,
                    price=Money(Decimal(base + 80 * index), "USD"),
                    booking_url=None,
                    source=_source("Fabricated sample fare"),
                )
            )

        return offers


class MockHotelProvider:
    name = "mock"

    async def search(
        self,
        destination: str,
        check_in: Optional[date],
        check_out: Optional[date],
        travellers: int,
        tier: Optional[str],
    ) -> list[HotelOption]:
        return [
            HotelOption(
                name=f"Sample Hotel {destination} {label}",
                url=None,
                snippet="Fabricated sample listing.",
                nightly_price=Money(Decimal(price), "USD"),
                rating=rating,
                area="City centre",
                kind="listing",
                source=_source("Fabricated sample hotel"),
            )
            for label, price, rating in [("Central", 110, 8.4), ("Garden", 85, 7.9)]
        ]


class MockWeatherProvider:
    name = "mock"

    async def get_weather(
        self,
        place: str,
        lat: float,
        lon: float,
        start: Optional[date],
        end: Optional[date],
        today: date,
    ) -> WeatherData:
        days = []

        if start and end:
            current = max(start, today)

            while current <= min(end, today + timedelta(days=4)):
                days.append(
                    WeatherDay(
                        day=current,
                        summary="partly cloudy (sample)",
                        temp_min_c=14.0,
                        temp_max_c=22.0,
                        precip_chance=0.2,
                        kind="forecast",
                    )
                )
                current += timedelta(days=1)

        return WeatherData(
            place=place,
            days=days,
            current=WeatherDay(today, "clear (sample)", 16.0, 16.0, None, "current"),
            source=_source("Fabricated sample weather"),
        )
