"""
Shared state for the travel graph.

Values are plain JSON-friendly types (dicts, strings, ints). The typed
dataclasses live in ``src/domain`` and are converted with ``serde`` at the
edges of each node, which keeps the Postgres checkpointer simple.
"""

from typing import Optional, TypedDict


class TravelState(TypedDict):
    user_query: str
    request: Optional[dict]
    clarification: Optional[str]
    warnings: list
    flights: Optional[dict]
    hotels: Optional[dict]
    weather: Optional[dict]
    journey: Optional[dict]
    cost: Optional[dict]
    itinerary: str
    itinerary_removed: int
    answer: str
    flight_results: str
    hotel_results: str
    weather_results: str
    journey_results: str
    plan_status: str
    llm_calls: int
    destination: Optional[str]
    duration_days: Optional[int]
    travellers: Optional[int]


def initial_state(user_query: str) -> TravelState:
    """Every key is reset, so a reused thread never leaks the previous run."""

    return {
        "user_query": user_query,
        "request": None,
        "clarification": None,
        "warnings": [],
        "flights": None,
        "hotels": None,
        "weather": None,
        "journey": None,
        "cost": None,
        "itinerary": "",
        "itinerary_removed": 0,
        "answer": "",
        "flight_results": "",
        "hotel_results": "",
        "weather_results": "",
        "journey_results": "",
        "plan_status": "",
        "llm_calls": 0,
        "destination": None,
        "duration_days": None,
        "travellers": None,
    }
