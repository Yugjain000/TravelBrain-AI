"""
Hotel research through Tavily web search.

Honest about what this is: Tavily returns *web pages* about hotels (guides,
booking-site search pages), not property listings with live prices. Every
result is therefore labelled ``kind="web_result"`` with no price. A real hotel
API replaces this later without touching the agents.

NOTE: the response parser is deliberately tolerant because Tavily's MCP
output has not been verified against the live service from this build
environment. It accepts a JSON object with a "results" list, a bare list,
or a list of MCP text blocks holding that JSON.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from typing import Any, Awaitable, Callable, Optional

from src.domain.errors import NotConfigured, ProviderError
from src.domain.models import HotelOption, SourceInfo

SearchFn = Callable[[str], Awaitable[Any]]

MAX_RESULTS = 6
SNIPPET_CHARS = 280


# ---- cleaning ----
# Search results quote prices from many sites, dates and currencies. Showing
# them next to "prices are not included" would contradict that line and could
# mislead, so price fragments are removed from titles and snippets.
_PRICE = (
    r"(?:Rp\.?|IDR|US\$|\$|\u20b9|\u20ac|\u00a3|USD|INR|EUR|GBP|Rs\.?)\s?\d[\d,]*(?:\.\d+)?"
    r"(?:\s?[kK]\b)?\+?(?:\s?/\s?(?:night|nt))?"
)
_PREFIX = r"(?:\b(?:from|starting at|starts at|starts\s*@|starts)\s*)?"
_PRICE_PHRASE = re.compile(
    rf"(?:\(\s*)?{_PREFIX}{_PRICE}(?:\s*\))?",
    re.IGNORECASE,
)
_AFTER_CODE = re.compile(r"\d[\d,]*(?:\.\d+)?\s?(?:USD|INR|EUR|GBP|IDR)\b", re.IGNORECASE)
_STARTS_AT_DOTS = re.compile(r"\bstarts?\s*@\s*(?:Rs\.?|\u20b9|\$)?\s*(?:\.{2,}|\u2026)", re.IGNORECASE)
_PERCENT_OFF = re.compile(r"(?:up to\s+)?\d+\s?%\s*off,?", re.IGNORECASE)
_UI_TEXT = re.compile(r"\b(?:Check availability|Read more|See all|View deal)\b\.?", re.IGNORECASE)
_MARKDOWN = re.compile(r"[#*|_`>]+")


def strip_prices(text: str) -> str:
    text = _STARTS_AT_DOTS.sub(" ", text)
    text = _PERCENT_OFF.sub(" ", text)
    text = _PRICE_PHRASE.sub(" ", text)
    text = _AFTER_CODE.sub(" ", text)

    return text


def clean_text(text: str, limit: Optional[int] = None) -> str:
    """One tidy line: no prices, no markdown, no button text, no stray punctuation."""

    text = strip_prices(text)
    text = _UI_TEXT.sub(" ", text)
    text = _MARKDOWN.sub(" ", text)
    text = re.sub(r"\(\s*\)", " ", text)  # parentheses left empty by the removals
    text = re.sub(r"\s+", " ", text).strip(" -:,;.@")

    if limit and len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:- ")
        text = cut + "\u2026"

    return text


def looks_like_prose(text: str) -> bool:
    """
    True for running text, False for page chrome ("Filter by: Price per night
    Other filters ..."). Prose has a run of at least five lower-case words.
    """

    run = longest = 0

    for token in re.findall(r"[A-Za-z']+", text):
        run = run + 1 if token[0].islower() else 0
        longest = max(longest, run)

    return longest >= 5


def build_query(
    destination: str,
    check_in: Optional[date],
    check_out: Optional[date],
    travellers: int,
    tier: Optional[str],
) -> str:
    parts = [f"hotels in {destination}"]

    if tier:
        parts.append({"budget": "budget", "mid": "mid-range", "luxury": "luxury"}.get(tier, tier))

    if check_in:
        parts.append(check_in.strftime("%B %Y"))

    if travellers > 1:
        parts.append(f"for {travellers} guests")

    return " ".join(parts)


def _as_text(raw: Any) -> str:
    if isinstance(raw, str):
        return raw

    if isinstance(raw, (list, tuple)):
        pieces = []

        for block in raw:
            if isinstance(block, dict) and "text" in block:
                pieces.append(str(block["text"]))
            elif isinstance(block, str):
                pieces.append(block)

        if pieces:
            return "\n".join(pieces)

    return json.dumps(raw, default=str)


def extract_results(raw: Any) -> list[dict]:
    """Pull the list of {title, url, content} dicts out of whatever came back."""

    if isinstance(raw, dict):
        data = raw
    else:
        text = _as_text(raw)

        try:
            data = json.loads(text)
        except ValueError:
            return []

    if isinstance(data, dict):
        data = data.get("results", [])

    if not isinstance(data, list):
        return []

    return [item for item in data if isinstance(item, dict)]


class TavilyHotelProvider:
    name = "tavily"

    def __init__(self, search: Optional[SearchFn], api_key: Optional[str]):
        self._search = search
        self._api_key = api_key

    async def search(
        self,
        destination: str,
        check_in: Optional[date],
        check_out: Optional[date],
        travellers: int,
        tier: Optional[str],
    ) -> list[HotelOption]:
        if not self._api_key or self._search is None:
            raise NotConfigured("TAVILY_API_KEY is not set.")

        raw = await self._search(build_query(destination, check_in, check_out, travellers, tier))
        results = extract_results(raw)

        if not results:
            raise ProviderError("Tavily returned no readable results.", transient=False)

        source = SourceInfo(provider=self.name, fetched_at=datetime.now(timezone.utc))
        options = []

        for item in results[:MAX_RESULTS]:
            title = clean_text(str(item.get("title") or ""))

            if not title:
                continue

            content = clean_text(str(item.get("content") or ""), SNIPPET_CHARS)

            if not looks_like_prose(content):
                content = ""  # a booking page's menus and filters are not a description

            options.append(
                HotelOption(
                    name=title,
                    url=item.get("url") or None,
                    snippet=content[:SNIPPET_CHARS] or None,
                    nightly_price=None,
                    rating=None,
                    area=None,
                    kind="web_result",
                    source=source,
                )
            )

        return options
