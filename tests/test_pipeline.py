"""
End-to-end behaviour of the graph nodes, without LangGraph.

``run_like_graph`` reproduces the graph's order: parse, then the three data
agents concurrently in threads (as LangGraph does for parallel branches),
then budget, itinerary and final.
"""

import asyncio
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from src.agents.nodes import Deps, make_nodes
from src.domain.errors import ProviderError
from src.graph.state import initial_state
from src.providers.mock import MockFlightProvider, MockHotelProvider, MockWeatherProvider
from tests.helpers import FakeLLM, TODAY, parse_reply, providers


def run_like_graph(deps, query="Plan 5 days in Paris from Nagpur"):
    nodes = make_nodes(deps)
    state = initial_state(query)
    state.update(nodes["parse_request"](state))

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(nodes[n], dict(state)) for n in ("flight_agent", "hotel_agent", "weather_agent", "journey_agent")]
        for future in futures:
            state.update(future.result())

    for step in ("budget", "itinerary", "final"):
        state.update(nodes[step](state))

    return state


def demo_providers(**overrides):
    base = dict(flights=MockFlightProvider(), hotels=MockHotelProvider(), weather=MockWeatherProvider())
    base.update(overrides)
    return providers(**base)


class PipelineTests(unittest.TestCase):
    def test_full_run_with_sample_data(self):
        state = run_like_graph(Deps(demo_providers(), FakeLLM()))

        self.assertEqual(state["plan_status"], "partial")  # weather: trip dates are beyond the forecast
        self.assertEqual(state["llm_calls"], 2)  # parse + itinerary, nothing else
        answer = state["answer"]
        for heading in ("Trip Summary", "Flights", "Hotels", "Weather", "Estimated Budget", "Data confidence"):
            self.assertIn(heading, answer)
        self.assertIn("SAMPLE DATA", answer)
        self.assertIn("NAG", state["flight_results"])
        self.assertIn("CDG", state["flight_results"])

    def test_state_is_json_serialisable_for_the_checkpointer(self):
        import json
        json.dumps(run_like_graph(Deps(demo_providers(), FakeLLM())))

    def test_missing_detail_asks_and_makes_no_data_calls(self):
        class Boom:
            name = "boom"
            async def search_offers(self, *a): raise AssertionError("must not be called")
            async def search(self, *a): raise AssertionError("must not be called")
            async def get_weather(self, *a): raise AssertionError("must not be called")

        llm = FakeLLM(parse=parse_reply(destinations=["Europe"]))
        state = run_like_graph(Deps(providers(flights=Boom(), hotels=Boom(), weather=Boom()), llm))

        self.assertEqual(state["plan_status"], "needs_input")
        self.assertIn("Europe", state["answer"])
        self.assertEqual(state["llm_calls"], 1)  # no itinerary was written
        self.assertEqual(state["flights"]["status"], "skipped")

    def test_live_mode_without_flight_provider_never_invents_a_fare(self):
        state = run_like_graph(Deps(demo_providers(flights=None), FakeLLM()))
        self.assertIn("No live fares are available", state["flight_results"])
        self.assertIn("unavailable", state["answer"])
        self.assertEqual(state["cost"]["lines"][0]["basis"], "unavailable")

    def test_one_provider_failing_still_produces_a_plan(self):
        class DownHotels:
            name = "down"
            async def search(self, *a): raise ProviderError("HTTP 503", transient=False)

        state = run_like_graph(Deps(demo_providers(hotels=DownHotels()), FakeLLM()))
        self.assertEqual(state["plan_status"], "partial")
        self.assertIn("HTTP 503", state["hotel_results"])
        self.assertIn("Flights", state["answer"])
        self.assertIn("Day-by-Day Itinerary", state["answer"])

    def test_itinerary_writer_failure_does_not_crash(self):
        class BrokenWriter(FakeLLM):
            def __call__(self, system, user):
                if "Extract these keys" in user:
                    return self.parse
                raise RuntimeError("model overloaded")

        state = run_like_graph(Deps(demo_providers(), BrokenWriter()))
        self.assertIn("could not be generated", state["answer"])
        self.assertTrue(any("model overloaded" in w for w in state["warnings"]))
        self.assertIn("Flights", state["answer"])

    def test_invented_prices_in_the_itinerary_are_stripped(self):
        writer = "## Trip Summary\nDinner is about $45.\n## Day-by-Day Itinerary\nDay 1: 31°C and sunny."
        state = run_like_graph(Deps(demo_providers(), FakeLLM(itinerary=writer)))
        self.assertNotIn("$45", state["itinerary"])
        self.assertNotIn("31°C", state["itinerary"])
        self.assertEqual(state["itinerary_removed"], 2)
        self.assertIn("2 price, temperature or distance figure(s)", state["answer"])

    def test_data_agents_really_run_in_parallel(self):
        class SlowFlights(MockFlightProvider):
            async def search_offers(self, *a):
                await asyncio.sleep(0.4)
                return await super().search_offers(*a)

        class SlowHotels(MockHotelProvider):
            async def search(self, *a):
                await asyncio.sleep(0.4)
                return await super().search(*a)

        class SlowWeather(MockWeatherProvider):
            async def get_weather(self, *a):
                await asyncio.sleep(0.4)
                return await super().get_weather(*a)

        deps = Deps(demo_providers(flights=SlowFlights(), hotels=SlowHotels(), weather=SlowWeather()), FakeLLM())
        started = time.monotonic()
        run_like_graph(deps)
        elapsed = time.monotonic() - started

        self.assertLess(elapsed, 0.9, f"took {elapsed:.2f}s; sequential would be ~1.2s")

    def test_each_run_starts_clean(self):
        nodes = make_nodes(Deps(demo_providers(), FakeLLM()))
        state = initial_state("x")
        self.assertIsNone(state["request"])
        self.assertEqual((state["llm_calls"], state["answer"]), (0, ""))



