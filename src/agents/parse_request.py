"""
Turns free text into a validated ``TripRequest``.

The model proposes JSON; code validates, normalises and decides what is
missing. The model never decides whether the request is complete.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Optional

from src.agents.prompts import PARSE_PROMPT, PARSE_SYSTEM
from src.domain.errors import ParseError
from src.domain.models import Money, TripRequest
from src.providers.airports import AirportDirectory

# A callable taking (system_prompt, user_prompt) and returning the reply text.
LLMFn = Callable[[str, str], str]

MAX_QUERY_CHARS = 2000
MAX_DAYS = 60
MAX_TRAVELLERS = 20


@dataclass
class ParseOutcome:
    request: TripRequest
    clarification: Optional[str] = None
    warnings: list[str] = field(default_factory=list)

    @property
    def needs_input(self) -> bool:
        return self.clarification is not None


def extract_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply, tolerating fences and chatter."""

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end <= start:
        raise ParseError("The reply did not contain a JSON object.")

    try:
        data = json.loads(text[start : end + 1])
    except ValueError as error:
        raise ParseError(f"The reply was not valid JSON: {error}") from error

    if not isinstance(data, dict):
        raise ParseError("The reply JSON was not an object.")

    return data


def _clean_str(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None

    value = value.strip()

    return value or None


def _to_int(value: Any, low: int, high: int) -> Optional[int]:
    if isinstance(value, bool):
        return None

    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None

    return number if low <= number <= high else None


def _to_date(value: Any) -> Optional[date]:
    if not isinstance(value, str):
        return None

    try:
        return datetime.strptime(value.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _to_tier(value: Any) -> Optional[str]:
    text = (_clean_str(value) or "").casefold()

    if not text:
        return None

    if "lux" in text or "premium" in text or "high" in text:
        return "luxury"

    if "mid" in text or "moderate" in text or "standard" in text:
        return "mid"

    if "budget" in text or "cheap" in text or "low" in text or "economy" in text:
        return "budget"

    return None


def _to_money(amount: Any, currency: Any) -> Optional[Money]:
    code = (_clean_str(currency) or "").upper()

    if isinstance(amount, bool) or not re.fullmatch(r"[A-Z]{3}", code):
        return None

    try:
        value = Decimal(str(amount))
    except (InvalidOperation, ValueError):
        return None

    if value <= 0:
        return None

    return Money(value, code)


def build_request(query: str, data: dict, today: date) -> tuple[TripRequest, list[str]]:
    """Validate the model's JSON into a TripRequest. Returns (request, warnings)."""

    warnings: list[str] = []

    destinations = [
        d.strip()
        for d in (data.get("destinations") or [])
        if isinstance(d, str) and d.strip()
    ][:2]

    if len(data.get("destinations") or []) > 2:
        warnings.append("Only the first two destinations are planned in this version.")

    start = _to_date(data.get("start_date"))
    end = _to_date(data.get("end_date"))
    duration = _to_int(data.get("duration_days"), 1, MAX_DAYS)

    if start and start < today:
        warnings.append(f"The start date {start.isoformat()} is in the past, so it was ignored.")
        start = None
        end = None

    if start and end and end < start:
        warnings.append("The end date was before the start date, so it was ignored.")
        end = None

    if start and end:
        span = (end - start).days + 1

        if span > MAX_DAYS:
            warnings.append(f"Trips longer than {MAX_DAYS} days are not supported.")
            end = None
        else:
            if duration and duration != span:
                warnings.append("The stated length did not match the dates; the dates were used.")

            duration = span

    if start and duration and not end:
        end = start + timedelta(days=duration - 1)

    travellers = _to_int(data.get("travellers"), 1, MAX_TRAVELLERS) or 1
    if travellers == 1 and query:
        # Regex fallback for natural group phrases: "with 4 friends", "4 friends", "family of 4"
        m_group = re.search(r"\bwith\s+(\d+)\s+friends?\b", query, re.IGNORECASE)
        if m_group:
            travellers = min(MAX_TRAVELLERS, int(m_group.group(1)) + 1)
        else:
            m_pax = re.search(r"\b(\d+)\s+(friends?|people|persons?|travellers?|adults?)\b", query, re.IGNORECASE)
            if m_pax:
                travellers = min(MAX_TRAVELLERS, int(m_pax.group(1)))

    request = TripRequest(
        raw_query=query,
        origin=_clean_str(data.get("origin")),
        destinations=destinations,
        start_date=start,
        end_date=end,
        duration_days=duration,
        travel_month=_to_int(data.get("travel_month"), 1, 12),
        travellers=travellers,
        budget_total=_to_money(data.get("budget_amount"), data.get("budget_currency")),
        budget_tier=_to_tier(data.get("budget_tier")),
        interests=[
            i.strip()
            for i in (data.get("interests") or [])
            if isinstance(i, str) and i.strip()
        ][:8],
    )

    return request, warnings


def clarification_for(request: TripRequest, directory: AirportDirectory, places=None) -> Optional[str]:
    """
    The questions to ask before planning, or None when the request is
    complete enough. Only what is truly needed is asked: a destination
    that maps to an airport and a trip length.
    """

    questions: list[str] = []

    if not request.destinations:
        questions.append("Which city would you like to visit?")
    else:
        for place in request.destinations:
            if places and places.resolve(place):
                continue  # a curated place is always known

            resolution = directory.resolve(place)

            if resolution.status == "ambiguous":
                options = ", ".join(a.label() for a in resolution.alternates)
                questions.append(f"For {place}, which airport do you want: {options}?")
            elif resolution.status == "not_found":
                if resolution.suggestion:
                    questions.append(
                        f"I couldn't find \"{place}\". Did you mean {resolution.suggestion}?"
                    )
                else:
                    questions.append(
                        f"I couldn't match \"{place}\" to a specific city. "
                        "Which city (or cities) should I plan for?"
                    )

    curated = places.resolve(request.primary_destination) if places and request.primary_destination else None

    if curated and curated.kind == "hill_station" and not request.origin:
        questions.append(f"Where will you start your trip to {curated.name} from?")

    if request.origin and not (places and places.resolve(request.origin)):
        resolution = directory.resolve(request.origin)
        place = request.origin

        if resolution.status == "ambiguous":
            options = ", ".join(a.label() for a in resolution.alternates)
            questions.append(f"For your departure city {place}, which airport do you want: {options}?")
        elif resolution.status == "not_found":
            if resolution.suggestion:
                questions.append(
                    f"I couldn't find the departure city \"{place}\". Did you mean {resolution.suggestion}?"
                )
            else:
                questions.append(
                    f"I couldn't match the departure city \"{place}\" to an airport. "
                    "Which city are you leaving from?"
                )

    if not request.duration_days:
        questions.append("How many days is the trip?")

    if not questions:
        return None

    return "I need a little more detail before I can plan this:\n\n" + "\n".join(
        f"- {q}" for q in questions
    )


def is_recommendation_query(query: str) -> bool:
    q = query.casefold().strip()
    triggers = [
        "suggest", "recommend", "best place", "best places", "where to travel",
        "where should i travel", "where can i go", "where should i go",
        "which place", "which city", "ideas for travel", "places to visit",
        "top destinations", "holiday ideas", "vacation ideas", "where to visit",
        "best travel destinations", "places in india", "where to go"
    ]
    return any(t in q for t in triggers)


def build_recommendation_reply(query: str, places=None) -> str:
    return (
        "### 🌟 Top Recommended Travel Destinations in India\n\n"
        "Here are curated travel destinations from our grounded intelligence network, perfect for different travel styles:\n\n"
        "#### 🏰 Royal Heritage & Desert Forts\n"
        "- **Jaisalmer, Rajasthan** — The Golden City in the Thar Desert. Explore Sonar Qila (living fort), Sam sand dunes, and starlit desert camps.\n"
        "- **Udaipur, Rajasthan** — City of Lakes. Lake Pichola boat cruises, City Palace heritage, and romantic rooftop dining.\n"
        "- **Jaipur, Rajasthan** — The Pink City. Amber Fort, Hawa Mahal, vibrant bazaars, and high-speed Vande Bharat rail connectivity.\n\n"
        "#### 🏔️ Snow Peaks & Himalayan Escapes\n"
        "- **Manali, Himachal Pradesh** — Solang Valley adventure sports, Rohtang Pass snow, and scenic pine valleys.\n"
        "- **Shimla, Himachal Pradesh** — Colonial architecture, iconic Mall Road, and the UNESCO Kalka-Shimla Toy Train.\n"
        "- **Rishikesh, Uttarakhand** — Yoga capital on the holy Ganga, white-water river rafting, and evening Ganga Aarti.\n"
        "- **Munnar & Ooty, South India** — Misty hills, lush green tea plantations, and scenic botanical gardens.\n\n"
        "#### 🌊 Beaches & Coastal Backwaters\n"
        "- **Goa** — Sun-drenched sandy beaches, Portuguese architecture in Old Goa, and vibrant coastal dining.\n"
        "- **Alleppey, Kerala** — Tranquil backwater houseboat cruises and coconut palm canals.\n"
        "- **Pondicherry** — French colonial heritage quarter, seaside promenade, and peaceful cafes.\n\n"
        "---\n"
        "💡 **Ready to create your custom day-by-day plan?**\n"
        "Simply tell me your preferred destination and duration, for example:\n"
        "- *\"Plan a 4-day trip to Jaisalmer with 2 friends\"*\n"
        "- *\"Plan 3 days in Udaipur for a couple\"*\n"
        "- *\"5 days winter trip to Manali\"*\n"
        "- *\"4 days beach vacation in Goa\"*"
    )


def parse_trip_request(
    query: str,
    llm: LLMFn,
    directory: AirportDirectory,
    today: date,
    places=None,
) -> ParseOutcome:
    query = (query or "").strip()[:MAX_QUERY_CHARS]

    if not query:
        return ParseOutcome(
            TripRequest(raw_query=""),
            clarification="Tell me where you want to go and for how many days.",
        )

    # Check for destination recommendation / inspiration queries before strict trip parsing
    if is_recommendation_query(query):
        # Only treat as pure recommendation if user didn't name a concrete city
        # Check if any known place is mentioned in the query
        has_known_place = False
        if places:
            for p in places.all():
                if p.name.casefold() in query.casefold() or any(a.casefold() in query.casefold() for a in p.aliases):
                    has_known_place = True
                    break
        if not has_known_place:
            return ParseOutcome(
                TripRequest(raw_query=query),
                clarification=build_recommendation_reply(query, places),
            )

    try:
        reply = llm(PARSE_SYSTEM, PARSE_PROMPT.format(today=today.isoformat(), query=query))
        data = extract_json(reply)
    except ParseError:
        return ParseOutcome(
            TripRequest(raw_query=query),
            clarification=(
                "I couldn't read the trip details from that. Could you tell me "
                "the city you want to visit and how many days you have?"
            ),
        )

    request, warnings = build_request(query, data, today)

    # Normalize extracted destinations & origin using fuzzy place directory resolution
    if places:
        normalized_dests = []
        for d in request.destinations:
            resolved_p = places.resolve(d)
            normalized_dests.append(resolved_p.name if resolved_p else d)
        request.destinations = normalized_dests

        if request.origin:
            resolved_orig = places.resolve(request.origin)
            if resolved_orig:
                request.origin = resolved_orig.name

    # If destinations still empty but query was exploratory, offer recommendations
    if not request.destinations and is_recommendation_query(query):
        return ParseOutcome(
            request=request,
            clarification=build_recommendation_reply(query, places),
            warnings=warnings,
        )

    return ParseOutcome(
        request=request,
        clarification=clarification_for(request, directory, places),
        warnings=warnings,
    )
