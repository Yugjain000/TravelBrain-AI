"""
Builds the provider set from settings.

PROVIDER_MODE=live  real adapters where a key exists; no flight provider yet
PROVIDER_MODE=demo  sample-data providers for flights, hotels and weather
                    (the language model is still required)

Adding a real flight provider: write a class with ``search_offers`` (see
``base.FlightProvider``) returning per-traveller prices, and return it from
``_flight_provider`` below. Nothing else changes.
"""

from __future__ import annotations

from src.config import settings
from src.providers.airports import load_directory
from src.providers.base import FlightProvider, Providers
from src.providers.hotels_structured import StructuredHotelProvider, load_hotels
from src.providers.hotels_tavily import TavilyHotelProvider
from src.providers.places import load_places
from src.providers.mock import MockFlightProvider, MockHotelProvider, MockWeatherProvider
from src.providers.timetable import load_timetable
from src.providers.weather_openweather import OpenWeatherProvider, load_climate


def _flight_provider() -> FlightProvider | None:
    if settings.AVIATIONSTACK_API_KEY:
        from src.providers.flights_aviationstack import AviationStackFlightProvider

        return AviationStackFlightProvider(settings.AVIATIONSTACK_API_KEY)

    return None


def _tavily_search():
    from src.mcp_servers.remote import tavily_mcp_search

    return tavily_mcp_search


def build_providers() -> Providers:
    directory = load_directory()
    places = load_places()
    timetable = load_timetable()
    climate = load_climate()

    if settings.PROVIDER_MODE == "demo":
        return Providers(
            directory=directory,
            places=places,
            timetable=timetable,
            flights=MockFlightProvider(),
            hotels=MockHotelProvider(),
            weather=MockWeatherProvider(),
            timeout_seconds=settings.AGENT_TIMEOUT_SECONDS,
        )

    tavily = TavilyHotelProvider(_tavily_search(), settings.TAVILY_API_KEY) if settings.TAVILY_API_KEY else None
    hotels = StructuredHotelProvider(fallback_provider=tavily, hotels_table=load_hotels())

    return Providers(
        directory=directory,
        places=places,
        timetable=timetable,
        flights=_flight_provider(),
        hotels=hotels,
        weather=OpenWeatherProvider(settings.OPENWEATHER_API_KEY, climate_table=climate),
        timeout_seconds=settings.AGENT_TIMEOUT_SECONDS,
    )
