"""
Helpers for calling async providers from the synchronous graph nodes.

LangGraph runs parallel nodes in worker threads. ``asyncio.run`` is patched
by ``nest_asyncio`` in app.py and misbehaves in a thread that has no event
loop, so each call gets its own explicit loop instead.
"""

import asyncio
from typing import Any, Awaitable, TypeVar

T = TypeVar("T")


def run_async(coroutine: Awaitable[T]) -> T:
    """Run a coroutine to completion from synchronous code, on its own loop."""

    loop = asyncio.new_event_loop()

    try:
        return loop.run_until_complete(coroutine)
    finally:
        loop.close()


def bump_llm_calls(state: dict, count: int = 1) -> int:
    """Return the incremented LLM call counter for a node's state update."""

    return state.get("llm_calls", 0) + count


def truncate(value: Any, limit: int) -> str:
    """Stringify a tool payload and clip it so prompts stay within budget."""

    return str(value)[:limit]
