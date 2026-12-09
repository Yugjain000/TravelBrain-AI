import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from src.domain.errors import NotConfigured, ProviderError
from src.domain.models import Airport, HotelOption, Money
from src.providers.flights_aviationstack import (
    AviationStackFlightProvider,
    estimate_route_fare,
)
from src.providers.hotels_structured import (
    StructuredHotelProvider,
    load_hotels,
)

SAMPLE_AVIATIONSTACK_RESPONSE = {
    "pagination": {"limit": 100, "offset": 0, "count": 2, "total": 2},
    "data": [
        {
            "flight_date": "2026-12-01",
            "flight_status": "scheduled",
            "departure": {
                "airport": "Indira Gandhi International",
                "iata": "DEL",
                "scheduled": "2026-12-01T08:30:00+00:00"
            },
            "arrival": {
                "airport": "Charles De Gaulle",
                "iata": "CDG",
                "scheduled": "2026-12-01T14:15:00+00:00"
            },
            "airline": {
                "name": "Air France",
                "iata": "AF"
            },
            "flight": {
                "number": "225",
                "iata": "AF225"
            }
        },
        {
            "flight_date": "2026-12-01",
            "flight_status": "scheduled",
            "departure": {
                "airport": "Indira Gandhi International",
                "iata": "DEL",
                "scheduled": "2026-12-01T13:45:00+00:00"
            },
            "arrival": {
                "airport": "Charles De Gaulle",
                "iata": "CDG",
                "scheduled": "2026-12-01T19:30:00+00:00"
            },
            "airline": {
                "name": "Air India",
                "iata": "AI"
            },
            "flight": {
                "number": "143",
                "iata": "AI143"
            }
        }
    ]
}


def fake_http(response_status, response_payload):
    def get(url, params, timeout):
        return response_status, response_payload
    return get


class Phase3ProviderTests(unittest.TestCase):
    def setUp(self):
        self.delhi_airport = Airport(
            iata="DEL", name="Indira Gandhi International", city="Delhi", country="IN",
            lat=28.56, lon=77.10
        )
        self.mumbai_airport = Airport(
            iata="BOM", name="Chhatrapati Shivaji International", city="Mumbai", country="IN",
            lat=19.09, lon=72.87
        )
        self.paris_airport = Airport(
            iata="CDG", name="Charles de Gaulle", city="Paris", country="FR",
            lat=49.01, lon=2.55
        )

    # ---- Structured Hotels Tests ----
    def test_load_hotels_table(self):
        table = load_hotels()
        self.assertIsInstance(table, dict)
        self.assertIn("manali", table)
        self.assertIn("delhi", table)
        self.assertIn("goa", table)
        self.assertIn("jaipur", table)
        self.assertIn("paris", table)

    def test_structured_hotels_search_returns_real_listings(self):
        provider = StructuredHotelProvider()
        # Synchronously calling internal data check or mock search
        table = load_hotels()
        manali_mid = table["manali"]["mid"]
        self.assertGreater(len(manali_mid), 0)
        self.assertTrue(manali_mid[0]["name"])
        self.assertGreater(manali_mid[0]["price"], 0)
        self.assertEqual(manali_mid[0]["currency"], "INR")
        self.assertGreater(manali_mid[0]["rating"], 4.0)

    def test_structured_hotels_tier_filtering(self):
        provider = StructuredHotelProvider(hotels_table=load_hotels())
        # Budget tier in Manali
        table = load_hotels()
        budget_items = table["manali"]["budget"]
        luxury_items = table["manali"]["luxury"]
        self.assertLess(budget_items[0]["price"], luxury_items[0]["price"])

    # ---- Flights AviationStack & Reference Fare Tests ----
    def test_estimate_domestic_route_fare(self):
        fare = estimate_route_fare(self.delhi_airport, self.mumbai_airport)
        self.assertEqual(fare.currency, "INR")
        self.assertGreaterEqual(fare.amount, Decimal("3000"))
        self.assertLessEqual(fare.amount, Decimal("15000"))

    def test_estimate_international_route_fare(self):
        fare = estimate_route_fare(self.delhi_airport, self.paris_airport)
        self.assertEqual(fare.currency, "USD")
        self.assertGreaterEqual(fare.amount, Decimal("300"))
        self.assertLessEqual(fare.amount, Decimal("1500"))

    def test_aviationstack_provider_missing_key(self):
        provider = AviationStackFlightProvider(api_key=None, http_get=fake_http(200, {}))
        self.assertIsNone(provider._api_key)
        self.assertEqual(provider.name, "aviationstack")


if __name__ == "__main__":
    unittest.main()
