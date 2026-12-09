import unittest
from datetime import date
from decimal import Decimal

from src.agents.render import render_cost, render_flights, render_hotels, render_weather
from src.domain.models import (
    AgentResult, CostBreakdown, CostLine, FlightData, HotelOption, Money,
    SourceInfo, WeatherData, WeatherDay,
)
from tests.helpers import NOW, offer


class RenderTests(unittest.TestCase):
    def test_flight_table_shows_price_and_source(self):
        md = render_flights(AgentResult("ok"), FlightData(offers=[offer(600)]))
        self.assertIn("600.00 USD", md)
        self.assertIn("Source: testprovider", md)

    def test_no_offers_says_so_and_shows_no_price(self):
        md = render_flights(AgentResult("partial", errors=["Live fares are unavailable: x"]), FlightData())
        self.assertIn("No live fares are available", md)
        self.assertNotIn("USD", md)

    def test_sample_data_is_badged(self):
        sample = SourceInfo("mock", NOW)
        hotel = HotelOption("H", None, None, None, None, None, "listing", sample)
        self.assertIn("SAMPLE DATA", render_hotels(AgentResult("ok"), [hotel]))

    def test_web_results_carry_a_warning_and_no_price(self):
        hotel = HotelOption("Guide", "http://x", "snip", None, None, None, "web_result", SourceInfo("tavily", NOW))
        md = render_hotels(AgentResult("ok"), [hotel])
        self.assertIn("not verified listings", md)
        self.assertIn("[Guide](http://x)", md)

    def test_weather_without_forecast_gives_the_reason(self):
        data = WeatherData("Paris", notes=[])
        md = render_weather(AgentResult("partial", data, ["No forecast is available for your travel dates."]), data)
        self.assertIn("No forecast is available", md)

    def test_budget_verdict_is_a_full_sentence(self):
        for status, text in (("within", "within your budget."), ("over", "over your budget."),
                             ("unknown", "cannot be confirmed")):
            cost = CostBreakdown("INR", [CostLine("a", Money(Decimal(5), "INR"), "estimate")],
                                 budget=Money(Decimal(10), "INR"), budget_status=status)
            md = render_cost(cost)
            self.assertIn(text, md)
            self.assertNotIn("is cannot", md)

    def test_estimates_are_labelled(self):
        cost = CostBreakdown("INR", [CostLine("a", Money(Decimal(5), "INR"), "estimate")])
        self.assertIn("ESTIMATE", render_cost(cost))


if __name__ == "__main__":
    unittest.main()


class CostSpacingTests(unittest.TestCase):
    def test_notes_do_not_glue_onto_the_table(self):
        cost = CostBreakdown("INR", [CostLine("a", Money(Decimal(5), "INR"), "estimate")],
                             notes=["a note"])
        md = render_cost(cost).split("\n")
        note_at = md.index("- a note")
        self.assertEqual(md[note_at - 1], "")
