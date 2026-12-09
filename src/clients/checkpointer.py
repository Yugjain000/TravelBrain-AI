"""Checkpointer used by LangGraph to persist conversation threads.

Supports PostgreSQL when available, and automatically falls back to
an in-memory checkpointer (MemorySaver) if PostgreSQL is unreachable or offline.
"""

from functools import lru_cache
import logging
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from src.config.session import resolve_database_url

logger = logging.getLogger(__name__)

_memory_saver = MemorySaver()


def get_connection(database_url: str):
    import psycopg
    from psycopg.rows import dict_row

    return psycopg.connect(
        database_url,
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=3,
    )


@lru_cache(maxsize=4)
def get_checkpointer(database_url: str) -> Any:
    if not database_url or database_url.strip().lower() in ("", "memory", "none"):
        return _memory_saver

    try:
        from langgraph.checkpoint.postgres import PostgresSaver

        conn = get_connection(database_url)
        checkpointer = PostgresSaver(conn)
        checkpointer.setup()
        return checkpointer
    except Exception as exc:
        logger.warning(
            "Could not connect to PostgreSQL at %s (%s). Falling back to MemorySaver checkpointer.",
            database_url,
            exc,
        )
        return _memory_saver


def get_session_checkpointer() -> Any:
    """Checkpointer for whichever database URL the current session resolves to."""
    url = resolve_database_url()
    return get_checkpointer(url or "")
