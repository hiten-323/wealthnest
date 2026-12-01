from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from setu.events.classify import Classification


_STOP = {
    "the", "a", "an", "of", "and", "for", "ltd", "limited", "nse", "bse",
    "india", "company", "has", "have", "this", "that", "with", "from",
}


@dataclass
class DetectedEvent:
    company_key: str
    symbol: str | None
    isin: str | None
    event_type: str
    title: str
    body: str
    published_at: datetime
    source: str
    source_rank: str
    source_url: str
    source_id: str
    exchange: str
    order_value_inr: float | None = None
    raw: dict | None = None

    @property
    def classification(self) -> Classification:
        return Classification(self.event_type, self.order_value_inr)


@dataclass
class DedupeOutcome:
    event: DetectedEvent
    role: str  # primary, duplicate, update
    fingerprint: str
    group_id: str
    signals: bool
    duplicate_of: str | None = None


def tokens(text: str) -> set[str]:
    cleaned = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    return {tok for tok in cleaned.split() if tok not in _STOP and len(tok) > 2}


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def fingerprint(event: DetectedEvent) -> str:
    toks = " ".join(sorted(tokens(f"{event.title} {event.body}"))[:40])
    if event.order_value_inr is None:
        order = ""
    else:
        order = str(int(round(event.order_value_inr, -5)))
    payload = f"{event.company_key}|{event.event_type}|{order}|{toks}"
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


def dedupe(events: list[DetectedEvent], window_days: int = 10) -> list[DedupeOutcome]:
    """Collapse repeats across feeds. A genuine numeric revision can signal once; a repeat cannot."""
    ordered = sorted(events, key=lambda item: item.published_at)
    outcomes: list[DedupeOutcome] = []
    seen_source: set[str] = set()
    for event in ordered:
        fp = fingerprint(event)
        if event.source_id and event.source_id in seen_source:
            outcomes.append(DedupeOutcome(event, "duplicate", fp, fp, False, event.source_id))
            continue
        if event.source_id:
            seen_source.add(event.source_id)
        match = _find_match(event, outcomes, window_days)
        if match is None:
            outcomes.append(DedupeOutcome(event, "primary", fp, fp, True, None))
            continue
        same_value = _same_money(event.order_value_inr, match.event.order_value_inr)
        if same_value:
            outcomes.append(DedupeOutcome(event, "duplicate", fp, match.group_id, False, match.fingerprint))
            continue
        outcomes.append(DedupeOutcome(event, "update", fp, match.group_id, True, match.fingerprint))
    return outcomes


def _find_match(event: DetectedEvent, prior: list[DedupeOutcome], window_days: int) -> DedupeOutcome | None:
    event_tokens = tokens(f"{event.title} {event.body}")
    for outcome in reversed(prior):
        if outcome.role == "duplicate":
            continue
        other = outcome.event
        if other.company_key != event.company_key or other.event_type != event.event_type:
            continue
        if abs(event.published_at - other.published_at) > timedelta(days=window_days):
            continue
        similarity = jaccard(event_tokens, tokens(f"{other.title} {other.body}"))
        if similarity >= 0.72 or (similarity >= 0.45 and not _same_money(event.order_value_inr, other.order_value_inr)):
            return outcome
    return None


def _same_money(left: float | None, right: float | None) -> bool:
    if left is None and right is None:
        return True
    if left is None or right is None:
        return False
    base = max(abs(left), abs(right), 1.0)
    return abs(left - right) / base <= 0.10
