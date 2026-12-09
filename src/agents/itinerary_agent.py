"""Itinerary writer. The only free-text step, fenced in by a FACTS block and a guard."""

from __future__ import annotations

import re
from typing import Optional

from src.agents.grounding import GuardReport, enforce
from src.agents.parse_request import LLMFn
from src.agents.prompts import ITINERARY_PROMPT, ITINERARY_SYSTEM
from src.domain.journey import JourneyData
from src.domain.models import (
    CostBreakdown,
    FlightData,
    HotelOption,
    TripRequest,
    WeatherData,
)


_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_TAG = re.compile(r"</?[A-Za-z][^>]*>")


def strip_html(text: str) -> str:
    """The page shows markdown only, so raw tags such as <br> would appear as text."""

    lines = []

    for line in text.split("\n"):
        # inside a table row a line break must stay on the row
        line = _BR.sub("; " if line.lstrip().startswith("|") else "\n", line)
        lines.append(_TAG.sub("", line))

    return "\n".join(lines)


def build_facts(
    request: TripRequest,
    flights: Optional[FlightData],
    hotels: Optional[list[HotelOption]],
    weather: Optional[WeatherData],
    cost: Optional[CostBreakdown],
    journey: Optional[JourneyData] = None,
) -> str:
    """Everything the writer may rely on, as compact text. Nothing is truncated."""

    out: list[str] = []

    destinations = ", ".join(request.destinations) or "unknown"
    out.append(f"Destination(s): {destinations}")
    out.append(f"Origin: {request.origin or 'not given'}")
    out.append(f"Travellers: {request.travellers}")

    if request.duration_days:
        out.append(f"Trip length: {request.duration_days} days ({request.nights} nights)")

    if request.start_date:
        out.append(f"Dates: {request.start_date.isoformat()} to {request.end_date.isoformat() if request.end_date else 'unknown'}")
    elif request.travel_month:
        out.append(f"Travel month: {request.travel_month} (no exact dates)")
    else:
        out.append("Dates: not given")

    if request.interests:
        out.append("Interests: " + ", ".join(request.interests))

    if request.budget_tier:
        out.append(f"Budget level: {request.budget_tier}")

    if request.budget_total:
        out.append(f"Traveller's own stated budget (restate only; never say whether the plan fits it): {request.budget_total}")

    # ---- Flights ----
    if flights and flights.route:
        out.append(f"Route: {flights.route.origin.label()} to {flights.route.destination.label()}")

    if flights and flights.offers:
        for offer in flights.offers[:3]:
            out.append(
                f"Flight offer: {offer.airline}, {offer.stops} stop(s), "
                f"{offer.duration_minutes // 60}h{offer.duration_minutes % 60:02d}m, {offer.price} per person"
            )
    else:
        out.append("Flights: live fares were NOT available. Do not mention any fare.")

    # ---- Getting there (curated Indian places) ----
    if journey and journey.options:
        for number, option in enumerate(journey.options, start=1):
            parts = []

            for leg in option.legs:
                figures = ", ".join(x for x in (leg.time_text, leg.distance_text) if x) or "no figures"
                parts.append(f"{leg.mode} {leg.from_label} to {leg.to_label} ({figures}; {leg.basis})")

            out.append(f"Getting there, option {number}: " + " | ".join(parts))

        out.append("Fares, seat availability and road status are NOT known. Do not state them.")

    if journey and journey.advisory:
        out.append(f"Travel advisory for the destination: {journey.advisory}")

    if journey and journey.seasonal:
        for text in journey.seasonal:
            out.append(f"Seasonal note for the travel month (must be followed): {text}")

    # ---- Hotels ----
    if hotels:
        for option in hotels[:5]:
            kind = "web result" if option.kind == "web_result" else "listing"
            price = f", {option.nightly_price} per night" if option.nightly_price else ", price unknown"
            out.append(f"Hotel {kind}: {option.name}{price}")
    else:
        out.append("Hotels: no hotel data was available.")

    # ---- Weather ----
    if weather and weather.days:
        for day in weather.days:
            rain = f", rain chance {round(day.precip_chance * 100)}%" if day.precip_chance is not None else ""
            out.append(
                f"Forecast {day.day.isoformat()}: {day.temp_min_c:g}°C to {day.temp_max_c:g}°C, {day.summary}{rain}"
            )
    else:
        out.append("Forecast: not available for the travel dates. Do not state any temperature for the trip.")

    if weather and weather.current:
        out.append(f"Current conditions at destination today: {weather.current.temp_min_c:g}°C, {weather.current.summary}")

    # Costs are deliberately not given to the writer: the budget table is shown by code.

    return "\n".join(out)


def write_itinerary(
    request: TripRequest,
    facts: str,
    llm: LLMFn,
) -> tuple[str, GuardReport]:
    days_rule = (
        f"exactly {request.duration_days} day entries (Day 1 to Day {request.duration_days})"
        if request.duration_days
        else "one entry per day of the trip"
    )

    prompt = ITINERARY_PROMPT.format(query=request.raw_query, facts=facts, days_rule=days_rule)
    text = strip_html(llm(ITINERARY_SYSTEM, prompt))

    return enforce(text, facts)
