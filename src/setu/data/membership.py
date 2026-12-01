"""Point-in-time Nifty 50 membership from NSE Indices press releases.

A date is tradable only when walking the parsed changes back from the official
constituent file still produces 50 symbols. Dates before a gap are unknown.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime


_HEADING = re.compile(r"(?m)^\s*\d+\)\s+Nifty\s*50\s*$", re.I)
_NEXT = re.compile(r"(?m)^\s*\d+\)\s+\S")
_ROW = re.compile(r"(?m)^\s*(\d+)\s+(.+?)\s+([A-Z][A-Z0-9&-]{1,20})\s*$")
_EFFECTIVE = re.compile(
    r"(?:effective from|w\.e\.f\.?)\s+([A-Z][a-z]+ \d{1,2},?\s+\d{4})",
    re.I,
)
_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}


@dataclass(frozen=True)
class IndexChange:
    effective_from: date
    excluded: tuple[str, ...]
    included: tuple[str, ...]
    source_url: str
    published_on: date | None = None
    title: str = ""


@dataclass(frozen=True)
class ParsedNotice:
    change: IndexChange | None
    no_change: bool
    error: str | None


def parse_notice(text: str, source_url: str, published_on: date | None = None, title: str = "") -> ParsedNotice:
    """Read the Nifty 50 section. Other indices in the same PDF are ignored."""
    if re.search(r"no changes are being made in nifty\s*50\b", text, re.I):
        return ParsedNotice(None, True, None)
    match = _HEADING.search(text)
    if not match:
        return ParsedNotice(None, False, "nifty50_section_not_found")
    section = text[match.end() :]
    nxt = _NEXT.search(section)
    if nxt:
        section = section[: nxt.start()]
    if not re.search(r"being excluded", section, re.I):
        return ParsedNotice(None, False, "exclusion_block_not_found")
    parts = re.split(r"being included", section, maxsplit=1, flags=re.I)
    excluded_text = parts[0]
    included_text = parts[1] if len(parts) > 1 else ""
    excluded = tuple(dict.fromkeys(_symbols(excluded_text)))
    included = tuple(dict.fromkeys(_symbols(included_text)))
    if not excluded and not included:
        return ParsedNotice(None, False, "no_symbols_parsed")
    effective = _effective_date(text[: match.start()][-800:] + "\n" + title)
    if effective is None:
        return ParsedNotice(None, False, "effective_date_not_found")
    change = IndexChange(effective, excluded, included, source_url, published_on, title)
    return ParsedNotice(change, False, None)


class MembershipBook:
    def __init__(self, current: set[str], changes: list[IndexChange], list_asof: date) -> None:
        self.current = set(current)
        self.list_asof = list_asof
        # A later notice with the same names replaces the effective date. It is not a second replacement.
        collapsed: dict[tuple[tuple[str, ...], tuple[str, ...]], IndexChange] = {}
        ordered = sorted(changes, key=lambda item: (item.published_on or item.effective_from, item.effective_from))
        for change in ordered:
            if change.effective_from > list_asof:
                continue
            collapsed[(change.excluded, change.included)] = change
        self.changes = sorted(collapsed.values(), key=lambda item: item.effective_from)

    def members_on(self, day: date) -> set[str] | None:
        """Constituents on `day`, or None when the chain does not reconstruct 50 names."""
        if day > self.list_asof:
            return None
        members = set(self.current)
        for change in sorted(self.changes, key=lambda item: item.effective_from, reverse=True):
            if change.effective_from > day:
                members.difference_update(change.included)
                members.update(change.excluded)
        if len(members) != 50:
            return None
        return members

    def coverage_start(self) -> date | None:
        """Earliest day on which members_on still returns 50 names, walking back one change at a time."""
        if len(self.current) != 50:
            return None
        earliest = self.list_asof
        for change in sorted(self.changes, key=lambda item: item.effective_from, reverse=True):
            probe = change.effective_from
            if self.members_on(probe) is None:
                return earliest
            # The session before the change must also reconstruct, otherwise history stops here.
            from datetime import timedelta

            before = probe - timedelta(days=1)
            if self.members_on(before) is None:
                return probe
            earliest = before
        return earliest

    def symbols(self) -> set[str]:
        names = set(self.current)
        for change in self.changes:
            names.update(change.excluded)
            names.update(change.included)
        return names


def _symbols(section: str) -> list[str]:
    found = [symbol for _, _, symbol in _ROW.findall(section)]
    if found:
        return found
    # PDF text often keeps the symbol at the end of the line after a company name.
    loose = []
    for line in section.splitlines():
        match = re.match(r"\s*\d+\s+.+?\s+([A-Z][A-Z0-9&-]{1,20})\s*$", line.strip())
        if match:
            loose.append(match.group(1))
    return loose


def _effective_date(text: str) -> date | None:
    found = list(_EFFECTIVE.finditer(text))
    if not found:
        return None
    raw = found[-1].group(1).replace(",", "")
    parts = raw.split()
    if len(parts) != 3 or parts[0].lower() not in _MONTHS:
        return None
    try:
        return date(int(parts[2]), _MONTHS[parts[0].lower()], int(parts[1]))
    except ValueError:
        return None
