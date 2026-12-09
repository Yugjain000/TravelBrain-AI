"""
Deterministic markdown for the data sections.

Prices, fares, forecasts and sources are written by code from typed data,
never by the language model. Missing data is stated plainly.
"""

from __future__ import annotations

import calendar
from typing import Optional

from src.domain.journey import JourneyData
from src.version import BUILD
from src.domain.models import (
    AgentResult,
    CostBreakdown,
    FlightData,
    HotelOption,
    SourceInfo,
    WeatherData,
)

SAMPLE_BADGE = "SAMPLE DATA (not real)"


def _stamp(source: Optional[SourceInfo]) -> str:
    if source is None:
        return ""

    when = source.fetched_at.strftime("%Y-%m-%d %H:%M UTC")
    label = SAMPLE_BADGE if source.is_sample else source.provider

    return f"Source: {label}, fetched {when}"


def _hours(minutes: int) -> str:
    return f"{minutes // 60}h {minutes % 60:02d}m"


def _errors(result: Optional[AgentResult]) -> str:
    if not result or not result.errors:
        return ""

    return "\n".join(f"- {e}" for e in result.errors)


# =========================
# Flights
# =========================

def render_flights(result: Optional[AgentResult], data: Optional[FlightData]) -> str:
    lines = ["## Flights", ""]

    if result and result.status == "skipped" and not result.errors:
        return "\n".join(lines + ["Flights for this trip are covered in **Getting There**."])

    if data and data.route:
        route = data.route
        lines.append(f"**Route:** {route.origin.label()} → {route.destination.label()}")

        if route.destination_alternates:
            others = ", ".join(a.label() for a in route.destination_alternates)
            lines.append(f"Other airports serving the destination: {others}")

        lines.append("")

    if data and data.offers:
        lines += ["| Airline | Departs | Duration | Stops | Price per person |", "|---|---|---|---|---|"]

        for offer in data.offers[:5]:
            lines.append(
                f"| {offer.airline} {' '.join(offer.flight_numbers)} "
                f"| {offer.departs_at.strftime('%Y-%m-%d %H:%M')} "
                f"| {_hours(offer.duration_minutes)} "
                f"| {offer.stops} "
                f"| {offer.price} |"
            )

        lines += ["", _stamp(data.offers[0].source)]
    else:
        lines.append("**No live fares are available for this search.**")

    problems = _errors(result)

    if problems:
        lines += ["", problems]

    for note in (data.notes if data else []):
        lines.append(f"- {note}")

    return "\n".join(lines).strip()


# =========================
# Getting there (India Journey Planner)
# =========================

_LEG_ICON = {"flight": "Flight", "train": "Train", "road": "Road"}
_BASIS_WORD = {"scheduled": "scheduled", "approximate": "approximate", "unavailable": "unavailable"}


def render_journey(result: Optional[AgentResult], data: Optional[JourneyData]) -> str:
    """Empty string when the journey agent had nothing to say (not a curated place)."""

    if result is None or result.status == "skipped" or data is None:
        return ""

    lines = ["## Getting There", ""]

    if data.origin and data.destination:
        lines.append(f"**{data.origin} to {data.destination}**")
        lines.append("")

    if not data.options:
        lines.append("No journey options could be built from the data on record.")

    for number, option in enumerate(data.options, start=1):
        total = ""

        if option.complete and option.total_minutes is not None:
            hours, rest = divmod(option.total_minutes, 60)
            total = f" (about {hours} h {rest:02d} min in total)"
        else:
            total = " (total time not available)"

        lines.append(f"**Option {number}: {option.title}**{total}")

        for leg in option.legs:
            facts = [f for f in (leg.time_text, leg.distance_text) if f]
            summary = ", ".join(facts) if facts else "no figures available"
            lines.append(
                f"- {_LEG_ICON.get(leg.mode, leg.mode)}: {leg.from_label} → {leg.to_label}: "
                f"{summary} [{_BASIS_WORD[leg.basis]}]"
            )

            # Nested bullets: the page renderer joins plain indented lines into one run-on line.
            if leg.detail:
                lines.append(f"  - {leg.detail}")

            if leg.link_hint:
                lines.append(f"  - {leg.link_hint}.")

        for caveat in option.caveats:
            lines.append(f"- Note: {caveat}")

        lines.append("")

    for note in data.notes:
        lines.append(f"- {note}")

    if data.timetable_as_of:
        lines.append(f"- Train timetable as of {data.timetable_as_of.isoformat()}.")

    if data.seasonal:
        month = calendar.month_name[data.travel_month] if data.travel_month else "your travel month"

        for text in data.seasonal:
            lines += ["", f"**Seasonal note for {month}:** {text}"]

    if data.advisory:
        lines += ["", f"**Before you travel:** {data.advisory}"]

    lines += [
        "",
        "Distances and times marked approximate come from travel guides and can vary. "
        "No fares, seat availability or road status are shown here.",
    ]

    return "\n".join(lines).strip()


# =========================
# Hotels
# =========================

