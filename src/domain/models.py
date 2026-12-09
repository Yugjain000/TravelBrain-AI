"""
Typed contracts passed between agents.

Rule that the whole design rests on: a value the system cannot source is
``None`` (or the item is missing). It is never filled in by the language
model.

These are plain dataclasses on purpose: they need no third-party package,
so the core logic and its tests run anywhere. ``serde`` converts them to and
from plain dicts, which is what is stored in the LangGraph state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional


# =========================
# Value objects
# =========================

@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", Decimal(str(self.amount)))
        object.__setattr__(self, "currency", str(self.currency).strip().upper())

    def __str__(self) -> str:
        return f"{self.amount:,.2f} {self.currency}"


@dataclass(frozen=True)
class SourceInfo:
    """Where a piece of data came from and when."""

    provider: str
    fetched_at: datetime
    is_estimate: bool = False
    note: Optional[str] = None

    @property
    def is_sample(self) -> bool:
        return self.provider.startswith("mock")


@dataclass(frozen=True)
class Airport:
    iata: str
    name: str
    city: str
    country: str
    lat: float
    lon: float

    def label(self) -> str:
        return f"{self.city} ({self.iata})"


# =========================
# The request
# =========================

@dataclass
class TripRequest:
    raw_query: str = ""
    origin: Optional[str] = None
    destinations: list[str] = field(default_factory=list)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    duration_days: Optional[int] = None
    travel_month: Optional[int] = None
    travellers: int = 1
    budget_total: Optional[Money] = None
    budget_tier: Optional[str] = None  # "budget" | "mid" | "luxury"
    interests: list[str] = field(default_factory=list)

    @property
    def primary_destination(self) -> Optional[str]:
        return self.destinations[0] if self.destinations else None

    @property
    def nights(self) -> int:
        if not self.duration_days:
            return 0
        return max(self.duration_days - 1, 0)


# =========================
# What the agents return
# =========================

@dataclass(frozen=True)
class FlightOffer:
    """``price`` is per traveller, for the whole journey requested."""

    airline: str
    flight_numbers: list[str]
    departs_at: datetime
    arrives_at: datetime
    duration_minutes: int
    stops: int
    price: Money
    booking_url: Optional[str]
    source: SourceInfo


@dataclass(frozen=True)
class RouteInfo:
    origin: Airport
    destination: Airport
    origin_alternates: list[Airport] = field(default_factory=list)
    destination_alternates: list[Airport] = field(default_factory=list)


@dataclass
class FlightData:
    route: Optional[RouteInfo] = None
    offers: list[FlightOffer] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class HotelOption:
    """
    ``kind`` is "listing" for a real property with its own data, or
    "web_result" for a web page about hotels (an article, a booking-site
    search page). Web results are leads, not verified listings.
    """

    name: str
    url: Optional[str]
    snippet: Optional[str]
    nightly_price: Optional[Money]
    rating: Optional[float]
    area: Optional[str]
    kind: str
    source: SourceInfo


@dataclass(frozen=True)
class WeatherDay:
    day: date
    summary: str
    temp_min_c: float
    temp_max_c: float
    precip_chance: Optional[float] = None  # 0..1, None when unknown
    kind: str = "forecast"  # "forecast" | "current" | "climate_average"


@dataclass
class WeatherData:
    place: str
    days: list[WeatherDay] = field(default_factory=list)
    current: Optional[WeatherDay] = None
    source: Optional[SourceInfo] = None
    notes: list[str] = field(default_factory=list)


@dataclass
class AgentResult:
    """
    Uniform envelope for every data agent.

    status: "ok" everything asked for was returned
            "partial" something useful, something missing
            "failed" nothing usable
            "skipped" not attempted (missing input)
    ``data`` holds the agent's own dataclass in memory and a plain dict once
    it has been through ``serde.to_dict``.
    """

    status: str
    data: Any = None
    errors: list[str] = field(default_factory=list)
    duration_ms: int = 0


# =========================
# Costs
# =========================

@dataclass(frozen=True)
class CostLine:
    label: str
    amount: Optional[Money]
    basis: str  # "real" | "estimate" | "unavailable"
    note: Optional[str] = None


@dataclass
class CostBreakdown:
    currency: Optional[str]
    lines: list[CostLine] = field(default_factory=list)
    known_total: Optional[Money] = None
    per_person: Optional[Money] = None
    complete: bool = False
    budget: Optional[Money] = None
    budget_status: str = "no_budget"  # within | over | unknown | no_budget
    notes: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
