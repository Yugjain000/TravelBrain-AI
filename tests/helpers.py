"""Shared test fixtures. Nothing here touches the network."""

import json
from datetime import date, datetime, timezone
from decimal import Decimal

from src.domain.models import FlightOffer, Money, SourceInfo
from src.providers.airports import AirportDirectory, load_directory
from src.providers.base import Providers

TODAY = date(2026, 10, 30)
NOW = datetime(2026, 10, 30, 9, 0, tzinfo=timezone.utc)


def directory() -> AirportDirectory:
    return load_directory(prefer_full_dataset=False)


def providers(**overrides) -> Providers:
    base = dict(directory=directory(), today=lambda: TODAY, timeout_seconds=2.0, retries=0)
    base.update(overrides)

    return Providers(**base)


def parse_reply(**fields) -> str:
    """What a well-behaved model would send back for the parse prompt."""

    data = {
        "origin": "Nagpur",
        "destinations": ["Paris"],
        "start_date": "2026-12-01",
        "end_date": None,
        "duration_days": 5,
        "travel_month": None,
        "travellers": 2,
        "budget_amount": 200000,
        "budget_currency": "INR",
        "budget_tier": "mid",
        "interests": ["museums"],
    }
    data.update(fields)

    return "```json\n" + json.dumps(data) + "\n```"


class FakeLLM:
    """Replies to the parse prompt with JSON and to the itinerary prompt with text."""

    def __init__(self, parse=None, itinerary="## Trip Summary\nA trip.\n## Day-by-Day Itinerary\nDay 1: Louvre.\n## Final Recommendations\nEnjoy."):
        self.parse = parse if parse is not None else parse_reply()
        self.itinerary = itinerary
        self.calls = []

    def __call__(self, system: str, user: str) -> str:
        self.calls.append(user)

        if "Extract these keys" in user:
            return self.parse

        return self.itinerary


def offer(price: int = 600, currency: str = "USD") -> FlightOffer:
    return FlightOffer(
        airline="Test Air",
        flight_numbers=["TA1"],
        departs_at=datetime(2026, 12, 1, 8, 0),
        arrives_at=datetime(2026, 12, 1, 20, 0),
        duration_minutes=720,
        stops=1,
        price=Money(Decimal(price), currency),
        booking_url=None,
        source=SourceInfo("testprovider", NOW),
    )
