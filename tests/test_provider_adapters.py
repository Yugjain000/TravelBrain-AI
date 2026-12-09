import json
import unittest
from datetime import date

from src.domain.errors import NotConfigured, ProviderError
from src.providers.hotels_tavily import (
    TavilyHotelProvider, build_query, clean_text, extract_results, looks_like_prose, strip_prices,
)
from src.providers.weather_openweather import OpenWeatherProvider, parse_forecast
from tests.helpers import TODAY

FORECAST = {
    "list": [
        {"dt_txt": "2026-10-31 00:00:00", "main": {"temp": 8, "temp_min": 7.0, "temp_max": 9.0}, "weather": [{"description": "light rain"}], "pop": 0.6},
        {"dt_txt": "2026-10-31 12:00:00", "main": {"temp": 12, "temp_min": 11.0, "temp_max": 13.5}, "weather": [{"description": "light rain"}], "pop": 0.2},
        {"dt_txt": "2026-10-31 18:00:00", "main": {"temp": 10, "temp_min": 9.5, "temp_max": 10.5}, "weather": [{"description": "clear sky"}], "pop": 0.0},
        {"dt_txt": "2026-11-01 12:00:00", "main": {"temp": 14}, "weather": [{"description": "clear sky"}]},
        {"dt_txt": "broken"},
    ]
}
CURRENT = {"main": {"temp": 11.2}, "weather": [{"description": "mist"}]}


def fake_http(responses):
    seen = []

    def get(url, params, timeout):
        seen.append((url, params))
        for suffix, reply in responses.items():
            if url.endswith(suffix):
                return reply
        return 404, {"message": "not found"}

    get.seen = seen
    return get


class OpenWeatherTests(unittest.IsolatedAsyncioTestCase):
    def test_forecast_collapses_to_one_row_per_day(self):
        days = parse_forecast(FORECAST)
        self.assertEqual([d.day for d in days], [date(2026, 10, 31), date(2026, 11, 1)])
        first = days[0]
        self.assertEqual((first.temp_min_c, first.temp_max_c), (7.0, 13.5))
        self.assertEqual(first.summary, "light rain")
        self.assertEqual(first.precip_chance, 0.6)
        self.assertIsNone(days[1].precip_chance)  # unknown stays unknown

    async def test_trip_dates_inside_range_return_forecast(self):
        http = fake_http({"forecast": (200, FORECAST), "weather": (200, CURRENT)})
        p = OpenWeatherProvider("KEY", http)
        data = await p.get_weather("Paris", 49.0, 2.5, date(2026, 10, 31), date(2026, 11, 1), TODAY)
        self.assertEqual(len(data.days), 2)
        self.assertEqual(data.current.temp_min_c, 11.2)
        self.assertEqual(data.notes, [])
        # coordinates, metric units and the key were sent
        params = http.seen[0][1]
        self.assertEqual((params["lat"], params["lon"], params["units"]), (49.0, 2.5, "metric"))

    async def test_dates_beyond_range_say_so(self):
        http = fake_http({"forecast": (200, FORECAST), "weather": (200, CURRENT)})
        data = await OpenWeatherProvider("KEY", http).get_weather(
            "Paris", 1, 1, date(2026, 12, 1), date(2026, 12, 5), TODAY)
        self.assertEqual(data.days, [])
        self.assertIn("No forecast is available", data.notes[0])
        self.assertIn("2026-11-01", data.notes[0])

    async def test_no_dates_returns_current_conditions_only(self):
        http = fake_http({"forecast": (200, FORECAST), "weather": (200, CURRENT)})
        data = await OpenWeatherProvider("KEY", http).get_weather("Paris", 1, 1, None, None, TODAY)
        self.assertEqual(data.days, [])
        self.assertIsNotNone(data.current)

    async def test_missing_key(self):
        with self.assertRaises(NotConfigured):
            await OpenWeatherProvider(None, fake_http({})).get_weather("P", 1, 1, None, None, TODAY)

    async def test_http_errors_are_classified_and_never_leak_the_key(self):
        for status, transient in ((401, False), (429, True), (503, True)):
            p = OpenWeatherProvider("SECRET123", fake_http({"forecast": (status, {"message": "bad"})}))
            with self.assertRaises(ProviderError) as ctx:
                await p.get_weather("P", 1, 1, None, None, TODAY)
            self.assertEqual(ctx.exception.transient, transient)
            self.assertNotIn("SECRET123", str(ctx.exception))


