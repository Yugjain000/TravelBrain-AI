import asyncio
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from src.agents.flight_agent import run_flight_agent
from src.agents.hotel_agent import run_hotel_agent
from src.agents.weather_agent import run_weather_agent
from src.domain.errors import NotConfigured, ProviderError
from src.domain.models import TripRequest, WeatherData, WeatherDay
from src.providers.mock import MockFlightProvider, MockHotelProvider, MockWeatherProvider
from tests.helpers import TODAY, offer, providers


def request(**kw):
    base = dict(raw_query="q", origin="Nagpur", destinations=["Paris"],
                start_date=date(2026, 12, 1), end_date=date(2026, 12, 5),
                duration_days=5, travellers=2)
    base.update(kw)
    return TripRequest(**base)


class StubFlights:
    name = "stub"

    def __init__(self, offers=None, error=None):
        self.offers, self.error, self.calls = offers or [], error, 0

    async def search_offers(self, origin, destination, depart, return_date, travellers):
        self.calls += 1
        if self.error:
            raise self.error
        return self.offers


class FlightAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_provider_gives_route_but_no_invented_fares(self):
        r = await run_flight_agent(request(), providers(flights=None))
        self.assertEqual(r.status, "partial")
        self.assertEqual(r.data.route.origin.iata, "NAG")
        self.assertEqual(r.data.route.destination.iata, "CDG")
        self.assertEqual(r.data.offers, [])
        self.assertIn("Live fares are unavailable", r.errors[0])

    async def test_offers_are_returned_cheapest_first(self):
        stub = StubFlights([offer(900), offer(400), offer(650)])
        r = await run_flight_agent(request(), providers(flights=stub))
        self.assertEqual(r.status, "ok")
        self.assertEqual([o.price.amount for o in r.data.offers], [Decimal(400), Decimal(650), Decimal(900)])

    async def test_provider_failure_degrades_to_partial_with_reason(self):
        stub = StubFlights(error=ProviderError("HTTP 500", transient=False))
        r = await run_flight_agent(request(), providers(flights=stub))
        self.assertEqual(r.status, "partial")
        self.assertIn("HTTP 500", r.errors[0])
        self.assertIsNotNone(r.data.route)

    async def test_not_configured_provider_is_reported(self):
        stub = StubFlights(error=NotConfigured("no key"))
        r = await run_flight_agent(request(), providers(flights=stub))
        self.assertEqual(r.status, "partial")

    async def test_transient_failure_is_retried_once(self):
        class Flaky(StubFlights):
            async def search_offers(self, *a):
                self.calls += 1
                if self.calls == 1:
                    raise ProviderError("429", transient=True)
                return [offer()]

        stub = Flaky()
        p = providers(flights=stub, retries=1)
        r = await run_flight_agent(request(), p)
        self.assertEqual((r.status, stub.calls), ("ok", 2))

    async def test_missing_origin_is_skipped_not_guessed(self):
        r = await run_flight_agent(request(origin=None), providers(flights=StubFlights([offer()])))
        self.assertEqual(r.status, "skipped")

    async def test_missing_date_returns_route_without_searching(self):
        stub = StubFlights([offer()])
        r = await run_flight_agent(request(start_date=None, end_date=None), providers(flights=stub))
        self.assertEqual((r.status, stub.calls), ("partial", 0))
        self.assertIsNotNone(r.data.route)

    async def test_unresolvable_destination_fails_with_reason(self):
        r = await run_flight_agent(request(destinations=["Europe"]), providers(flights=StubFlights()))
        self.assertEqual(r.status, "failed")
        self.assertIn("destination airport", r.errors[0])

    async def test_second_destination_is_noted(self):
        r = await run_flight_agent(request(destinations=["Paris", "Rome"]), providers(flights=None))
        self.assertTrue(any("Paris only" in n for n in r.data.notes))

    async def test_mock_provider_runs_end_to_end(self):
        r = await run_flight_agent(request(), providers(flights=MockFlightProvider()))
        self.assertEqual(r.status, "ok")
        self.assertTrue(r.data.offers[0].source.is_sample)


class HotelAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_provider(self):
        r = await run_hotel_agent(request(), providers(hotels=None))
        self.assertEqual(r.status, "failed")

    async def test_provider_error_is_contained(self):
        class Bad:
            name = "bad"
            async def search(self, *a):
                raise ProviderError("nope")
        r = await run_hotel_agent(request(), providers(hotels=Bad()))
        self.assertEqual(r.status, "failed")
        self.assertIn("nope", r.errors[0])

    async def test_mock_ok(self):
        r = await run_hotel_agent(request(), providers(hotels=MockHotelProvider()))
        self.assertEqual((r.status, len(r.data)), ("ok", 2))

    async def test_empty_results_are_partial(self):
        class Empty:
            name = "e"
            async def search(self, *a):
                return []
        r = await run_hotel_agent(request(), providers(hotels=Empty()))
        self.assertEqual(r.status, "partial")


class WeatherAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_forecast_for_trip_dates(self):
        r = await run_weather_agent(
            request(start_date=date(2026, 11, 1), end_date=date(2026, 11, 3)),
            providers(weather=MockWeatherProvider()),
        )
        self.assertEqual(r.status, "ok")
        self.assertEqual(len(r.data.days), 3)

    async def test_dates_beyond_forecast_range_are_partial_not_made_up(self):
        r = await run_weather_agent(request(), providers(weather=MockWeatherProvider()))
        self.assertEqual(r.status, "partial")
        self.assertEqual(r.data.days, [])

    async def test_partial_weather_always_explains_why(self):
        r = await run_weather_agent(request(), providers(weather=MockWeatherProvider()))
        self.assertEqual(r.status, "partial")
        self.assertTrue(r.errors and "No forecast" in r.errors[0])

    async def test_unknown_destination_fails_cleanly(self):
        r = await run_weather_agent(request(destinations=["Atlantis"]), providers(weather=MockWeatherProvider()))
        self.assertEqual(r.status, "failed")

    async def test_timeout_is_contained(self):
        class Slow:
            name = "slow"
            async def get_weather(self, *a):
                await asyncio.sleep(2)
        r = await run_weather_agent(request(), providers(weather=Slow(), timeout_seconds=0.05))
        self.assertEqual(r.status, "failed")
        self.assertIn("timed out", r.errors[0])


if __name__ == "__main__":
    unittest.main()
