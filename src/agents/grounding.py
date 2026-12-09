"""
Grounding guard: no unsourced money or temperature figure reaches the user.

The itinerary writer is given a FACTS block. Any amount or temperature in
its output that does not also appear in FACTS is replaced with a visible
marker, and counted. Matching is on numeric value, within a small
tolerance, so formatting differences ("1,200" vs "1200") do not matter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_CUR_BEFORE = r"(?:₹|\$|€|£|USD|EUR|INR|GBP|Rs\.?|US\$)"
_CUR_AFTER = r"(?:USD|EUR|INR|GBP|rupees|dollars|euros|pounds)"

MONEY_RE = re.compile(
    rf"(?P<before>{_CUR_BEFORE})\s?(?P<n1>{_NUM})(?:\s?[kK]\b)?"
    rf"|(?P<n2>{_NUM})(?:\s?[kK])?\s?(?P<after>{_CUR_AFTER})\b",
    re.IGNORECASE,
)

TEMP_RE = re.compile(rf"(?P<n>-?{_NUM})\s?°\s?[CFcf]?|(?P<m>-?{_NUM})\s?degrees\b", re.IGNORECASE)

_DIST_UNIT = r"(?:km|kms|kilomet(?:re|er)s?|miles?|mi)\b"
_DIST_CORE = rf"(?P<a>{_NUM})(?:\s?[-\u2013\u2011]\s?(?P<b>{_NUM}))?\s?{_DIST_UNIT}"

DIST_RE = re.compile(_DIST_CORE, re.IGNORECASE)
# "(about 12 km)" style asides: removed whole when not backed by data.
PAREN_DIST_RE = re.compile(
    rf"\s*\(\s*(?:[\u2248~]|about|approx\.?|around)?\s*{_DIST_CORE}(?:\s+[^()]{{0,40}})?\s*\)",
    re.IGNORECASE,
)

MONEY_MARK = "[amount not verified]"
DIST_MARK = "[distance not verified]"
TEMP_MARK = "[temperature not verified]"


def _value(raw: str, text: str = "") -> float:
    value = float(raw.replace(",", ""))

    return value * 1000 if re.search(r"\d\s?[kK]\b", text) else value


def money_values(text: str) -> set[float]:
    found = set()

    for match in MONEY_RE.finditer(text):
        raw = match.group("n1") or match.group("n2")
        found.add(_value(raw, match.group(0)))

    return found


def temp_values(text: str) -> set[float]:
    return {float((m.group("n") or m.group("m")).replace(",", "")) for m in TEMP_RE.finditer(text)}


def dist_values(text: str) -> set[float]:
    found = set()

    for match in DIST_RE.finditer(text):
        found.add(float(match.group("a").replace(",", "")))

        if match.group("b"):
            found.add(float(match.group("b").replace(",", "")))

    return found


def _close(value: float, allowed: set[float], tolerance: float) -> bool:
    return any(abs(value - a) <= max(tolerance * abs(a), 0.5) for a in allowed)


@dataclass
class GuardReport:
    removed_amounts: list[str] = field(default_factory=list)
    removed_temps: list[str] = field(default_factory=list)
    removed_distances: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.removed_amounts) + len(self.removed_temps) + len(self.removed_distances)


def enforce(text: str, facts: str) -> tuple[str, GuardReport]:
    """Return (cleaned_text, report). ``facts`` is everything the writer was shown."""

    allowed_money = money_values(facts)
    allowed_temps = temp_values(facts)
    allowed_dists = dist_values(facts)
    report = GuardReport()

    def fix_money(match: re.Match) -> str:
        raw = match.group("n1") or match.group("n2")
        value = _value(raw, match.group(0))

        if _close(value, allowed_money, 0.005):
            return match.group(0)

        report.removed_amounts.append(match.group(0).strip())

        return MONEY_MARK

    def fix_temp(match: re.Match) -> str:
        value = float((match.group("n") or match.group("m")).replace(",", ""))

        if _close(value, allowed_temps, 0.0) or any(abs(value - a) <= 1.0 for a in allowed_temps):
            return match.group(0)

        report.removed_temps.append(match.group(0).strip())

        return TEMP_MARK

    def dist_ok(match: re.Match) -> bool:
        values = [float(match.group("a").replace(",", ""))]

        if match.group("b"):
            values.append(float(match.group("b").replace(",", "")))

        return all(_close(v, allowed_dists, 0.0) for v in values)

    def fix_paren_dist(match: re.Match) -> str:
        if dist_ok(match):
            return match.group(0)

        report.removed_distances.append(match.group(0).strip(" ()"))

        return ""  # the whole aside goes, so no marker is left in the sentence

    def fix_dist(match: re.Match) -> str:
        if dist_ok(match):
            return match.group(0)

        report.removed_distances.append(match.group(0).strip())

        return DIST_MARK

    cleaned = PAREN_DIST_RE.sub(fix_paren_dist, text)
    cleaned = DIST_RE.sub(fix_dist, cleaned)
    cleaned = MONEY_RE.sub(fix_money, cleaned)
    cleaned = TEMP_RE.sub(fix_temp, cleaned)

    return cleaned, report
