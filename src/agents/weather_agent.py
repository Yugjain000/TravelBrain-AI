"""Weather agent: forecast for the trip dates, or an honest note when there is none."""

from __future__ import annotations

import time

from src.domain.errors import ProviderError
from src.domain.models import AgentResult, TripRequest, WeatherData
from src.providers.base import Providers
from src.providers.resilience import guarded_call


async def run_weather_agent(request: TripRequest, providers: Providers) -> AgentResult:
    started = time.monotonic()

    def result(status, data, errors):
        return AgentResult(status, data, errors, int((time.monotonic() - started) * 1000))

    destination_name = request.primary_destination

    if not destination_name:
        return result("skipped", None, ["No destination was given."])

    curated = providers.places.resolve(destination_name) if providers.places else None

    if curated:
        place_name, lat, lon = curated.name, curated.lat, curated.lon
    else:
        resolution = providers.directory.resolve(destination_name)

        if resolution.status != "exact":
            return result("failed", None, [f"Could not locate the destination: {resolution.note}"])

        place_name, lat, lon = resolution.airport.city, resolution.airport.lat, resolution.airport.lon

    provider = providers.weather

    if provider is None:
        return result("failed", None, ["No weather provider is configured."])

    try:
        data: WeatherData = await guarded_call(
            f"weather:{provider.name}",
            lambda: provider.get_weather(
                place_name,
                lat,
                lon,
                request.start_date,
                request.end_date,
                providers.today(),
            ),
            timeout=providers.timeout_seconds,
            retries=providers.retries,
            breaker=providers.breaker(f"weather:{provider.name}"),
        )
    except ProviderError as error:
        return result("failed", None, [f"Weather lookup failed: {error}"])

    if request.start_date and request.end_date and not data.days:
        reasons = list(data.notes) or [
            "No forecast is available for your travel dates (forecasts only reach a few days ahead)."
        ]

        return result("partial", data, reasons)

    return result("ok", data, [])