def render_hotels(result: Optional[AgentResult], options: Optional[list[HotelOption]]) -> str:
    lines = ["## Hotels", ""]

    if options:
        web = [o for o in options if o.kind == "web_result"]

        if web:
            lines += [
                "These are web search results about hotels, not verified listings. "
                "Prices and availability are not included; check them on the booking site.",
                "",
            ]

        for option in options:
            title = f"[{option.name}]({option.url})" if option.url else option.name
            price = f" — {option.nightly_price} per night" if option.nightly_price else ""
            rating = f" — rated {option.rating}" if option.rating is not None else ""
            lines.append(f"- {title}{price}{rating}")

            if option.snippet:
                lines.append(f"  {option.snippet}")

        lines += ["", _stamp(options[0].source)]
    else:
        lines.append("**No hotel results are available.**")

    problems = _errors(result)

    if problems:
        lines += ["", problems]

    return "\n".join(lines).strip()


# =========================
# Weather
# =========================

def render_weather(result: Optional[AgentResult], data: Optional[WeatherData]) -> str:
    lines = ["## Weather", ""]

    if data and data.days:
        lines += ["| Date | Low–High (°C) | Conditions | Rain chance |", "|---|---|---|---|"]

        for day in data.days:
            rain = f"{round(day.precip_chance * 100)}%" if day.precip_chance is not None else "n/a"
            lines.append(
                f"| {day.day.isoformat()} | {day.temp_min_c:g}–{day.temp_max_c:g} | {day.summary} | {rain} |"
            )

    if data and data.current:
        c = data.current
        lines += ["", f"Right now in {data.place}: {c.temp_min_c:g}°C, {c.summary} (current conditions, not a trip forecast)."]

    if not data or (not data.days and not data.current):
        lines.append("**No weather data is available.**")

    for note in (data.notes if data else []):
        lines.append(f"- {note}")

    problems = _errors(result)

    if problems and not (data and data.notes):
        lines += ["", problems]

    if data and data.source:
        lines += ["", _stamp(data.source)]

    return "\n".join(lines).strip()


# =========================
# Cost
# =========================

_BASIS = {"real": "real", "estimate": "ESTIMATE", "unavailable": "unavailable"}


def render_cost(cost: Optional[CostBreakdown]) -> str:
    lines = ["## Estimated Budget", ""]

    if not cost:
        return "\n".join(lines + ["Not calculated."])

    lines += ["| Item | Amount | Basis |", "|---|---|---|"]

    for line in cost.lines:
        amount = str(line.amount) if line.amount else "—"
        detail = f" ({line.note})" if line.note else ""
        lines.append(f"| {line.label} | {amount} | {_BASIS[line.basis]}{detail} |")

    if cost.known_total:
        qualifier = "Total" if cost.complete else "Known total so far (some items missing)"
        lines += ["", f"**{qualifier}:** {cost.known_total}"]

        if cost.per_person:
            lines.append(f"**Per person:** {cost.per_person}")

    if cost.budget:
        verdict = {
            "within": "This plan is within your budget.",
            "over": "This plan is over your budget.",
            "unknown": "This plan cannot be confirmed against your budget yet.",
        }.get(cost.budget_status, "")

        lines.append(f"**Your budget:** {cost.budget}. {verdict}")

    if cost.suggestions or cost.notes:
        lines.append("")

    for suggestion in cost.suggestions:
        lines.append(f"- Tip: {suggestion}")

    for note in cost.notes:
        lines.append(f"- {note}")

    lines += [
        "",
        "Amounts marked ESTIMATE are planning assumptions, not quotes. Only 'real' lines come from a data provider.",
    ]

    return "\n".join(lines).strip()


# =========================
# Data confidence
# =========================

_STATUS_WORDS = {
    "ok": "complete",
    "partial": "partial",
    "failed": "unavailable",
    "skipped": "not attempted",
}


def render_confidence(
    flights: Optional[AgentResult],
    hotels: Optional[AgentResult],
    weather: Optional[AgentResult],
    itinerary_removed: int,
    warnings: list[str],
    journey: Optional[AgentResult] = None,
) -> str:
    lines = ["## Data confidence", "", "| Section | Status | Duration |", "|---|---|---|"]

    sections = [("Flights", flights), ("Hotels", hotels), ("Weather", weather)]

    if journey is not None and journey.status != "skipped":
        sections.insert(1, ("Getting there", journey))

    for label, result in sections:
        if result is None:
            lines.append(f"| {label} | not attempted | — |")
        elif result.status == "skipped" and not result.errors:
            covered = journey is not None and journey.status != "skipped"
            word = "covered in Getting there" if (label == "Flights" and covered) else "not needed"
            lines.append(f"| {label} | {word} | — |")
        else:
            lines.append(f"| {label} | {_STATUS_WORDS[result.status]} | {result.duration_ms} ms |")

    lines.append("")

    if itinerary_removed:
        lines.append(
            f"- {itinerary_removed} price, temperature or distance figure(s) in the written itinerary "
            "were removed because they were not backed by data."
        )

    for warning in warnings:
        lines.append(f"- {warning}")

    lines.append("- The itinerary text is written by an AI from the data above; the data sections are produced by code.")
    lines.append(f"- Build: {BUILD}")

    return "\n".join(lines).strip()
