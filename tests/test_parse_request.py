import unittest
from datetime import date

from src.agents.parse_request import build_request, extract_json, parse_trip_request
from src.domain.errors import ParseError
from tests.helpers import FakeLLM, TODAY, directory, parse_reply


def parse(**fields):
    llm = FakeLLM(parse=parse_reply(**fields))
    return parse_trip_request("q", llm, directory(), TODAY)


class ParseTests(unittest.TestCase):
    def test_complete_request_needs_no_clarification(self):
        o = parse()
        self.assertIsNone(o.clarification)
        self.assertEqual(o.request.origin, "Nagpur")
        self.assertEqual(o.request.end_date, date(2026, 12, 5))  # start + 5 days - 1
        self.assertEqual(str(o.request.budget_total), "200,000.00 INR")
        self.assertEqual(o.request.budget_tier, "mid")

    def test_json_inside_fences_and_chatter_is_found(self):
        self.assertEqual(extract_json('Sure!\n```json\n{"a": 1}\n```\nDone.'), {"a": 1})

    def test_garbage_reply_raises(self):
        with self.assertRaises(ParseError):
            extract_json("I cannot help with that")

    def test_garbage_reply_becomes_a_question_not_a_crash(self):
        o = parse_trip_request("q", lambda s, u: "no json here", directory(), TODAY)
        self.assertIn("city", o.clarification)

    def test_region_destination_asks_for_a_city(self):
        o = parse(destinations=["Europe"])
        self.assertIn("Europe", o.clarification)

    def test_ambiguous_city_lists_airports(self):
        from src.providers.airports import AirportDirectory
        d = AirportDirectory({
            "SPA": {"name": "A", "city": "Springfield", "country": "US", "lat": 1, "lon": 1},
            "SPB": {"name": "B", "city": "Springfield", "country": "US", "lat": 2, "lon": 2},
        })
        o = parse_trip_request("q", FakeLLM(parse=parse_reply(destinations=["Springfield"])), d, TODAY)
        self.assertIn("SPA", o.clarification)
        self.assertIn("SPB", o.clarification)

    def test_missing_duration_is_asked(self):
        o = parse(duration_days=None, start_date=None)
        self.assertIn("How many days", o.clarification)

    def test_missing_origin_is_not_blocking(self):
        self.assertIsNone(parse(origin=None).clarification)

    def test_past_start_date_is_dropped_with_warning(self):
        o = parse(start_date="2020-01-01")
        self.assertIsNone(o.request.start_date)
        self.assertTrue(any("past" in w for w in o.warnings))

    def test_end_before_start_is_dropped(self):
        o = parse(start_date="2026-12-10", end_date="2026-12-01", duration_days=None)
        self.assertIsNone(o.request.end_date)

    def test_dates_win_over_stated_length(self):
        o = parse(start_date="2026-12-01", end_date="2026-12-04", duration_days=10)
        self.assertEqual(o.request.duration_days, 4)
        self.assertTrue(o.warnings)

    def test_bad_values_are_cleaned(self):
        request, _ = build_request("q", {
            "destinations": ["Paris", "Rome", "Venice"], "travellers": 500,
            "budget_amount": -5, "budget_currency": "inr", "budget_tier": "weird",
            "duration_days": "abc", "start_date": "not a date",
        }, TODAY)
        self.assertEqual(request.destinations, ["Paris", "Rome"])
        self.assertEqual(request.travellers, 1)
        self.assertIsNone(request.budget_total)
        self.assertIsNone(request.budget_tier)
        self.assertIsNone(request.duration_days)
        self.assertIsNone(request.start_date)

    def test_tier_words_are_normalised(self):
        self.assertEqual(parse(budget_tier="mid-range").request.budget_tier, "mid")
        self.assertEqual(parse(budget_tier="Luxury").request.budget_tier, "luxury")
        self.assertEqual(parse(budget_tier="cheap").request.budget_tier, "budget")

    def test_empty_query_asks_and_never_calls_the_model(self):
        called = []
        o = parse_trip_request("   ", lambda s, u: called.append(1), directory(), TODAY)
        self.assertTrue(o.needs_input)
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()


class OriginClarificationTests(unittest.TestCase):
    def test_unknown_origin_is_asked_about_not_silently_dropped(self):
        o = parse(origin="Atlantis")
        self.assertIn("departure city", o.clarification)

    def test_misspelled_origin_gets_a_suggestion(self):
        o = parse(origin="Nagpurr")
        self.assertIn("Did you mean Nagpur", o.clarification)

    def test_known_origin_needs_no_question(self):
        self.assertIsNone(parse(origin="Nagpur").clarification)

    def test_ambiguous_origin_lists_airports(self):
        from src.providers.airports import AirportDirectory
        d = AirportDirectory({
            "SPA": {"name": "A", "city": "Springfield", "country": "US", "lat": 1, "lon": 1},
            "SPB": {"name": "B", "city": "Springfield", "country": "US", "lat": 2, "lon": 2},
            "CDG": {"name": "C", "city": "Paris", "country": "FR", "lat": 3, "lon": 3},
        }, {"paris": "CDG"})
        o = parse_trip_request(
            "q", FakeLLM(parse=parse_reply(origin="Springfield")), d, TODAY)
        self.assertIn("SPA", o.clarification)
        self.assertIn("departure city", o.clarification)