class TavilyTests(unittest.IsolatedAsyncioTestCase):
    RESULTS = {"results": [
        {"title": "Top 10 hotels in Paris", "url": "https://example.com/a", "content": "guests enjoy a quiet stay near the river and the old town with friendly staff " * 8},
        {"title": "", "url": "https://example.com/b", "content": "skipped, no title"},
        {"title": "Paris hotel deals", "url": "https://example.com/c", "content": "Short."},
    ]}

    def test_extract_from_dict_list_and_mcp_blocks(self):
        self.assertEqual(len(extract_results(self.RESULTS)), 3)
        self.assertEqual(len(extract_results(self.RESULTS["results"])), 3)
        self.assertEqual(len(extract_results(json.dumps(self.RESULTS))), 3)
        blocks = [{"type": "text", "text": json.dumps(self.RESULTS)}]
        self.assertEqual(len(extract_results(blocks)), 3)
        self.assertEqual(extract_results("plain prose, not json"), [])
        self.assertEqual(extract_results(None), [])

    async def test_results_are_labelled_web_results_with_no_price(self):
        async def search(query):
            return self.RESULTS

        options = await TavilyHotelProvider(search, "k").search("Paris", date(2026, 12, 1), None, 2, "mid")
        self.assertEqual(len(options), 2)  # the untitled one is dropped
        self.assertTrue(all(o.kind == "web_result" and o.nightly_price is None for o in options))
        self.assertLessEqual(len(options[0].snippet), 281)  # cut at a word boundary, then an ellipsis
        self.assertTrue(options[0].snippet.endswith("\u2026"))

    async def test_unreadable_response_is_an_error_not_an_empty_success(self):
        async def search(query):
            return "garbage"

        with self.assertRaises(ProviderError):
            await TavilyHotelProvider(search, "k").search("Paris", None, None, 1, None)

    async def test_missing_key(self):
        with self.assertRaises(NotConfigured):
            await TavilyHotelProvider(None, None).search("Paris", None, None, 1, None)

    def test_query_is_specific_and_does_not_echo_the_whole_prompt(self):
        q = build_query("Paris", date(2026, 12, 1), None, 2, "mid")
        self.assertEqual(q, "hotels in Paris mid-range December 2026 for 2 guests")



