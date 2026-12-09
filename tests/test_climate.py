import unittest
from datetime import date
from src.providers.weather_openweather import (
    OpenWeatherProvider,
    load_climate,
    parse_forecast,
)
from tests.helpers import TODAY

FORECAST_TWO_DAYS = {
    "list": [
        {"dt_txt": "2026-10-31 12:00:00", "main": {"temp": 12, "temp_min": 11.0, "temp_max": 13.0}, "weather": [{"description": "clear sky"}], "pop": 0.0},
        {"dt_txt": "2026-11-01 12:00:00", "main": {"temp": 14, "temp_min": 13.0, "temp_max": 15.0}, "weather": [{"description": "clear sky"}], "pop": 0.0},
    ]
}
CURRENT = {"main": {"temp": 15.0}, "weather": [{"description": "clear sky"}]}


def fake_http(responses):
    def get(url, params, timeout):
        for suffix, reply in responses.items():
            if url.endswith(suffix):
                return reply
        return 404, {"message": "not found"}
    return get


class ClimateFallbackTests(unittest.TestCase):
    def setUp(self):
        self.climate = load_climate()

    def test_load_climate_table(self):
        self.assertIsInstance(self.climate, dict)
        self.assertGreaterEqual(len(self.climate), 20)
        self.assertIn("delhi", self.climate)
        self.assertIn("manali", self.climate)
        self.assertIn("goa", self.climate)
        self.assertIn("paris", self.climate)

    def test_climate_entry_structure(self):
        delhi = self.climate["delhi"]
        self.assertEqual(delhi["name"], "Delhi")
        self.assertEqual(len(delhi["months"]), 12)
        jan = delhi["months"]["1"]
        self.assertEqual(len(jan), 4)  # min, max, summary, precip_chance
        self.assertLess(jan[0], jan[1])  # min < max
        self.assertIsInstance(jan[2], str)
        self.assertIsInstance(jan[3], (int, float))

    def test_climate_days_generation(self):
        provider = OpenWeatherProvider("KEY", fake_http({}), climate_table=self.climate)
        days = provider._climate_days("Delhi", date(2026, 12, 1), date(2026, 12, 3))
        self.assertEqual(len(days), 3)
        for d in days:
            self.assertEqual(d.kind, "climate_average")
            self.assertIn("climate average", d.summary)
            self.assertGreater(d.temp_max_c, d.temp_min_c)

    def test_climate_days_case_and_alias_insensitive(self):
        provider = OpenWeatherProvider("KEY", fake_http({}), climate_table=self.climate)
        days_upper = provider._climate_days("DELHI", date(2026, 12, 1), date(2026, 12, 1))
        days_mixed = provider._climate_days("New Delhi", date(2026, 12, 1), date(2026, 12, 1))
        self.assertEqual(len(days_upper), 1)
        self.assertEqual(len(days_mixed), 1)
        self.assertEqual(days_upper[0].temp_min_c, days_mixed[0].temp_min_c)

    def test_year_boundary_crossing(self):
        provider = OpenWeatherProvider("KEY", fake_http({}), climate_table=self.climate)
        days = provider._climate_days("Goa", date(2026, 12, 30), date(2027, 1, 2))
        self.assertEqual(len(days), 4)
        # First two days in Dec (month 12), next two in Jan (month 1)
        self.assertEqual(days[0].day.month, 12)
        self.assertEqual(days[1].day.month, 12)
        self.assertEqual(days[2].day.month, 1)
        self.assertEqual(days[3].day.month, 1)
        for d in days:
            self.assertEqual(d.kind, "climate_average")

    def test_unknown_destination_returns_empty_list(self):
        provider = OpenWeatherProvider("KEY", fake_http({}), climate_table=self.climate)
        days = provider._climate_days("Atlantis", date(2026, 12, 1), date(2026, 12, 3))
        self.assertEqual(days, [])


if __name__ == "__main__":
    unittest.main()
