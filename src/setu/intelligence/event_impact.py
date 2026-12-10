"""Evidence-first event intelligence primitives.

This module ranks items for human review only. It never emits a trade signal,
quantity, entry, stop, or order. NLP/model outputs must be normalised into this
contract and retain their source provenance before they can be assessed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlparse

EventCategory = Literal[
    "company_results", "company_order", "corporate_action", "management",
    "regulatory", "credit", "commodity", "currency", "interest_rates",
    "trade_policy", "tariff_sanction", "geopolitics", "election",
    "shipping_supply_chain", "weather", "global_macro", "market_wide",
    "other",
]
EvidenceLabel = Literal["FACT", "FORECAST", "ESTIMATE", "SPECULATION", "UNAVAILABLE"]
Sentiment = Literal["positive", "negative", "mixed", "neutral", "unknown"]
ImpactDirection = Literal["benefit", "hurt", "mixed", "unknown"]
SourceTier = Literal["exchange", "regulator", "company", "government",
                     "licensed_news", "reputable_media", "social", "unknown"]

_SOURCE_POINTS = {
    "exchange": 30, "regulator": 30, "government": 28, "company": 26,
    "licensed_news": 22, "reputable_media": 16, "social": 0, "unknown": 0,
}
_CATEGORY_SET = frozenset({
    "company_results", "company_order", "corporate_action", "management",
    "regulatory", "credit", "commodity", "currency", "interest_rates",
    "trade_policy", "tariff_sanction", "geopolitics", "election",
    "shipping_supply_chain", "weather", "global_macro", "market_wide", "other",
})


@dataclass(frozen=True)
class EventCandidate:
    event_id: str
    headline: str
    category: EventCategory
    source_name: str
    source_url: str
    source_tier: SourceTier
    published_at: datetime
    ingested_at: datetime
    evidence_label: EvidenceLabel
    sentiment: Sentiment = "unknown"
    severity: int = 1
    primary_source_verified: bool = False
    affected_symbols: tuple[str, ...] = ()
    impact_direction: ImpactDirection = "unknown"
    impact_mechanism: str = ""
    geography: str = "unknown"


@dataclass(frozen=True)
class EventAssessment:
    event_id: str
    status: Literal["REVIEW_ONLY", "WATCH_ONLY", "REJECT"]
    priority_score: int
    reasons: tuple[str, ...]
    affected_symbols: tuple[str, ...]
    category: str
    evidence_label: str
    published_at: str
    age_minutes: int
    # This is intentionally never a probability or a trading recommendation.
    trade_authorized: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def assess_event(
    event: EventCandidate,
    *,
    now: datetime | None = None,
    max_age: timedelta = timedelta(hours=24),
) -> EventAssessment:
    """Validate provenance and assign a transparent review-priority score.

    Score inputs are source tier (0-30), evidence label (0-20), severity
    (0-20), and explicit stock exposure (0-30). Social/speculative/unverified
    items are rejected. Macro items without a defensible stock mapping remain
    WATCH_ONLY. Stale items are rejected. No score can authorize an order.
    """
    reasons: list[str] = []
    current = now or datetime.now(timezone.utc)
    _require_aware(event.published_at, "published_at")
    _require_aware(event.ingested_at, "ingested_at")
    _require_aware(current, "now")
    if not event.event_id.strip() or not event.headline.strip() or not event.source_name.strip():
        raise ValueError("event_id, headline and source_name are required")
    if event.category not in _CATEGORY_SET:
        raise ValueError("unsupported event category")
    parsed = urlparse(event.source_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("source_url must be an https URL")
    if event.published_at > event.ingested_at + timedelta(minutes=5):
        raise ValueError("published_at cannot be materially later than ingested_at")
    if not 1 <= event.severity <= 5:
        raise ValueError("severity must be an integer from 1 to 5")
    if event.impact_direction not in {"benefit", "hurt", "mixed", "unknown"}:
        raise ValueError("invalid impact direction")
    if event.evidence_label not in {"FACT", "FORECAST", "ESTIMATE", "SPECULATION", "UNAVAILABLE"}:
        raise ValueError("invalid evidence label")
    if event.sentiment not in {"positive", "negative", "mixed", "neutral", "unknown"}:
        raise ValueError("invalid sentiment")
    if event.source_tier not in _SOURCE_POINTS:
        raise ValueError("invalid source tier")

    age = max(0, int((current - event.published_at).total_seconds() // 60))
    symbols = tuple(sorted({s.strip().upper() for s in event.affected_symbols if s.strip()}))
    if any(not s.replace("-", "").replace("&", "").isalnum() for s in symbols):
        raise ValueError("affected_symbols must contain exchange symbols, not free-form text")

    if age > int(max_age.total_seconds() // 60):
        reasons.append("stale_event")
    if event.source_tier == "social":
        reasons.append("social_source_not_eligible")
    if event.evidence_label in {"SPECULATION", "UNAVAILABLE"}:
        reasons.append("evidence_not_verified_fact")
    if not event.primary_source_verified:
        reasons.append("primary_source_not_verified")
    if not event.impact_mechanism.strip() and symbols:
        reasons.append("company_impact_mechanism_missing")

    exposure_points = 30 if symbols and event.impact_direction in {"benefit", "hurt", "mixed"} and event.impact_mechanism.strip() else 0
    evidence_points = {"FACT": 20, "FORECAST": 10, "ESTIMATE": 8, "SPECULATION": 0, "UNAVAILABLE": 0}[event.evidence_label]
    severity_points = (event.severity - 1) * 5
    source_points = _SOURCE_POINTS[event.source_tier]
    score = min(100, source_points + evidence_points + severity_points + exposure_points)

    reject_reasons = {"stale_event", "social_source_not_eligible", "evidence_not_verified_fact", "primary_source_not_verified"}
    if reject_reasons.intersection(reasons):
        status = "REJECT"
    elif not symbols or event.impact_direction == "unknown" or not event.impact_mechanism.strip():
        status = "WATCH_ONLY"
        reasons.append("no_verified_company_level_exposure")
    else:
        status = "REVIEW_ONLY"
    if status == "REVIEW_ONLY":
        reasons.append("human_review_required_no_trade_authority")
    return EventAssessment(
        event_id=event.event_id,
        status=status,
        priority_score=score,
        reasons=tuple(reasons),
        affected_symbols=symbols,
        category=event.category,
        evidence_label=event.evidence_label,
        published_at=event.published_at.isoformat(),
        age_minutes=age,
    )


def _require_aware(value: datetime, field: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