class HotelCleaningTests(unittest.IsolatedAsyncioTestCase):
    """Titles and snippets copied from a real run (Manali), where prices in four currencies leaked through."""

    def test_real_titles_lose_their_prices(self):
        cases = {
            "10 Best Man\u0101li Hotels, India (From Rp 141,672)": "10 Best Man\u0101li Hotels, India",
            "THE 10 BEST Hotels in Manali, India 2026 (from $10)": "THE 10 BEST Hotels in Manali, India 2026",
            "14 Best Hotels in Manali. Hotels from $7/night - KAYAK": "14 Best Hotels in Manali. Hotels - KAYAK",
        }
        for raw, clean in cases.items():
            self.assertEqual(clean_text(raw), clean, raw)

    def test_snippet_prices_in_several_currencies_are_removed(self):
        out = clean_text("Hotels in Manali: Up to 60% off, Hotel Booking Starts @ Rs ... parking Per night, 2 guests \u20b92,167\u20b91,235. FabHotel is good.")
        for bad in ("2,167", "1,235", "60%", "Rs"):
            self.assertNotIn(bad, out)
        self.assertIn("FabHotel is good", out)

    def test_ui_text_markdown_and_newlines_become_one_clean_line(self):
        raw = "Hotel Ambika Bliss\nManali, HP, India\n9.0Wonderful(57)\nFree Wi-Fi\n$21+\nCheck availability\n## Frequently Asked"
        out = clean_text(raw)
        self.assertNotIn("\n", out)
        self.assertNotIn("$21", out)
        self.assertNotIn("Check availability", out)
        self.assertNotIn("##", out)

    def test_long_text_is_cut_at_a_word_boundary(self):
        out = clean_text("word " * 200, 50)
        self.assertLessEqual(len(out), 51)
        self.assertTrue(out.endswith("\u2026"))
        self.assertNotIn("wor\u2026", out)

    def test_text_without_prices_is_unchanged(self):
        self.assertEqual(clean_text("Comfortable rooms near Mall Road"), "Comfortable rooms near Mall Road")

    async def test_provider_output_has_no_price_text(self):
        raw = {"results": [{"title": "Top Manali hotels (From Rp 141,672)", "url": "https://x.example", "content": "Rooms from $21+ per night. Guests enjoy a restaurant and a quiet garden near the main market. Check availability"}]}

        async def search(query):
            return raw

        options = await TavilyHotelProvider(search, "k").search("Manali", None, None, 1, None)
        self.assertEqual(options[0].name, "Top Manali hotels")
        self.assertNotIn("$", options[0].snippet)
        self.assertNotIn("Check availability", options[0].snippet)



# Text copied from the second real run (Manali), after the first cleaning fix.
CHROME = ("Sat, 31 Oct \u2014 Sun, 1 Nov 2 guests Where to?Manali Check-in & check-outSat, 31 Oct \u2014 Sun, 1 Nov "
          "Guests2 guests +91-70-4242-4242About usCorporate enquiry Filter by: Price per night Other filters Popular localities")
PROSE = ("For those looking for a bit of excitement, Hotel Devlok will put you amongst the action with adventure "
         "tourism outposts and the Manali Nature Park a 10-minute walk away.")


class SecondRunCleaningTests(unittest.IsolatedAsyncioTestCase):
    def test_starts_at_a_price_leaves_no_orphan_number(self):
        out = clean_text("Hotels in Manali: Up to 60% off, Hotel Booking Starts @ Rs.1307")
        self.assertEqual(out, "Hotels in Manali: Hotel Booking")
        self.assertNotIn("1307", out)

    def test_starts_at_dots_still_works(self):
        self.assertNotIn("Rs", clean_text("Hotel Booking Starts @ Rs ... parking"))

    def test_rupiah_and_dollar_fragments_are_removed(self):
        self.assertNotIn("647", clean_text("Price from Rp 647,957 1 night, 2 adults"))
        self.assertNotIn("$", clean_text("Hotels from $7/night - KAYAK"))

    def test_page_chrome_is_not_prose_but_a_description_is(self):
        self.assertFalse(looks_like_prose(clean_text(CHROME)))
        self.assertTrue(looks_like_prose(clean_text(PROSE)))
        self.assertFalse(looks_like_prose("Filter by: Price per night Other filters Popular localities"))

    async def test_provider_drops_chrome_snippets_but_keeps_the_title_and_good_snippets(self):
        raw = {"results": [
            {"title": "Hotels in Manali: Up to 60% off, Hotel Booking Starts @ Rs.1307", "url": "https://a.example", "content": CHROME},
            {"title": "14 Best Hotels in Manali", "url": "https://b.example", "content": PROSE},
        ]}

        async def search(query):
            return raw

        options = await TavilyHotelProvider(search, "k").search("Manali", None, None, 1, None)
        self.assertEqual(options[0].name, "Hotels in Manali: Hotel Booking")
        self.assertIsNone(options[0].snippet)
        self.assertIn("Hotel Devlok", options[1].snippet)


if __name__ == "__main__":
    unittest.main()
