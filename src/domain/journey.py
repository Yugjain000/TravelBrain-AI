"""
Models for the India Journey Planner.

Place and Gateway values are curated data, checked by hand and stamped with
a date and a source. They are never produced by the language model.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass(frozen=True)
class Gateway:
    """
    The nearest useful airport or railhead for a place.

    ``in_place`` means the gateway is inside the place itself (Delhi's
    airport for Delhi), so no road leg is shown. Otherwise the road
    distance is a range, because sources disagree and the value is
    approximate. Anything not sourced is left as None, never guessed.
    """

    kind: str  # "airport" | "railhead"
    code: str  # IATA code or station code
    name: str
    verified_on: date
    source: str
    in_place: bool = False
    road_km_low: Optional[float] = None
    road_km_high: Optional[float] = None
    road_minutes_low: Optional[int] = None
    road_minutes_high: Optional[int] = None
    last_mile: list[str] = field(default_factory=list)
    notes: Optional[str] = None


@dataclass(frozen=True)
class SeasonalNote:
    """A month-dependent warning, for example a mountain pass closed by snow."""

    months: list[int]  # 1-12
    text: str
    source: str
    verified_on: date


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    state: str
    kind: str  # "city" | "hill_station" | "heritage" | "beach"
    lat: float
    lon: float
    gateways: list[Gateway]
    aliases: list[str] = field(default_factory=list)
    advisory: Optional[str] = None
    seasonal_notes: list[SeasonalNote] = field(default_factory=list)


@dataclass(frozen=True)
class JourneyLeg:
    mode: str  # "flight" | "train" | "road"
    from_label: str
    to_label: str
    basis: str  # "scheduled" | "approximate" | "unavailable"
    minutes: Optional[int] = None  # used for ranking only
    time_text: Optional[str] = None
    distance_text: Optional[str] = None
    detail: Optional[str] = None
    link_hint: Optional[str] = None


@dataclass
class JourneyOption:
    title: str
    legs: list[JourneyLeg]
    total_minutes: Optional[int] = None
    complete: bool = False
    caveats: list[str] = field(default_factory=list)


@dataclass
class JourneyData:
    origin: Optional[str] = None
    destination: Optional[str] = None
    options: list[JourneyOption] = field(default_factory=list)
    advisory: Optional[str] = None
    seasonal: list[str] = field(default_factory=list)  # notes that apply to the travel month
    travel_month: Optional[int] = None
    timetable_as_of: Optional[date] = None
    notes: list[str] = field(default_factory=list)
