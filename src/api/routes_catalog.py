"""
Catalog & Grounded Travel Data Endpoints.
Exposes places, verified hotels, Indian Railways timetable, and budget benchmarks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/api/catalog", tags=["catalog"])

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_PLACES_CACHE: dict[str, Any] | None = None
_HOTELS_CACHE: dict[str, Any] | None = None
_TRAINS_CACHE: dict[str, Any] | None = None
_RATES_CACHE: dict[str, Any] | None = None


def _load_json(filename: str) -> dict[str, Any]:
    file_path = DATA_DIR / filename
    if not file_path.exists():
        return {}
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


@router.get("/places")
async def get_places():
    """Returns the list of 30 curated Indian destinations."""
    global _PLACES_CACHE
    if _PLACES_CACHE is None:
        data = _load_json("places.json")
        _PLACES_CACHE = data.get("places", [])
    return {"success": True, "count": len(_PLACES_CACHE), "places": _PLACES_CACHE}


@router.get("/hotels")
async def get_hotels():
    """Returns curated hotel properties categorized by destination and tier."""
    global _HOTELS_CACHE
    if _HOTELS_CACHE is None:
        data = _load_json("hotels.json")
        _HOTELS_CACHE = data.get("places", {})
    return {"success": True, "count": len(_HOTELS_CACHE), "hotels": _HOTELS_CACHE}


@router.get("/trains")
async def get_trains():
    """Returns Indian Railways timetable and Vande Bharat corridors."""
    global _TRAINS_CACHE
    if _TRAINS_CACHE is None:
        data = _load_json("trains.json")
        _TRAINS_CACHE = data.get("services", [])
    return {"success": True, "count": len(_TRAINS_CACHE), "services": _TRAINS_CACHE}


@router.get("/rates")
async def get_rates():
    """Returns multi-currency daily spending benchmarks and lodging rates."""
    global _RATES_CACHE
    if _RATES_CACHE is None:
        _RATES_CACHE = _load_json("daily_spend.json")
    return {"success": True, "rates": _RATES_CACHE}


@router.get("/overview")
async def get_overview():
    """Returns statistical overview of grounded travel intelligence."""
    places_data = _load_json("places.json")
    hotels_data = _load_json("hotels.json")
    trains_data = _load_json("trains.json")

    places = places_data.get("places", [])
    hotels = hotels_data.get("places", {})
    trains = trains_data.get("services", [])

    total_properties = sum(
        len(tier_list)
        for dest in hotels.values()
        for tier_list in dest.values()
        if isinstance(tier_list, list)
    )

    return {
        "success": True,
        "total_destinations": len(places),
        "hotel_destinations": len(hotels),
        "total_verified_hotels": total_properties,
        "rail_corridors": len(trains),
        "coverage": "Deterministic Indian Travel Domain"
    }
