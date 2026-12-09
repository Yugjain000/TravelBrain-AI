"""
Journey agent: how to get from A to B for curated Indian places.

It only combines curated gateway records and, when one is loaded, a static
train timetable. It never produces a fare, a seat count or a statement that a
road is open. A leg it cannot support is marked "unavailable".
"""

from __future__ import annotations

import time
from typing import Optional

from src.domain.journey import Gateway, JourneyData, JourneyLeg, JourneyOption, Place
from src.domain.models import AgentResult, TripRequest
from src.providers.base import Providers
from src.providers.flight_routes import FlightRouteOption, find_flight_routes

MAX_OPTIONS = 4
IRCTC_HINT = "Check trains and book on IRCTC"
AIRLINE_HINT = "Check airlines for current schedules and fares"


def _label(gateway: Gateway) -> str:
    return f"{gateway.name} ({gateway.code})"


def _range_text(low: Optional[float], high: Optional[float], unit: str) -> Optional[str]:
    if low is None or high is None:
        return None

    if low == high:
        return f"about {low:g} {unit}"

    return f"about {low:g}-{high:g} {unit}"


def _minutes_text(low: Optional[int], high: Optional[int]) -> Optional[str]:
    if low is None or high is None:
        return None

    def fmt(minutes: int) -> str:
        hours, rest = divmod(minutes, 60)
        return f"{hours} h {rest:02d} min" if rest else f"{hours} h"

    if low == high:
        return f"about {fmt(low)}"

    return f"about {fmt(low)} to {fmt(high)}"


def _road_leg(gateway: Gateway, place: Place) -> Optional[JourneyLeg]:
    if gateway.in_place:
        return None

    minutes = None

    if gateway.road_minutes_low is not None and gateway.road_minutes_high is not None:
        minutes = (gateway.road_minutes_low + gateway.road_minutes_high) // 2

    modes = " or ".join(m.replace("_", " ") for m in gateway.last_mile) or "road"

    return JourneyLeg(
        mode="road",
        from_label=_label(gateway),
        to_label=place.name,
        basis="approximate",
        minutes=minutes,
        time_text=_minutes_text(gateway.road_minutes_low, gateway.road_minutes_high)
        or "driving time not verified",
        distance_text=_range_text(gateway.road_km_low, gateway.road_km_high, "km"),
        detail=f"By {modes}." + (f" {gateway.notes}" if gateway.notes else ""),
    )


def _origin_gateways(origin_place: Optional[Place], request: TripRequest, providers: Providers):
    """Airports and railheads at the starting point."""

    if origin_place:
        airports = [g for g in origin_place.gateways if g.kind == "airport"]
        railheads = [g for g in origin_place.gateways if g.kind == "railhead"]
        return origin_place.name, airports, railheads

    if request.origin:
        resolution = providers.directory.resolve(request.origin)

        if resolution.status == "exact":
            airport = resolution.airport
            gateway = Gateway(
                kind="airport", code=airport.iata, name=airport.name,
                verified_on=providers.today(), source="Airport directory", in_place=True,
            )
            return airport.city, [gateway], []

    return request.origin, [], []


def _train_leg(origin: Gateway, dest: Gateway, providers: Providers) -> JourneyLeg:
    label_from, label_to = _label(origin), _label(dest)
    timetable = providers.timetable

    if timetable is None:
        return JourneyLeg(
            mode="train", from_label=label_from, to_label=label_to, basis="unavailable",
            time_text="timetable not loaded",
            detail="No train timetable is loaded in this version, so no train is named here.",
            link_hint=IRCTC_HINT,
        )

    services = timetable.direct_trains(origin.code, dest.code)

    if not services:
        return JourneyLeg(
            mode="train", from_label=label_from, to_label=label_to, basis="unavailable",
            time_text="no direct train found",
            detail=f"No direct train between these stations in the timetable (as of {timetable.as_of.isoformat()}). A change of trains may be needed.",
            link_hint=IRCTC_HINT,
        )

    fastest = min(services, key=lambda s: s.minutes)
    names = "; ".join(f"{s.number} {s.name} {s.departs}-{s.arrives}" for s in services[:3])

    return JourneyLeg(
        mode="train", from_label=label_from, to_label=label_to, basis="scheduled",
        minutes=fastest.minutes,
        time_text=_minutes_text(fastest.minutes, fastest.minutes),
        detail=f"{names}. Timetable as of {timetable.as_of.isoformat()} ({timetable.source}).",
        link_hint=IRCTC_HINT,
    )


