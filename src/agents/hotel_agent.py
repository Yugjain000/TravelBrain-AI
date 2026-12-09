"""Hotel agent: asks the hotel provider, never invents a property or price."""

from __future__ import annotations

import time
from datetime import timedelta

from src.domain.errors import ProviderError
from src.domain.models import AgentResult, TripRequest
from src.providers.base import Providers
from src.providers.resilience import guarded_call


async def run_hotel_agent(request: TripRequest, providers: Providers) -> AgentResult:
    started = time.monotonic()

    def result(status, data, errors):
        return AgentResult(status, data, errors, int((time.monotonic() - started) * 1000))

    destination = request.primary_destination

    if not destination:
        return result("skipped", None, ["No destination was given."])

    provider = providers.hotels

    if provider is None:
        return result("failed", [], ["No hotel provider is configured."])

    check_in = request.start_date
    check_out = request.end_date

    if check_in and not check_out and request.nights:
        check_out = check_in + timedelta(days=request.nights)

    try:
        options = await guarded_call(
            f"hotels:{provider.name}",
            lambda: provider.search(
                destination, check_in, check_out, request.travellers, request.budget_tier
            ),
            timeout=providers.timeout_seconds,
            retries=providers.retries,
            breaker=providers.breaker(f"hotels:{provider.name}"),
        )
    except ProviderError as error:
        return result("failed", [], [f"Hotel search failed: {error}"])

    if not options:
        return result("partial", [], ["The hotel search returned nothing."])

    return result("ok", options, [])
