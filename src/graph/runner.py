"""Entry point the API layer calls to run one travel planning request.

Supports both initial multi-agent travel plan generation and conversational
follow-up questions, day explanations, dining/activity advice, and refinements.
"""

import re
import uuid

from src.config.session import require
from src.graph.graph import get_travel_graph
from src.graph.state import initial_state
from src.version import BUILD

FOLLOW_UP_SYSTEM_PROMPT = """You are TravelBrain AI, an expert and attentive travel assistant.
The user has an active travel itinerary generated in this conversation and is now asking a follow-up question, seeking an explanation (e.g. "Explain day 4"), requesting dining/activity advice, asking for travel tips, or suggesting a modification.

Your instructions:
1. Answer the user's question directly, thoroughly, and helpfully using the context of their planned trip (destination, duration, travellers, hotels, daily schedule, transit).
2. If the user asks to explain a specific day (e.g. "Explain day 4" or "Day 2 details"), provide an engaging, structured breakdown for that day including:
   - Morning, Afternoon, and Evening schedule with realistic timings
   - Specific highlights and insider tips for the sights visited
   - Recommended authentic local restaurants/cafes for lunch and dinner
   - Transportation advice (metro lines, walking routes, or cab suggestions)
3. If the user is asking about packing, weather, transit, or logistics, give concrete advice grounded in the trip's destination and dates.
4. Maintain factual consistency: do not contradict the destination, hotel, or transit details already established in the plan.
5. Format your answer cleanly in GitHub-flavored Markdown with bold headings and bullet points.
"""


def is_new_trip_request(user_input: str, current_destinations: list[str]) -> bool:
    """Detect if the user is asking to plan a completely new destination from scratch."""
    text = user_input.strip().lower()

    # If it contains explicit routing between two cities: "from X to Y"
    if re.search(r"\bfrom\s+[a-z\s]+\s+to\s+[a-z\s]+", text):
        return True

    # If it explicitly says "plan a ... trip to <City>"
    m = re.search(r"\b(plan|book|create)\s+(a\s+)?(\d+\s*day\s+)?trip\s+to\s+([a-z\s]+)", text)
    if m:
        dest_mentioned = m.group(4).strip()
        current_lower = [d.lower() for d in current_destinations]
        # If destination mentioned is not the current destination, it's a new trip
        if not any(curr in dest_mentioned for curr in current_lower):
            return True

    return False


def answer_trip_question(user_question: str, trip_context: dict, llm_fn) -> str:
    """Answer conversational questions or explanations about an existing trip."""
    req = trip_context.get("request", {})
    origin = req.get("origin") or "Not specified"
    dests = ", ".join(req.get("destinations", [])) or "Destination"
    days = req.get("duration_days") or 5
    travellers = req.get("travellers") or 2
    itinerary_text = trip_context.get("itinerary") or trip_context.get("answer") or ""

    user_prompt = (
        f"TRIP CONTEXT:\n"
        f"- Origin: {origin}\n"
        f"- Destination: {dests}\n"
        f"- Duration: {days} days\n"
        f"- Travellers: {travellers} people\n\n"
        f"PLANNED ITINERARY & DETAILS:\n{itinerary_text[:3500]}\n\n"
        f"USER QUESTION: {user_question}"
    )

    return llm_fn(FOLLOW_UP_SYSTEM_PROMPT, user_prompt)


def run_travel_agent(user_input: str, thread_id: str | None = None) -> dict:
    # Check everything up front so the caller learns about every missing key
    # at once, rather than one per failed attempt.
    require("GROQ_API_KEY", "DATABASE_URL")

    if not thread_id:
        thread_id = f"user_{uuid.uuid4().hex}"

    config = {
        "configurable": {
            "thread_id": thread_id
        }
    }

    graph = get_travel_graph()
    snapshot = graph.get_state(config)
    prev_state = snapshot.values if snapshot else {}

    # Check if there is an active planned trip on this thread
    has_active_trip = bool(
        prev_state
        and prev_state.get("answer")
        and prev_state.get("request")
        and prev_state.get("plan_status") in ("complete", "partial")
    )

    if has_active_trip:
        current_destinations = prev_state.get("request", {}).get("destinations", [])
        if not is_new_trip_request(user_input, current_destinations):
            # Follow-up conversational question or explanation about the existing trip!
            from src.clients.llm import get_llm_fn

            llm = get_llm_fn()
            follow_up_answer = answer_trip_question(user_input, prev_state, llm)

            # Update the graph state so conversation history is preserved
            graph.update_state(config, {"user_query": user_input, "answer": follow_up_answer})

            return {
                "thread_id": thread_id,
                "answer": follow_up_answer,
                "flight_results": prev_state.get("flight_results", ""),
                "hotel_results": prev_state.get("hotel_results", ""),
                "weather_results": prev_state.get("weather_results", ""),
                "journey_results": prev_state.get("journey_results", ""),
                "itinerary": prev_state.get("itinerary", ""),
                "plan_status": "complete",
                "warnings": [],
                "llm_calls": 1,
                "build": BUILD,
                "request": prev_state.get("request"),
                "cost": prev_state.get("cost"),
                "destination": prev_state.get("destination") or (prev_state.get("request", {}).get("destinations", [None])[0] if prev_state.get("request") else None),
                "duration_days": prev_state.get("duration_days") or (prev_state.get("request", {}).get("duration_days") if prev_state.get("request") else None),
                "travellers": prev_state.get("travellers") or (prev_state.get("request", {}).get("travellers") if prev_state.get("request") else None),
            }

    # Brand new trip planning request
    result = graph.invoke(
        initial_state(user_input),
        config=config,
    )

    return {
        "thread_id": thread_id,
        "answer": result.get("answer", ""),
        "flight_results": result.get("flight_results", ""),
        "hotel_results": result.get("hotel_results", ""),
        "weather_results": result.get("weather_results", ""),
        "journey_results": result.get("journey_results", ""),
        "itinerary": result.get("itinerary", ""),
        "plan_status": result.get("plan_status", ""),
        "warnings": result.get("warnings", []),
        "llm_calls": result.get("llm_calls", 0),
        "build": BUILD,
        "request": result.get("request"),
        "cost": result.get("cost"),
        "destination": result.get("destination"),
        "duration_days": result.get("duration_days"),
        "travellers": result.get("travellers"),
    }


if __name__ == "__main__":
    user_query = (
        "Plan a 5 day trip to Paris from Nagpur in December for 2 people, "
        "mid-range budget."
    )

    output = run_travel_agent(user_query, thread_id="test_thread_001")
    print(output["answer"])
