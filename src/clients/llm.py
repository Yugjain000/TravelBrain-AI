"""Groq chat model, resolved per session and cached per distinct key."""

from functools import lru_cache

from langchain_groq import ChatGroq

from src.config.session import require, resolve_groq_api_key
from src.config.settings import GROQ_MODEL


@lru_cache(maxsize=8)
def _build_llm(model: str, api_key: str) -> ChatGroq:
    return ChatGroq(model=model, api_key=api_key)


def get_llm() -> ChatGroq:
    """
    The key comes from the current session if one supplied it, otherwise
    from the server's .env. One client is reused per distinct key.
    """

    require("GROQ_API_KEY")

    return _build_llm(GROQ_MODEL, resolve_groq_api_key())


def get_llm_fn():
    """
    Adapter to the plain ``(system, user) -> text`` callable the agents use,
    so agent code never imports LangChain.

    The model is looked up per call, not once, because the API key can
    differ between sessions.
    """

    from langchain_core.messages import HumanMessage, SystemMessage

    def call(system: str, user: str) -> str:
        response = get_llm().invoke([SystemMessage(content=system), HumanMessage(content=user)])

        return response.content if isinstance(response.content, str) else str(response.content)

    return call
