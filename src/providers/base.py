"""Provider interfaces. Real adapters and mocks both satisfy these."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional, Protocol

from src.domain.models import (
    Airport,
    FlightOffer,
    HotelOption,
    WeatherData,
)
from src.providers.airports import AirportDirectory
from src.providers.places import PlaceDirectory
from src.providers.resilience import CircuitBreaker


class FlightProvider(Protocol):
    name: str

    async def search_offers(
        self,
        origin: Airport,
        destination: Airport,
        depart: date,
        return_date: Optional[date],
        travellers: int,
    ) -> list[FlightOffer]:
        """Prices must be per traveller for the whole journey."""
        ...


class HotelProvider(Protocol):
    name: str

    async def search(
        self,
        destination: str,
        check_in: Optional[date],
        check_out: Optional[date],
        travellers: int,
        tier: Optional[str],
    ) -> list[HotelOption]:
        ...


class WeatherProvider(Protocol):
    name: str

    async def get_weather(
        self,
        place: str,
        lat: float,
        lon: float,
        start: Optional[date],
        end: Optional[date],
        today: date,
    ) -> WeatherData:
        ...


@dataclass
class Providers:
    """Everything the agents need from the outside world, injected."""

    directory: AirportDirectory
    flights: Optional[FlightProvider] = None
    hotels: Optional[HotelProvider] = None
    weather: Optional[WeatherProvider] = None
    places: Optional[PlaceDirectory] = None
    timetable: Optional[object] = None  # a TrainTimetable, once one is bundled
    today: Callable[[], date] = date.today
    timeout_seconds: float = 20.0
    retries: int = 1
    breakers: dict[str, CircuitBreaker] = field(default_factory=dict)

    def breaker(self, name: str) -> CircuitBreaker:
        if name not in self.breakers:
            self.breakers[name] = CircuitBreaker()

        return self.breakers[name]
