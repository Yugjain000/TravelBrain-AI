"""
LangGraph workflow.

    START -> parse_request -> flight_agent  --+
                           -> hotel_agent   --+
                           -> weather_agent --+-> budget -> itinerary -> final -> END
                           -> journey_agent --+

The four data agents run in parallel (one LangGraph superstep) and the
``budget`` node waits for all of them. When the request needs more detail,
the data agents return "skipped" immediately and ``final`` asks the user.

All logic lives in ``src/agents`` and is unit-tested without LangGraph; this
file only wires the nodes together.
"""

from functools import lru_cache
from typing import Optional

from langgraph.graph import END, START, StateGraph

from src.agents.nodes import Deps, make_nodes
from src.clients.checkpointer import get_checkpointer
from src.config.session import require, resolve_database_url
from src.graph.state import TravelState


def build_graph(deps: Optional[Deps] = None) -> StateGraph:
    """Build the uncompiled graph. Pass ``deps`` in tests to use fakes."""

    if deps is None:
        deps = default_deps()

    nodes = make_nodes(deps)

    graph = StateGraph(TravelState)

    for name, function in nodes.items():
        graph.add_node(name, function)

    graph.add_edge(START, "parse_request")

    # Fan out: the four data agents run concurrently.
    for agent in ("flight_agent", "hotel_agent", "weather_agent", "journey_agent"):
        graph.add_edge("parse_request", agent)

    # Fan in: budget starts only after all three have finished.
    graph.add_edge(["flight_agent", "hotel_agent", "weather_agent", "journey_agent"], "budget")

    graph.add_edge("budget", "itinerary")
    graph.add_edge("itinerary", "final")
    graph.add_edge("final", END)

    return graph


def default_deps() -> Deps:
    # Imported here so unit tests never need the Groq client or settings.
    from src.clients.llm import get_llm_fn
    from src.providers.registry import build_providers

    return Deps(providers=build_providers(), llm=get_llm_fn())


@lru_cache(maxsize=4)
def _compiled_graph(database_url: str):
    return build_graph().compile(checkpointer=get_checkpointer(database_url))


def get_travel_graph():
    """
    Compile the graph against whichever database the current session
    resolves to. One compiled graph is cached per distinct URL.
    """

    require("DATABASE_URL")

    return _compiled_graph(resolve_database_url())
