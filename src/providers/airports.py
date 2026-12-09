"""
Deterministic airport lookup. No language model involved.

Replaces v1's approach of pasting a truncated airport list into a prompt.
Resolution is exact, explainable and testable:

* a 3-letter IATA code resolves to itself
* a city name resolves to its primary airport (small curated table), or to
  its only airport
* a city with several airports and no curated primary is reported as
  *ambiguous* with the options, so the caller can ask the user instead of
  silently picking one
* anything else is *not found* (countries and regions land here)
"""

from __future__ import annotations

import difflib
import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

from src.domain.models import Airport

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Old or alternative spellings, mapped to one canonical form.
ALIASES = {
    "bombay": "mumbai",
    "calcutta": "kolkata",
    "madras": "chennai",
    "bangalore": "bengaluru",
    "new delhi": "delhi",
    "nyc": "new york",
    "new york city": "new york",
    "la": "los angeles",
    "peking": "beijing",
    "saigon": "ho chi minh city",
    "kochi": "cochin",
    "cochin": "cochin",
    # common misspellings
    "banglore": "bengaluru",
    "bengalore": "bengaluru",
    "bangaluru": "bengaluru",
    "bengaluru": "bengaluru",
    "jaisalmar": "jaisalmer",
    "jaipure": "jaipur",
    "udaipure": "udaipur",
    "udaipoor": "udaipur",
    "manaly": "manali",
    "delhy": "delhi",
    "kashmir": "srinagar",
    "kullu": "manali",
    "ooti": "ooty",
    "ootacamund": "ooty",
    "varansi": "varanasi",
    "banaras": "varanasi",
    "benares": "varanasi",
    "kashi": "varanasi",
    "rishkesh": "rishikesh",
    "munar": "munnar",
    "shilong": "shillong",
}


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))

    return " ".join(text.casefold().replace("-", " ").split())


def canonical(text: str) -> str:
    key = _normalise(text)

    return ALIASES.get(key, key)


@dataclass
class Resolution:
    """status: "exact" | "ambiguous" | "not_found"."""

    status: str
    query: str
    airport: Optional[Airport] = None
    alternates: list[Airport] = field(default_factory=list)
    note: Optional[str] = None
    suggestion: Optional[str] = None  # closest known city, for "did you mean"


class AirportDirectory:
    def __init__(
        self,
        records: Mapping[str, Mapping],
        primary_by_city: Optional[Mapping[str, str]] = None,
        secondary_by_city: Optional[Mapping[str, list]] = None,
    ):
        self._primary = {
            canonical(city): code.upper()
            for city, code in (primary_by_city or {}).items()
        }

        # Only these airports are offered as "other airports" for a city that has
        # a curated main airport. The raw dataset also holds tiny airfields.
        self._secondary = {
            canonical(city): {str(c).upper() for c in codes}
            for city, codes in (secondary_by_city or {}).items()
        }

        # The curated city name wins over the dataset's spelling. This is
        # deliberate: the public dataset contains typos (Nagpur is "Naqpur"),
        # and the user should see, and be able to type, the correct name.
        display = {code: city.title() for city, code in self._primary.items()}

        self._airports: dict[str, Airport] = {}
        raw_cities: dict[str, str] = {}

        for iata, record in records.items():
            code = str(iata).strip().upper()

            if len(code) != 3 or not code.isalpha():
                continue

            try:
                raw_city = str(record.get("city", ""))

                self._airports[code] = Airport(
                    iata=code,
                    name=str(record.get("name", "")),
                    city=display.get(code, raw_city),
                    country=str(record.get("country", "")),
                    lat=float(record["lat"]),
                    lon=float(record["lon"]),
                )
                raw_cities[code] = raw_city
            except (KeyError, TypeError, ValueError):
                continue  # skip malformed records rather than fail to start

        self._by_city: dict[str, list[Airport]] = {}

        for code, airport in self._airports.items():
            keys = {canonical(airport.city), canonical(raw_cities[code])}

            for key in keys:
                if key:
                    self._by_city.setdefault(key, []).append(airport)

        for airports in self._by_city.values():
            airports.sort(key=lambda a: a.iata)

    def __len__(self) -> int:
        return len(self._airports)

    def get(self, iata: str) -> Optional[Airport]:
        return self._airports.get(iata.strip().upper())

    def resolve(self, place: str) -> Resolution:
        query = place.strip()

        if not query:
            return Resolution("not_found", place, note="No place was given.")

        key = canonical(query)
        looks_like_code = len(query) == 3 and query.isalpha()

        # 1. An IATA code typed in capitals ("DEL", "GOA") is taken as a code.
        #    Mixed or lower case ("Goa") is read as a city first, because
        #    many cities are also someone else's code (GOA is Genoa).
        if looks_like_code and query.isupper():
            airport = self.get(query)

            if airport:
                return Resolution("exact", place, airport)

        candidates = self._by_city.get(key, [])

        # 2. A city name.
        if candidates:
            primary_code = self._primary.get(key)
            primary = next((a for a in candidates if a.iata == primary_code), None)

            if primary:
                wanted = self._secondary.get(key, set())
                others = [a for a in candidates if a.iata in wanted and a.iata != primary.iata]
                return Resolution("exact", place, primary, others)

            if len(candidates) == 1:
                return Resolution("exact", place, candidates[0])

            options = ", ".join(a.label() for a in candidates)

            return Resolution(
                "ambiguous",
                place,
                alternates=list(candidates),
                note=f"'{place}' has several airports: {options}.",
            )

        # 2b. Not a city after all: a lower-case code such as "nag".
        if looks_like_code:
            airport = self.get(query)

            if airport:
                return Resolution("exact", place, airport)

        # 3. An airport name, e.g. "Charles de Gaulle".
        needle = _normalise(query)
        named = sorted(
            (a for a in self._airports.values() if needle in _normalise(a.name)),
            key=lambda a: a.iata,
        )

        if len(needle) >= 5 and len(named) == 1:
            return Resolution("exact", place, named[0])

        suggestion = self._suggest(key)
        note = (
            f"'{place}' is not a city I can match to an airport. "
            "Countries and regions need a specific city."
        )

        if suggestion:
            note += f" Did you mean {suggestion}?"

        return Resolution("not_found", place, note=note, suggestion=suggestion)

    def _suggest(self, key: str) -> Optional[str]:
        """Closest known city name, offered as a question, never auto-applied."""

        if len(key) < 4:
            return None

        # Known aliases count as names too, so "Bangalor" can suggest Bengaluru.
        pool = list(self._by_city) + [a for a, t in ALIASES.items() if t in self._by_city]
        close = difflib.get_close_matches(key, pool, n=1, cutoff=0.8)

        if not close:
            return None

        return self._by_city[ALIASES.get(close[0], close[0])][0].city


# =========================
# Loading
# =========================

def _load_json(name: str) -> dict:
    with open(DATA_DIR / name, encoding="utf-8") as handle:
        return json.load(handle)


def load_directory(prefer_full_dataset: bool = True) -> AirportDirectory:
    """
    The full ``airportsdata`` dataset when installed (it is a project
    dependency), otherwise the small bundled list. The bundled list is
    enough for demos and tests but covers only a few dozen airports.
    """

    primary = _load_json("primary_airports.json")
    secondary = _load_json("secondary_airports.json")

    if prefer_full_dataset:
        try:
            import airportsdata  # type: ignore

            records = airportsdata.load("IATA")

            if records:
                return AirportDirectory(records, primary, secondary)
        except Exception:  # noqa: BLE001 - fall back to the bundled list
            pass

    return AirportDirectory(_load_json("airports_min.json"), primary, secondary)
