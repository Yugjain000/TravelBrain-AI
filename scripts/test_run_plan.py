import json
from datetime import date
from src.agents.nodes import Deps, make_nodes
from src.graph.state import initial_state
from src.providers.registry import build_providers

# 1. Build real providers (loaded with 30 places, 37 train corridors, structured hotels, climate)
providers = build_providers()

# 2. Simulated deterministic LLM reply for parse & itinerary
def fake_llm(system, user):
    if "Extract these keys" in user:
        return json.dumps({
            "origin": "Delhi",
            "destinations": ["Manali"],
            "start_date": "2026-12-01",
            "end_date": "2026-12-05",
            "duration_days": 5,
            "travellers": 2,
            "budget_tier": "mid"
        })
    return (
        "## Trip Summary\nA 5-day winter getaway from Delhi to Manali.\n\n"
        "## Day-by-Day Itinerary\n"
        "Day 1: Arrive in Manali via train & road transfer. Check in.\n"
        "Day 2: Explore Mall Road, Old Manali, and Hadimba Temple.\n"
        "Day 3: Solang Valley snow activities and winter viewpoints.\n"
        "Day 4: Vashisht hot springs, cafe hopping in Old Manali.\n"
        "Day 5: Souvenir shopping and departure transfer.\n\n"
        "## Final Recommendations\nPack heavy winter thermals and snow boots."
    )

deps = Deps(providers, fake_llm)
nodes = make_nodes(deps)

# 3. Execute the pipeline nodes
state = initial_state("Plan a 5 day trip from Delhi to Manali for 2 people in December")
state.update(nodes["parse_request"](state))
print("=== 1. PARSED REQUEST ===")
req = state["request"]
print(f"Origin: {req.get('origin')}, Destination: {req.get('destinations')}, Dates: {req.get('start_date')} to {req.get('end_date')}, Travellers: {req.get('travellers')}")
print()

# Run data agents
for agent in ("flight_agent", "hotel_agent", "weather_agent", "journey_agent"):
    state.update(nodes[agent](dict(state)))

# Run budget, itinerary, and final assembly
state.update(nodes["budget"](state))
state.update(nodes["itinerary"](state))
state.update(nodes["final"](state))

print("=== 2. JOURNEY RESULTS (TRAINS & ROUTES) ===")
print(state["journey_results"])
print()

print("=== 3. HOTEL RESULTS (STRUCTURED PROPERTIES & PRICES) ===")
print(state["hotel_results"])
print()

print("=== 4. WEATHER RESULTS (DECEMBER CLIMATE AVERAGES) ===")
print(state["weather_results"])
print()

print("=== 5. COST BREAKDOWN & BUDGET ===")
from src.agents.render import render_cost
from src.domain.models import CostBreakdown
from src.domain.serde import from_dict
cost = from_dict(CostBreakdown, state.get("cost"))
print(render_cost(cost))
print()

print("=== 6. FINAL PLAN STATUS ===")
print("Plan Status:", state["plan_status"])
print("LLM Calls:", state["llm_calls"])
