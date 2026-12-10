from datetime import datetime, timedelta, timezone

import pytest

from setu.intelligence.event_impact import EventCandidate, assess_event


NOW = datetime(2026, 12, 10, 9, 30, tzinfo=timezone.utc)


def _event(**changes):
    values = {
        "event_id": "evt-001",
        "headline": "Company receives a material export order",
        "category": "company_order",
        "source_name": "NSE",
        "source_url": "https://www.nseindia.com/example",
        "source_tier": "exchange",
        "published_at": NOW - timedelta(minutes=10),
        "ingested_at": NOW,
        "evidence_label": "FACT",
        "sentiment": "positive",
        "severity": 5,
        "primary_source_verified": True,
        "affected_symbols": ("RELIANCE",),
        "impact_direction": "benefit",
        "impact_mechanism": "Disclosed order value is material relative to trailing revenue.",
        "geography": "India",
    }
    values.update(changes)
    return EventCandidate(**values)


def test_verified_company_event_is_review_only_not_a_trade_signal():
    result = assess_event(_event(), now=NOW)
    assert result.status == "REVIEW_ONLY"
    assert result.priority_score == 100
    assert result.affected_symbols == ("RELIANCE",)
    assert result.trade_authorized is False
    assert "human_review_required_no_trade_authority" in result.reasons


def test_global_event_without_company_mapping_is_watch_only():
    result = assess_event(
        _event(
            category="geopolitics",
            affected_symbols=(),
            impact_direction="unknown",
            impact_mechanism="",
        ),
        now=NOW,
    )
    assert result.status == "WATCH_ONLY"
    assert "no_verified_company_level_exposure" in result.reasons
    assert result.trade_authorized is False


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"source_tier": "social"}, "social_source_not_eligible"),
        ({"evidence_label": "SPECULATION"}, "evidence_not_verified_fact"),
        ({"primary_source_verified": False}, "primary_source_not_verified"),
    ],
)
def test_unverified_or_social_items_are_rejected(changes, reason):
    result = assess_event(_event(**changes), now=NOW)
    assert result.status == "REJECT"
    assert reason in result.reasons
    assert result.trade_authorized is False


def test_stale_event_is_rejected():
    result = assess_event(
        _event(published_at=NOW - timedelta(days=2)),
        now=NOW,
    )
    assert result.status == "REJECT"
    assert "stale_event" in result.reasons


def test_naive_timestamps_are_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        assess_event(_event(published_at=datetime(2026, 12, 10, 9, 0)), now=NOW)


def test_missing_company_mechanism_cannot_be_review_ranked():
    result = assess_event(_event(impact_mechanism=""), now=NOW)
    assert result.status == "WATCH_ONLY"
    assert "company_impact_mechanism_missing" in result.reasons


def test_priority_score_is_not_a_probability():
    payload = assess_event(_event(), now=NOW).to_dict()
    assert "probability" not in payload
    assert payload["trade_authorized"] is False
