import unittest
from datetime import date
from decimal import Decimal

from src.agents.budget import compute_cost, load_spend_table
from src.domain.models import FlightData, HotelOption, Money, SourceInfo, TripRequest
from tests.helpers import NOW, offer

TABLE = {"INR": {"mid": {"lodging": 1000, "daily": 500}, "budget": {"lodging": 500, "daily": 250}},
         "USD": {"mid": {"lodging": 100, "daily": 50}}}


def req(**kw):
    base = dict(raw_query="q", destinations=["Paris"], duration_days=5, travellers=2,
                budget_total=Money(Decimal(100000), "INR"), budget_tier="mid")
    base.update(kw)
    return TripRequest(**base)


def line(cost, prefix):
    return next(l for l in cost.lines if l.label.startswith(prefix))


class BudgetTests(unittest.TestCase):
    def test_estimates_are_maths_not_guesses(self):
        c = compute_cost(req(), None, None, TABLE)
        # lodging: 1000 x 4 nights x 1 room (ceil(2/2)); daily: 500 x 5 days x 2 people
        self.assertEqual(line(c, "Lodging").amount.amount, Decimal("4000.00"))
        self.assertEqual(line(c, "Food").amount.amount, Decimal("5000.00"))
        self.assertEqual(line(c, "Lodging").basis, "estimate")
        self.assertEqual(c.known_total.amount, Decimal("9000.00"))

    def test_flights_without_data_are_unavailable_never_estimated(self):
        c = compute_cost(req(), None, None, TABLE)
        self.assertEqual(line(c, "Flights").basis, "unavailable")
        self.assertIsNone(line(c, "Flights").amount)
        self.assertFalse(c.complete)

    def test_real_flight_price_is_multiplied_by_travellers(self):
        flights = FlightData(offers=[offer(100, "INR")])
        c = compute_cost(req(), flights, None, TABLE)
        self.assertEqual(line(c, "Flights").amount.amount, Decimal("200.00"))
        self.assertEqual(line(c, "Flights").basis, "real")
        self.assertTrue(c.complete)
        self.assertEqual(c.per_person.amount, Decimal("4600.00"))

    def test_foreign_currency_is_left_out_not_converted(self):
        flights = FlightData(offers=[offer(600, "USD")])
        c = compute_cost(req(), flights, None, TABLE)
        self.assertEqual(c.known_total.amount, Decimal("9000.00"))
        self.assertFalse(c.complete)
        self.assertTrue(any("exchange-rate" in n for n in c.notes))

    def test_real_hotel_price_beats_the_estimate(self):
        hotel = HotelOption("H", None, None, Money(Decimal(3000), "INR"), None, None, "listing", SourceInfo("p", NOW))
        c = compute_cost(req(travellers=3), None, [hotel], TABLE)
        # 3000 x 4 nights x 2 rooms (3 travellers)
        self.assertEqual(line(c, "Lodging").amount.amount, Decimal("24000.00"))
        self.assertEqual(line(c, "Lodging").basis, "real")

    def test_web_results_without_prices_do_not_become_prices(self):
        hotel = HotelOption("Best hotels", "u", "s", None, None, None, "web_result", SourceInfo("t", NOW))
        c = compute_cost(req(), None, [hotel], TABLE)
        self.assertEqual(line(c, "Lodging").basis, "estimate")

    def test_over_budget_detected_with_numeric_suggestions(self):
        c = compute_cost(req(budget_total=Money(Decimal(8000), "INR")), None, None, TABLE)
        self.assertEqual(c.budget_status, "over")
        self.assertTrue(any("budget level" in s or "budget" in s for s in c.suggestions))
        self.assertTrue(any("Each day removed" in s for s in c.suggestions))

    def test_within_budget_requires_a_complete_total(self):
        flights = FlightData(offers=[offer(100, "INR")])
        self.assertEqual(compute_cost(req(), flights, None, TABLE).budget_status, "within")
        self.assertEqual(compute_cost(req(), None, None, TABLE).budget_status, "unknown")

    def test_no_budget_given(self):
        c = compute_cost(req(budget_total=None), None, None, TABLE)
        self.assertEqual(c.budget_status, "no_budget")

    def test_currency_without_table_row_gives_unavailable_lines(self):
        c = compute_cost(req(budget_total=Money(Decimal(500), "JPY")), None, None, TABLE)
        self.assertEqual(line(c, "Lodging").basis, "unavailable")
        self.assertIsNone(c.known_total)

    def test_missing_tier_assumes_mid_and_says_so(self):
        c = compute_cost(req(budget_tier=None), None, None, TABLE)
        self.assertTrue(any("mid-range" in n for n in c.notes))

    def test_bundled_table_loads_and_covers_main_currencies(self):
        table = load_spend_table()
        for code in ("USD", "EUR", "GBP", "INR"):
            self.assertEqual(set(table[code]), {"budget", "mid", "luxury"})


if __name__ == "__main__":
    unittest.main()


class AssumedCurrencyTests(unittest.TestCase):
    def test_no_budget_uses_the_departure_countrys_currency(self):
        c = compute_cost(req(budget_total=None), None, None, TABLE, origin_country="IN")
        self.assertEqual(c.currency, "INR")
        self.assertEqual(line(c, "Lodging").basis, "estimate")
        self.assertTrue(any("INR is assumed" in n for n in c.notes))

    def test_unknown_country_falls_back_to_usd(self):
        c = compute_cost(req(budget_total=None), None, None, TABLE, origin_country="ZZ")
        self.assertEqual(c.currency, "USD")

    def test_a_stated_budget_currency_is_never_overridden(self):
        c = compute_cost(req(), None, None, TABLE, origin_country="US")
        self.assertEqual(c.currency, "INR")
        self.assertFalse(any("is assumed" in n for n in c.notes))