class OutputHygieneTests(unittest.TestCase):
    def test_html_line_breaks_in_the_writers_table_are_removed(self):
        from src.agents.itinerary_agent import strip_html
        raw = "| Day | Activity |\n|---|---|\n| Day 2 | Explore<br>\u2022 Mall Road<br/>\u2022 Old Manali |\nText<br>more <b>bold</b>"
        out = strip_html(raw)
        self.assertNotIn("<", out)
        self.assertIn("Explore; \u2022 Mall Road; \u2022 Old Manali", out)
        self.assertIn("Text\nmore bold", out)

    def test_the_answer_never_contains_raw_html_even_if_the_model_sends_it(self):
        writer = "## Trip Summary\nx\n## Day-by-Day Itinerary\n| Day | Activity |\n|---|---|\n| 1 | Arrive<br>Rest |\n## Final Recommendations\ny"
        state = run_like_graph(Deps(demo_providers(), FakeLLM(itinerary=writer)))
        self.assertNotIn("<br", state["answer"])

    def test_every_answer_states_which_build_produced_it(self):
        from src.version import BUILD
        state = run_like_graph(Deps(demo_providers(), FakeLLM()))
        self.assertIn(f"Build: {BUILD}", state["answer"])

    def test_the_writer_prompt_forbids_tables_html_and_treating_today_as_a_forecast(self):
        from src.agents.prompts import ITINERARY_PROMPT
        self.assertIn("No tables and no HTML", ITINERARY_PROMPT)
        self.assertIn("Current conditions are not a forecast", ITINERARY_PROMPT)


if __name__ == "__main__":
    unittest.main()


class NoBudgetPipelineTests(unittest.TestCase):
    def test_budget_table_has_estimates_even_without_a_stated_budget(self):
        llm = FakeLLM(parse=parse_reply(budget_amount=None, budget_currency=None, budget_tier=None))
        state = run_like_graph(Deps(demo_providers(flights=None, hotels=None), llm))
        cost = state["cost"]
        self.assertEqual(cost["currency"], "INR")  # Nagpur is in India
        self.assertEqual([l["basis"] for l in cost["lines"]], ["unavailable", "estimate", "estimate"])
        self.assertIn("INR is assumed", state["answer"])

    def test_misspelled_origin_stops_and_asks_instead_of_planning(self):
        llm = FakeLLM(parse=parse_reply(origin="Nagpurr"))
        state = run_like_graph(Deps(demo_providers(), llm))
        self.assertEqual(state["plan_status"], "needs_input")
        self.assertIn("Did you mean Nagpur", state["answer"])
