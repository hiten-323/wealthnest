"""The ten-question event record from spec v2.

Unknown stays unknown. This module does not decide that a price has already
moved, and it does not assign a confidence without a stated basis.
"""

from __future__ import annotations

from typing import Any

QUESTIONS = (
    "what",
    "when_first_public",
    "primary_source",
    "is_new",
    "priced_in",
    "materiality",
    "horizon",
    "contradicting_evidence",
    "confidence",
    "invalidation",
)
_PRICED = frozenset({"unknown", "not_measured"})
_LABELS = frozenset({"FACT", "FORECAST", "ESTIMATE", "SPECULATION", "UNAVAILABLE"})


def event_record(
    *,
    what: str,
    when_first_public: str | None,
    primary_source: str,
    is_new: bool | None,
    materiality: str,
    horizon: str,
    contradicting_evidence: str,
    invalidation: str,
    priced_in: str = "unknown",
    confidence: float | None = None,
    confidence_basis: str | None = None,
    data_label: str = "UNAVAILABLE",
    source_url: str | None = None,
) -> dict[str, Any]:
    if not what.strip() or not primary_source.strip():
        raise ValueError("what and primary_source are required")
    if priced_in not in _PRICED:
        raise ValueError("priced_in stays unknown until a separate measured test says otherwise")
    if data_label not in _LABELS:
        raise ValueError("data_label must separate fact, forecast, estimate, speculation, or unavailable")
    if confidence is not None:
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must sit in [0, 1]")
        if not confidence_basis:
            raise ValueError("confidence requires a basis")
    return {
        "what": what.strip(),
        "when_first_public": when_first_public,
        "primary_source": primary_source.strip(),
        "is_new": is_new,
        "priced_in": priced_in,
        "materiality": materiality,
        "horizon": horizon,
        "contradicting_evidence": contradicting_evidence,
        "confidence": confidence,
        "confidence_basis": confidence_basis,
        "invalidation": invalidation,
        "data_label": data_label,
        "source_url": source_url,
    }


def label_disclosure(row: dict[str, Any]) -> dict[str, Any]:
    """One PIT or SAST JSON row. Fields that the row does not contain stay unknown."""
    symbol = str(row.get("symbol") or "").strip()
    what = " ".join(
        str(row.get(key) or "").strip()
        for key in ("symbol", "personCategory", "acqMode", "tdpTransactionType", "secType")
    ).strip()
    if not symbol or not what:
        raise ValueError("disclosure row has no symbol")
    when = row.get("intimDt") or row.get("date")
    link = row.get("xbrl")
    return event_record(
        what=what,
        when_first_public=str(when) if when else None,
        primary_source="NSE disclosure JSON",
        is_new=None,
        materiality="not measured from this row",
        horizon="unknown",
        contradicting_evidence="not assessed",
        invalidation="row withdrawn or an XBRL file contradicts this JSON",
        data_label="FACT",
        source_url=str(link) if link else "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading",
    )
