"""
Graph nodes. Thin adapters: read typed objects out of the state dict, call
the tested agent function, write plain dicts back.

Each parallel node writes only its own key, so LangGraph needs no reducers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from src.agents.budget import compute_cost
from src.agents.flight_agent import run_flight_agent
from src.agents.hotel_agent import run_hotel_agent
from src.agents.itinerary_agent import build_facts, write_itinerary
from src.agents.journey_agent import run_journey_agent
from src.agents.parse_request import LLMFn, parse_trip_request
from src.agents.render import (
    render_confidence,
    render_cost,
    render_flights,
    render_hotels,
    render_journey,
    render_weather,
)
from src.agents.weather_agent import run_weather_agent
from src.domain.journey import JourneyData
from src.domain.models import (
    AgentResult,
    CostBreakdown,
    FlightData,
    HotelOption,
    TripRequest,
    WeatherData,
)
from src.domain.serde import from_dict, to_dict
from src.providers.base import Providers
from src.utils.async_utils import run_async


@dataclass
class Deps:
    providers: Providers
    llm: LLMFn


class _CountingLLM:
    def __init__(self, llm: LLMFn):
        self._llm = llm
        self.calls = 0

    def __call__(self, system: str, user: str) -> str:
        self.calls += 1
        return self._llm(system, user)


# =========================
# State <-> typed objects
# =========================

def _request(state: dict) -> Optional[TripRequest]:
    return from_dict(TripRequest, state["request"]) if state.get("request") else None


def _skipped(reason: str) -> dict:
    return to_dict(AgentResult("skipped", None, [reason], 0))


def load_result(raw: Optional[dict], data_type) -> Optional[AgentResult]:
    if not raw:
        return None

    return AgentResult(
        status=raw["status"],
        data=from_dict(data_type, raw.get("data")),
        errors=list(raw.get("errors", [])),
        duration_ms=int(raw.get("duration_ms", 0)),
    )


def _needs_input(state: dict) -> bool:
    return bool(state.get("clarification")) or not state.get("request")


# =========================
# Node factory
# =========================

def make_nodes(deps: Deps) -> dict[str, Callable[[dict], dict]]:
    providers = deps.providers

    def parse_request(state: dict) -> dict:
        llm = _CountingLLM(deps.llm)

        outcome = parse_trip_request(
            state["user_query"], llm, providers.directory, providers.today(),
            places=providers.places,
        )

        return {
            "request": to_dict(outcome.request),
            "clarification": outcome.clarification,
            "warnings": list(outcome.warnings),
            "llm_calls": state.get("llm_calls", 0) + llm.calls,
        }

    def flight_agent(state: dict) -> dict:
        if _needs_input(state):
            return {"flights": _skipped("Waiting for trip details.")}

        return {"flights": to_dict(run_async(run_flight_agent(_request(state), providers)))}

    def hotel_agent(state: dict) -> dict:
        if _needs_input(state):
            return {"hotels": _skipped("Waiting for trip details.")}

        return {"hotels": to_dict(run_async(run_hotel_agent(_request(state), providers)))}

    def weather_agent(state: dict) -> dict:
        if _needs_input(state):
            return {"weather": _skipped("Waiting for trip details.")}

        return {"weather": to_dict(run_async(run_weather_agent(_request(state), providers)))}

    def journey_agent(state: dict) -> dict:
        if _needs_input(state):
            return {"journey": _skipped("Waiting for trip details.")}

        return {"journey": to_dict(run_async(run_journey_agent(_request(state), providers)))}

    def budget(state: dict) -> dict:
        if _needs_input(state):
            return {"cost": None}

        flights = load_result(state.get("flights"), FlightData)
        hotels = load_result(state.get("hotels"), list[HotelOption])

        request = _request(state)
        origin_country = None

        if request.origin:
            origin = providers.directory.resolve(request.origin)
            origin_country = origin.airport.country if origin.airport else None

        cost = compute_cost(
            request,
            flights.data if flights else None,
            hotels.data if hotels else None,
            origin_country=origin_country,
        )

        return {"cost": to_dict(cost)}

    def itinerary(state: dict) -> dict:
        if _needs_input(state):
            return {"itinerary": "", "itinerary_removed": 0}

        request = _request(state)
        flights = load_result(state.get("flights"), FlightData)
        hotels = load_result(state.get("hotels"), list[HotelOption])
        weather = load_result(state.get("weather"), WeatherData)
        journey = load_result(state.get("journey"), JourneyData)
        cost = from_dict(CostBreakdown, state.get("cost"))

        facts = build_facts(
            request,
            flights.data if flights else None,
            hotels.data if hotels else None,
            weather.data if weather else None,
            cost,
            journey.data if journey else None,
        )

        llm = _CountingLLM(deps.llm)
        warnings = list(state.get("warnings", []))

        try:
            text, report = write_itinerary(request, facts, llm)
            removed = report.count
        except Exception as error:  # noqa: BLE001 - a writer failure must not kill the plan
            text = ""
            removed = 0
            warnings.append(f"The itinerary could not be written: {error}")

        return {
            "itinerary": text,
            "itinerary_removed": removed,
            "warnings": warnings,
            "llm_calls": state.get("llm_calls", 0) + llm.calls,
        }

    def final(state: dict) -> dict:
        if _needs_input(state):
            ans = state.get("clarification") or "Tell me where you want to go and for how many days."
            is_rec = "Top Recommended Travel Destinations" in ans
            return {
                "answer": ans,
                "plan_status": "recommendation" if is_rec else "needs_input",
                "request": state.get("request"),
                "cost": None,
                "destination": None,
                "duration_days": None,
                "travellers": None,
            }

        flights = load_result(state.get("flights"), FlightData)
        hotels = load_result(state.get("hotels"), list[HotelOption])
        weather = load_result(state.get("weather"), WeatherData)
        journey = load_result(state.get("journey"), JourneyData)
        cost = from_dict(CostBreakdown, state.get("cost"))
        warnings = list(state.get("warnings", []))

        journey_md = render_journey(journey, journey.data if journey else None)
        flight_md = render_flights(flights, flights.data if flights else None)
        hotel_md = render_hotels(hotels, hotels.data if hotels else None)
        weather_md = render_weather(weather, weather.data if weather else None)
        cost_md = render_cost(cost)
        confidence_md = render_confidence(
            flights, hotels, weather, state.get("itinerary_removed", 0), warnings, journey
        )

        itinerary_text = state.get("itinerary") or (
            "## Day-by-Day Itinerary\n\nThe written itinerary could not be generated this time. "
            "The data sections below are still valid."
        )

        sections = [itinerary_text, journey_md, flight_md, hotel_md, weather_md, cost_md, confidence_md]
        answer = "\n\n---\n\n".join(section for section in sections if section)

        # "skipped" with no errors means "not applicable here", which is fine.
        def settled(r) -> bool:
            return r is not None and (r.status == "ok" or (r.status == "skipped" and not r.errors))

        clean = all(settled(r) for r in (flights, hotels, weather, journey)) and bool(state.get("itinerary"))

        req = _request(state)
        dest = req.primary_destination if req else None
        pax = req.travellers if req else 1
        days = req.duration_days if req else 1

        return {
            "answer": answer,
            "flight_results": flight_md,
            "hotel_results": hotel_md,
            "weather_results": weather_md,
            "journey_results": journey_md,
            "plan_status": "complete" if clean else "partial",
            "request": state.get("request"),
            "cost": state.get("cost"),
            "destination": dest,
            "duration_days": days,
            "travellers": pax,
        }

    return {
        "parse_request": parse_request,
        "flight_agent": flight_agent,
        "hotel_agent": hotel_agent,
        "weather_agent": weather_agent,
        "journey_agent": journey_agent,
        "budget": budget,
        "itinerary": itinerary,
        "final": final,
    }
