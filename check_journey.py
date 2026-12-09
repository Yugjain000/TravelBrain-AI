"""
Runs the real LangGraph graph with fake data, for Delhi -> Manali.
No API keys, no database, no network needed.

    uv run python check_journey.py
"""

import json
from datetime import date, timedelta

from src.agents.nodes import Deps
from src.graph.graph import build_graph
from src.graph.state import initial_state
from src.providers.airports import load_directory
from src.providers.base import Providers
from src.providers.mock import MockFlightProvider, MockHotelProvider, MockWeatherProvider
from src.providers.places import load_places

start = (date.today() + timedelta(days=30)).isoformat()


def fake_llm(system, user):
    if "Extract these keys" in user:
        return json.dumps({
            "origin": "Delhi", "destinations": ["Manali"], "start_date": start,
            "duration_days": 5, "travellers": 2, "budget_tier": "mid",
        })
    return "## Trip Summary\nTest.\n## Day-by-Day Itinerary\nDay 1: x\n## Final Recommendations\nok"


providers = Providers(
    directory=load_directory(),
    places=load_places(),
    flights=MockFlightProvider(),
    hotels=MockHotelProvider(),
    weather=MockWeatherProvider(),
)

graph = build_graph(Deps(providers, fake_llm)).compile()
result = graph.invoke(initial_state("test"))

print("STATUS:", result["plan_status"])
print("LLM CALLS:", result["llm_calls"])
print()
print(result["journey_results"])
