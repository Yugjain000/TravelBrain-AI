"""
Deterministic cost maths. No language model.

Every line says where its number came from: "real" (a provider returned
it), "estimate" (from the planning table in data/daily_spend.json) or
"unavailable". Amounts in different currencies are never added together,
because there is no exchange-rate source in this version.
"""

from __future__ import annotations

import json
import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

from src.domain.models import (
    CostBreakdown,
    CostLine,
    FlightData,
    HotelOption,
    Money,
    TripRequest,
)

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "daily_spend.json"

DEFAULT_TIER = "mid"

# Only used to pick a display currency when the user gave no budget.
CURRENCY_BY_COUNTRY = {
    "IN": "INR", "US": "USD", "GB": "GBP",
    "DE": "EUR", "FR": "EUR", "IT": "EUR", "ES": "EUR", "NL": "EUR",
    "IE": "EUR", "PT": "EUR", "AT": "EUR", "BE": "EUR", "FI": "EUR", "GR": "EUR",
}
FALLBACK_CURRENCY = "USD"


def load_spend_table(path: Path = DATA_FILE) -> dict:
    with open(path, encoding="utf-8") as handle:
        table = json.load(handle)

    return {k: v for k, v in table.items() if not k.startswith("_")}


def _money(amount, currency: str) -> Money:
    return Money(Decimal(str(amount)).quantize(Decimal("0.01"), ROUND_HALF_UP), currency)


def _pick_currency(
    request: TripRequest,
    flights: Optional[FlightData],
    hotels: list[HotelOption],
    assumed: Optional[str] = None,
) -> Optional[str]:
    if request.budget_total:
        return request.budget_total.currency

    if flights and flights.offers:
        return flights.offers[0].price.currency

    for option in hotels:
        if option.nightly_price:
            return option.nightly_price.currency

    return assumed


def compute_cost(
    request: TripRequest,
    flights: Optional[FlightData],
    hotels: Optional[list[HotelOption]],
    table: Optional[dict] = None,
    origin_country: Optional[str] = None,
) -> CostBreakdown:
    table = table if table is not None else load_spend_table()
    hotels = hotels or []

    assumed = CURRENCY_BY_COUNTRY.get((origin_country or "").upper(), FALLBACK_CURRENCY)
    currency = _pick_currency(request, flights, hotels, assumed)

    cost = CostBreakdown(currency=currency, budget=request.budget_total)

    if currency == assumed and not request.budget_total and not (flights and flights.offers):
        source = "your departure country" if origin_country else "a default"
        cost.notes.append(f"No budget currency was given, so {currency} is assumed (from {source}).")
    people = request.travellers
    nights = request.nights
    days = request.duration_days or 0

    tier = request.budget_tier or DEFAULT_TIER

    if not request.budget_tier:
        cost.notes.append("No budget level was given, so mid-range estimates are used.")

    # ---- Flights ----
    if flights and flights.offers:
        cheapest = flights.offers[0]
        per_person = cheapest.price
        cost.lines.append(
            CostLine(
                f"Flights ({people} traveller{'s' if people != 1 else ''}, cheapest offer)",
                _money(per_person.amount * people, per_person.currency),
                "real",
                f"{cheapest.airline}, from {cheapest.source.provider}",
            )
        )
    else:
        from src.providers.flight_routes import find_flight_routes

        routes = []
        if request.origin and request.primary_destination:
            routes = find_flight_routes(request.origin, request.primary_destination)

        if routes:
            best_flight = routes[0]
            fare_per_person = best_flight.estimated_fare
            total_flight = fare_per_person * people
            route_desc = f"{best_flight.origin_iata} -> {best_flight.dest_iata} ({'non-stop' if best_flight.is_direct else 'via ' + (best_flight.via_hub_name or best_flight.via_hub)})"
            cost.lines.append(
                CostLine(
                    f"Flights ({people} traveller{'s' if people != 1 else ''}, {route_desc})",
                    _money(total_flight, "INR"),
                    "estimate",
                    f"Typical domestic airfare (~₹{fare_per_person:,}/person) for {best_flight.route_summary}.",
                )
            )
        else:
            cost.lines.append(CostLine("Flights", None, "unavailable", "No departure city given or road/rail preferred."))

    # ---- Lodging ----
    priced = [h for h in hotels if h.nightly_price]

    if priced and nights:
        cheapest_hotel = min(priced, key=lambda h: h.nightly_price.amount)
        rooms = math.ceil(people / 2)
        cost.lines.append(
            CostLine(
                f"Lodging ({nights} night{'s' if nights != 1 else ''}, {rooms} room{'s' if rooms != 1 else ''})",
                _money(cheapest_hotel.nightly_price.amount * nights * rooms, cheapest_hotel.nightly_price.currency),
                "real",
                cheapest_hotel.name,
            )
        )
    else:
        row = (table.get(currency or "") or {}).get(tier)

        if row and nights:
            rooms = math.ceil(people / 2)
            cost.lines.append(
                CostLine(
                    f"Lodging ({nights} night{'s' if nights != 1 else ''}, {rooms} room{'s' if rooms != 1 else ''}, {tier} level)",
                    _money(Decimal(str(row["lodging"])) * nights * rooms, currency),
                    "estimate",
                    "Planning assumption per room per night, not a quoted price.",
                )
            )
        else:
            cost.lines.append(
                CostLine("Lodging", None, "unavailable", "No hotel prices and no estimate for this currency.")
            )

    # ---- Daily spending (always an estimate) ----
    row = (table.get(currency or "") or {}).get(tier)

    if row and days:
        cost.lines.append(
            CostLine(
                f"Food, local transport and activities ({days} days, {tier} level)",
                _money(Decimal(str(row["daily"])) * days * people, currency),
                "estimate",
                "Planning assumption per person per day, not a quoted price.",
            )
        )
    else:
        cost.lines.append(
            CostLine("Food, local transport and activities", None, "unavailable", "No estimate for this currency.")
        )

    _total(cost, people)
    _compare_with_budget(cost, request, table, tier, nights, days, people)

    return cost


