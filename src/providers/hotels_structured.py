"""
Structured hotel provider.

Returns verified property listings with nightly rates, ratings, and booking URLs.
When a destination is not covered in the curated database, delegates to the
fallback web search provider (e.g. Tavily).
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.domain.models import HotelOption, Money, SourceInfo
from src.providers.base import HotelProvider

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_hotels(path: Optional[Path] = None) -> dict:
    """Load curated verified hotel properties by destination and tier."""
    file_path = path or (DATA_DIR / "hotels.json")
    if not file_path.exists():
        return {}

    with open(file_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    return data.get("places", {})


class StructuredHotelProvider:
    name = "structured_hotels"

    def __init__(
        self,
        fallback_provider: Optional[HotelProvider] = None,
        hotels_table: Optional[dict] = None,
    ):
        self._fallback = fallback_provider
        self._hotels = hotels_table if hotels_table is not None else load_hotels()

    async def search(
        self,
        destination: str,
        check_in: Optional[date],
        check_out: Optional[date],
        travellers: int,
        tier: Optional[str],
    ) -> list[HotelOption]:
        key = destination.lower().strip()
        matched_dest = None

        if key in self._hotels:
            matched_dest = self._hotels[key]
        else:
            for k, v in self._hotels.items():
                if k in key or key in k:
                    matched_dest = v
                    break

        if matched_dest:
            chosen_tier = (tier or "mid").lower()
            tier_items = matched_dest.get(chosen_tier) or matched_dest.get("mid") or []

            now = datetime.now(timezone.utc)
            source = SourceInfo(provider=self.name, fetched_at=now)
            options: list[HotelOption] = []

            for item in tier_items:
                price = Money(Decimal(str(item["price"])), item["currency"])
                options.append(
                    HotelOption(
                        name=item["name"],
                        url=item.get("url"),
                        snippet=f"Verified {chosen_tier}-tier property in {item['area']}. Guest rating: {item['rating']}/5.",
                        nightly_price=price,
                        rating=float(item["rating"]) if item.get("rating") else None,
                        area=item.get("area"),
                        kind="listing",
                        source=source,
                    )
                )

            if options:
                return options

        # Destination not found in curated listings: delegate to fallback if available
        if self._fallback:
            return await self._fallback.search(
                destination, check_in, check_out, travellers, tier
            )

        return []
