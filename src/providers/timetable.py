"""
Train timetable interface.

Only SCHEDULES live here: train number, name, times. There is deliberately
no fare and no seat count: no official public source exists for those, so
the app links to IRCTC instead.

No timetable file is bundled yet. Its licence and terms must be checked
first. Until then ``Providers.timetable`` is None and train legs say so.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional, Protocol

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class TrainService:
    number: str
    name: str
    departs: str  # "HH:MM" at the origin station
    arrives: str  # "HH:MM" at the destination station
    minutes: int
    days: str = "daily"


class TrainTimetable(Protocol):
    as_of: date
    source: str

    def direct_trains(self, from_station: str, to_station: str) -> list[TrainService]:
        ...


@dataclass
class StaticTimetable:
    """In-memory timetable. Used by tests and by a future file loader."""

    as_of: date
    source: str
    services: dict = field(default_factory=dict)  # (from, to) -> [TrainService]

    def direct_trains(self, from_station: str, to_station: str) -> list[TrainService]:
        return list(self.services.get((from_station.upper(), to_station.upper()), []))


def load_timetable(path: Optional[Path] = None) -> StaticTimetable:
    """Load the curated Indian Railways timetable from JSON."""
    file_path = path or (DATA_DIR / "trains.json")
    if not file_path.exists():
        return StaticTimetable(as_of=date.today(), source="Empty timetable", services={})

    with open(file_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    meta = data.get("_meta", {})
    as_of_str = meta.get("as_of", "2026-10-31")
    as_of = date.fromisoformat(as_of_str)
    source = meta.get("source", "Indian Railways NTES")

    services: dict[tuple[str, str], list[TrainService]] = {}
    for item in data.get("services", []):
        origin = item["from"].upper()
        destination = item["to"].upper()
        train_list = [
            TrainService(
                number=t["number"],
                name=t["name"],
                departs=t["departs"],
                arrives=t["arrives"],
                minutes=t["minutes"],
                days=t.get("days", "daily"),
            )
            for t in item.get("trains", [])
        ]
        services[(origin, destination)] = train_list

    return StaticTimetable(as_of=as_of, source=source, services=services)