def _total(cost: CostBreakdown, people: int) -> None:
    main = cost.currency
    counted = [l for l in cost.lines if l.amount and l.amount.currency == main]
    foreign = [l for l in cost.lines if l.amount and l.amount.currency != main]

    for line in foreign:
        cost.notes.append(
            f"'{line.label}' is in {line.amount.currency} and is left out of the total: "
            "there is no exchange-rate source in this version."
        )

    cost.complete = all(l.amount for l in cost.lines) and not foreign

    if counted and main:
        total = sum((l.amount.amount for l in counted), Decimal("0"))
        cost.known_total = _money(total, main)
        cost.per_person = _money(total / people, main)


def _compare_with_budget(cost, request, table, tier, nights, days, people) -> None:
    if not request.budget_total:
        cost.budget_status = "no_budget"
        return

    if not cost.known_total or request.budget_total.currency != cost.known_total.currency:
        cost.budget_status = "unknown"
        cost.notes.append("The total could not be compared with your budget (different or missing currency).")
        return

    budget = request.budget_total.amount
    known = cost.known_total.amount

    if known > budget:
        cost.budget_status = "over"
    elif cost.complete:
        cost.budget_status = "within"
    else:
        cost.budget_status = "unknown"
        cost.notes.append(
            "The known costs are within your budget, but some costs are missing, "
            "so the final total may be higher."
        )

    if cost.budget_status == "over":
        cost.suggestions.extend(_suggestions(cost, table, tier, days, people))


def _suggestions(cost: CostBreakdown, table: dict, tier: str, days: int, people: int) -> list[str]:
    out = []
    rows = table.get(cost.currency or "", {})
    order = ["luxury", "mid", "budget"]

    if tier in order and order.index(tier) < len(order) - 1 and rows:
        lower = order[order.index(tier) + 1]
        current_row, lower_row = rows.get(tier), rows.get(lower)

        if current_row and lower_row and days:
            nights = max(days - 1, 0)
            saving = (
                (Decimal(str(current_row["lodging"])) - Decimal(str(lower_row["lodging"]))) * nights
                + (Decimal(str(current_row["daily"])) - Decimal(str(lower_row["daily"]))) * days
            ) * people

            if saving > 0:
                out.append(
                    f"Switching from {tier} to {lower} level would lower the estimated "
                    f"lodging and daily costs by about {_money(saving, cost.currency)}."
                )

    row = rows.get(tier)

    if row and days > 1:
        one_day = (Decimal(str(row["lodging"])) + Decimal(str(row["daily"]))) * people
        out.append(f"Each day removed saves roughly {_money(one_day, cost.currency)} in estimated costs.")

    return out
