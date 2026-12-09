"""Curated places: loading, name lookup and data-quality validation."""

from __future__ import annotations

import difflib
import json
from datetime import date
from pathlib import Path
from typing import Mapping, Optional

from src.domain.journey import Place
from src.domain.serde import from_dict
from src.providers.airports import AirportDirectory, canonical

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

MAX_AGE_DAYS = 400  # a place record older than this fails validation
INDIA_LAT = (6.0, 37.5)
INDIA_LON = (68.0, 98.0)
SPEED_KMH = (10.0, 90.0)  # sanity bounds for road distance vs time
KINDS = {"city", "hill_station", "heritage", "beach"}


class PlaceDirectory:
    def __init__(self, places: list[Place]):
        self._places: dict[str, Place] = {}
        self._index: dict[str, Place] = {}

        for place in places:
            self._places[place.id] = place

            for name in [place.name, *place.aliases]:
                self._index[canonical(name)] = place

    def __len__(self) -> int:
        return len(self._places)

    def all(self) -> list[Place]:
        return list(self._places.values())

    def resolve(self, name: Optional[str]) -> Optional[Place]:
        if not name or not name.strip():
            return None

        key = canonical(name)
        # 1. Exact or alias match
        if key in self._index:
            return self._index[key]

        # 2. Fuzzy match against all known names & aliases (handles typos like 'jaisalmar' -> 'jaisalmer')
        close = difflib.get_close_matches(key, list(self._index.keys()), n=1, cutoff=0.75)
        if close:
            return self._index[close[0]]

        return None


def load_places(path: Optional[Path] = None) -> PlaceDirectory:
    with open(path or DATA_DIR / "places.json", encoding="utf-8") as handle:
        data = json.load(handle)

    return PlaceDirectory([from_dict(Place, record) for record in data["places"]])


def load_stations(path: Optional[Path] = None) -> dict:
    with open(path or DATA_DIR / "stations.json", encoding="utf-8") as handle:
        data = json.load(handle)

    return {code: info for code, info in data.items() if not code.startswith("_")}


def validate_places(
    places: PlaceDirectory,
    airports: AirportDirectory,
    stations: Mapping[str, dict],
    today: date,
    max_age_days: int = MAX_AGE_DAYS,
) -> list[str]:
    """Return a list of problems. An empty list means the data is acceptable."""

    problems: list[str] = []
    seen_names: dict[str, str] = {}

    for place in places.all():
        tag = f"[{place.id}]"

        if place.kind not in KINDS:
            problems.append(f"{tag} unknown kind '{place.kind}'")

        if not (INDIA_LAT[0] <= place.lat <= INDIA_LAT[1] and INDIA_LON[0] <= place.lon <= INDIA_LON[1]):
            problems.append(f"{tag} coordinates are outside India")

        if place.kind == "hill_station" and not place.advisory:
            problems.append(f"{tag} a hill station needs an advisory note")

        for name in [place.name, *place.aliases]:
            key = canonical(name)

            if key in seen_names and seen_names[key] != place.id:
                problems.append(f"{tag} name '{name}' is also used by {seen_names[key]}")

            seen_names[key] = place.id

        if not place.gateways:
            problems.append(f"{tag} has no gateway")

        for gateway in place.gateways:
            problems += _check_gateway(tag, gateway, airports, stations, today, max_age_days)

        for note in place.seasonal_notes:
            problems += _check_seasonal(tag, note, today, max_age_days)

    return problems


def _check_seasonal(tag, note, today, max_age_days) -> list[str]:
    where = f"{tag} seasonal note"
    problems = []

    if not note.months or any(not 1 <= m <= 12 for m in note.months):
        problems.append(f"{where}: months must be a non-empty list of 1-12")

    if not note.text.strip():
        problems.append(f"{where}: missing text")

    if not note.source.strip():
        problems.append(f"{where}: missing source")

    if note.verified_on > today:
        problems.append(f"{where}: verified_on is in the future")
    elif (today - note.verified_on).days > max_age_days:
        problems.append(f"{where}: verified_on is older than {max_age_days} days")

    return problems


def _check_gateway(tag, gateway, airports, stations, today, max_age_days) -> list[str]:
    where = f"{tag} {gateway.kind} {gateway.code}"
    problems = []

    if gateway.kind == "airport":
        if airports.get(gateway.code) is None:
            problems.append(f"{where}: airport code not found in the airport directory")
    elif gateway.kind == "railhead":
        if gateway.code not in stations:
            problems.append(f"{where}: station code not found in stations.json")
    else:
        problems.append(f"{where}: kind must be 'airport' or 'railhead'")

    if not gateway.source.strip():
        problems.append(f"{where}: missing source")

    if gateway.verified_on > today:
        problems.append(f"{where}: verified_on is in the future")
    elif (today - gateway.verified_on).days > max_age_days:
        problems.append(f"{where}: verified_on is older than {max_age_days} days")

    road = [gateway.road_km_low, gateway.road_km_high, gateway.road_minutes_low, gateway.road_minutes_high]

    if gateway.in_place:
        if any(value is not None for value in road):
            problems.append(f"{where}: an in-place gateway must not have road values")

        return problems

    if gateway.road_km_low is None or gateway.road_km_high is None:
        problems.append(f"{where}: needs road_km_low and road_km_high")
        return problems

    if not 0 < gateway.road_km_low <= gateway.road_km_high:
        problems.append(f"{where}: road km range is invalid")

    minutes = (gateway.road_minutes_low, gateway.road_minutes_high)

    if (minutes[0] is None) != (minutes[1] is None):
        problems.append(f"{where}: give both road minutes values or neither")
    elif minutes[0] is not None:
        if not 0 < minutes[0] <= minutes[1]:
            problems.append(f"{where}: road minutes range is invalid")
        else:
            km = (gateway.road_km_low + gateway.road_km_high) / 2
            hours = ((minutes[0] + minutes[1]) / 2) / 60
            speed = km / hours

            if not SPEED_KMH[0] <= speed <= SPEED_KMH[1]:
                problems.append(f"{where}: implied speed {speed:.0f} km/h is implausible")

    return problems
