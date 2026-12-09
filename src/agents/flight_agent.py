"""
Flight agent.

What is real here: the origin/destination airports (deterministic lookup)
and, when a provider is configured, live offers. What is never produced:
fares written by a language model. With no provider the result is explicit
about it.
"""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Optional

from src.domain.errors import ProviderError
from src.domain.models import AgentResult, FlightData, RouteInfo, TripRequest
from src.providers.base import Providers
from src.providers.resilience import guarded_call


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


async def run_flight_agent(request: TripRequest, providers: Providers) -> AgentResult:
    started = time.monotonic()
    notes: list[str] = []

    def result(status: str, data: Optional[FlightData], errors: list[str]) -> AgentResult:
        return AgentResult(status, data, errors, _elapsed_ms(started))

    destination_name = request.primary_destination

    if not destination_name:
        return result("skipped", None, ["No destination was given."])

    if providers.places and providers.places.resolve(destination_name):
        # Not an error: the journey agent covers curated Indian places.
        return result("skipped", None, [])

    if not request.origin:
        return result(
            "skipped",
            None,
            ["No departure city was given, so no flights were searched."],
        )

    origin = providers.directory.resolve(request.origin)
    destination = providers.directory.resolve(destination_name)

    problems = []

    for label, resolution in (("departure", origin), ("destination", destination)):
        if resolution.status != "exact":
            problems.append(f"Could not pin down the {label} airport: {resolution.note}")

    if problems:
        return result("failed", None, problems)

    route = RouteInfo(
        origin=origin.airport,
        destination=destination.airport,
        origin_alternates=origin.alternates,
        destination_alternates=destination.alternates,
    )

    if len(request.destinations) > 1:
        notes.append(
            f"Flights were searched for {destination_name} only; "
            "multi-city routing is not part of this version."
        )

    data = FlightData(route=route, notes=notes)

    if providers.flights is None:
        return result(
            "partial",
            data,
            ["Live fares are unavailable: no flight provider is configured."],
        )

    if not request.start_date:
        return result(
            "partial",
            data,
            ["A specific departure date is needed to search fares."],
        )

    return_date = request.end_date
    provider = providers.flights

    try:
        offers = await guarded_call(
            f"flights:{provider.name}",
            lambda: provider.search_offers(
                route.origin,
                route.destination,
                request.start_date,
                return_date,
                request.travellers,
            ),
            timeout=providers.timeout_seconds,
            retries=providers.retries,
            breaker=providers.breaker(f"flights:{provider.name}"),
        )
    except ProviderError as error:
        return result("partial", data, [f"Live fares are unavailable: {error}"])

    offers = sorted(offers, key=lambda offer: offer.price.amount)
    data.offers = offers

    if not offers:
        return result("partial", data, ["The flight provider returned no offers for this route and date."])

    return result("ok", data, [])