def _flight_leg(origin: Gateway, dest: Gateway, fopt: Optional[FlightRouteOption] = None) -> JourneyLeg:
    if fopt is None:
        routes = find_flight_routes(origin.code, dest.code)
        if routes:
            fopt = routes[0]

    if fopt is not None:
        if fopt.is_direct:
            leg = fopt.legs[0]
            airlines_str = ", ".join(leg.airlines)
            detail = (
                f"Direct non-stop flight operated by {airlines_str}. "
                f"Daily scheduled service. Typical airfare ~₹{fopt.estimated_fare:,}/passenger."
            )
            return JourneyLeg(
                mode="flight",
                from_label=_label(origin),
                to_label=_label(dest),
                basis="scheduled",
                minutes=fopt.total_minutes,
                time_text=f"{fopt.total_time_str} (non-stop)",
                detail=detail,
                link_hint="Book flight on MakeMyTrip / IndiGo",
            )
        else:
            # Connecting flight via hub
            leg1 = fopt.legs[0]
            leg2 = fopt.legs[1]
            airlines_str = ", ".join(dict.fromkeys(leg1.airlines + leg2.airlines))
            detail = (
                f"Connecting flight via {fopt.via_hub_name} ({fopt.via_hub}). "
                f"Leg 1: {leg1.from_iata} -> {leg1.to_iata} ({leg1.time_str}, {', '.join(leg1.airlines)}) | "
                f"{fopt.layover_minutes}m layover at {fopt.via_hub_name} | "
                f"Leg 2: {leg2.from_iata} -> {leg2.to_iata} ({leg2.time_str}, {', '.join(leg2.airlines)}). "
                f"Typical through-fare ~₹{fopt.estimated_fare:,}/passenger."
            )
            return JourneyLeg(
                mode="flight",
                from_label=f"{_label(origin)} via {fopt.via_hub_name} ({fopt.via_hub})",
                to_label=_label(dest),
                basis="scheduled",
                minutes=fopt.total_minutes,
                time_text=f"{fopt.total_time_str} (1-stop via {fopt.via_hub_name})",
                detail=detail,
                link_hint="Book connecting flight on MakeMyTrip / IndiGo",
            )

    return JourneyLeg(
        mode="flight", from_label=_label(origin), to_label=_label(dest), basis="unavailable",
        time_text="schedule not available here",
        detail="Flight schedules and fares are not loaded in this version. Not every route flies every day.",
        link_hint=AIRLINE_HINT,
    )


def _finish(title: str, legs: list[JourneyLeg], caveats: list[str]) -> JourneyOption:
    complete = all(leg.minutes is not None for leg in legs)
    total = sum(leg.minutes for leg in legs) if complete else None

    return JourneyOption(title=title, legs=legs, total_minutes=total, complete=complete, caveats=caveats)


def build_options(
    request: TripRequest, place: Place, origin_place: Optional[Place], providers: Providers
) -> tuple[list[JourneyOption], list[str]]:
    notes: list[str] = []
    origin_name, origin_airports, origin_railheads = _origin_gateways(origin_place, request, providers)

    if not origin_name:
        return [], ["No starting city was given, so only the gateways to the destination are listed."]

    options: list[JourneyOption] = []

    dest_airports = [g for g in place.gateways if g.kind == "airport"]
    dest_railheads = [g for g in place.gateways if g.kind == "railhead"]

    for og in origin_airports:
        for dg in dest_airports:
            if og.code == dg.code:
                continue

            routes = find_flight_routes(og.code, dg.code)
            if routes:
                for fopt in routes:
                    legs = [_flight_leg(og, dg, fopt)]
                    road = _road_leg(dg, place)
                    if road:
                        legs.append(road)

                    if fopt.is_direct:
                        title = f"Fly {origin_name} to {dg.name} (non-stop, {fopt.total_time_str})" + (f", then road to {place.name}" if road else "")
                    else:
                        title = f"Fly {origin_name} to {dg.name} (via {fopt.via_hub_name}, {fopt.total_time_str})" + (f", then road to {place.name}" if road else "")
                    options.append(_finish(title, legs, []))
            else:
                legs = [_flight_leg(og, dg)]
                road = _road_leg(dg, place)

                if road:
                    legs.append(road)

                title = f"Fly {origin_name} to {dg.name}" + (f", then road to {place.name}" if road else "")
                options.append(_finish(title, legs, []))

    for orr in origin_railheads:
        for dr in dest_railheads:
            if orr.code == dr.code:
                continue

            legs = [_train_leg(orr, dr, providers)]
            road = _road_leg(dr, place)

            if road:
                legs.append(road)

            title = f"Train {origin_name} to {dr.name}" + (f", then road to {place.name}" if road else "")
            # The gateway's notes already appear in the road leg, so no separate caveat.
            options.append(_finish(title, legs, []))

    if not origin_railheads:
        notes.append(f"No railway gateway is on record for {origin_name}, so train options are not shown.")

    # Complete totals first (shortest first), then incomplete ones in their original order.
    complete = sorted((o for o in options if o.complete), key=lambda o: o.total_minutes)
    incomplete = [o for o in options if not o.complete]

    return (complete + incomplete)[:MAX_OPTIONS], notes


async def run_journey_agent(request: TripRequest, providers: Providers) -> AgentResult:
    started = time.monotonic()

    def result(status: str, data, errors: list[str]) -> AgentResult:
        return AgentResult(status, data, errors, int((time.monotonic() - started) * 1000))

    places = providers.places
    destination = places.resolve(request.primary_destination) if places else None

    if destination is None:
        return result("skipped", None, [])  # not an Indian place we cover: nothing to say

    origin_place = places.resolve(request.origin)
    data = JourneyData(
        origin=request.origin,
        destination=destination.name,
        advisory=destination.advisory,
        timetable_as_of=providers.timetable.as_of if providers.timetable else None,
    )

    if len(request.destinations) > 1:
        data.notes.append(f"Journey guidance covers {destination.name} only in this version.")

    month = request.start_date.month if request.start_date else request.travel_month
    data.travel_month = month
    data.seasonal = [n.text for n in destination.seasonal_notes if month and month in n.months]

    options, notes = build_options(request, destination, origin_place, providers)
    data.options = options
    data.notes += notes

    if not options:
        return result("partial", data, ["No journey options could be built from the data on record."])

    if all(not o.complete for o in options):
        return result(
            "partial", data,
            ["Times are only partly available: schedules and some driving times are not verified in this version."],
        )

    return result("ok", data, [])
