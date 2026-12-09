import unittest
from datetime import date, datetime
from decimal import Decimal

from src.domain.models import (
    AgentResult, CostBreakdown, CostLine, FlightData, HotelOption, Money,
    RouteInfo, TripRequest, WeatherData, WeatherDay,
)
from src.domain.serde import from_dict, to_dict
from tests.helpers import NOW, directory, offer
import json


class SerdeTests(unittest.TestCase):
    def test_trip_request_round_trip(self):
        request = TripRequest(
            raw_query="x", origin="Nagpur", destinations=["Paris"],
            start_date=date(2026, 12, 1), end_date=date(2026, 12, 5), duration_days=5,
            travellers=2, budget_total=Money(Decimal("1500.50"), "inr"), budget_tier="mid",
        )

        data = to_dict(request)
        json.dumps(data)  # must be plain JSON

        self.assertEqual(from_dict(TripRequest, data), request)
        self.assertEqual(data["budget_total"]["currency"], "INR")

    def test_flight_data_round_trip_with_nested_objects(self):
        d = directory()
        route = RouteInfo(d.get("NAG"), d.get("CDG"), [], [d.get("ORY")])
        flights = FlightData(route=route, offers=[offer()], notes=["n"])

        data = to_dict(flights)
        json.dumps(data)

        restored = from_dict(FlightData, data)
        self.assertEqual(restored.route.destination.iata, "CDG")
        self.assertEqual(restored.offers[0].price, Money(Decimal(600), "USD"))
        self.assertEqual(restored.offers[0].departs_at, datetime(2026, 12, 1, 8, 0))

    def test_list_of_hotels_round_trip(self):
        from src.domain.models import SourceInfo
        hotels = [HotelOption("H", "http://x", "s", None, None, None, "web_result", SourceInfo("tavily", NOW))]
        restored = from_dict(list[HotelOption], to_dict(hotels))
        self.assertEqual(restored, hotels)

    def test_weather_and_cost_round_trip(self):
        weather = WeatherData("Paris", [WeatherDay(date(2026, 12, 1), "rain", 3.0, 8.5, 0.4, "forecast")])
        self.assertEqual(from_dict(WeatherData, to_dict(weather)), weather)

        cost = CostBreakdown("INR", [CostLine("a", Money(Decimal(5), "INR"), "estimate", None)])
        self.assertEqual(from_dict(CostBreakdown, to_dict(cost)), cost)

    def test_none_stays_none(self):
        self.assertIsNone(from_dict(CostBreakdown, None))


if __name__ == "__main__":
    unittest.main()
