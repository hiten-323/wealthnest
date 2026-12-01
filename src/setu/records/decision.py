"""One decision, trade or no-trade, with the fields spec v2 requires.

A probability is omitted unless the caller supplies a calibrated value.
This module does not invent one.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from setu.db.models import DecisionRecord

RECORD_VERSION = "decision-v1"
RECORD_FIELDS = (
    "record_version",
    "record_id",
    "decision",
    "instrument",
    "exchange",
    "timestamps",
    "versions",
    "evidence_for",
    "evidence_against",
    "entry",
    "exit_plan",
    "gross_expected",
    "costs_expected",
    "net_expected",
    "calibrated_probability",
    "adverse_move",
    "quantity",
    "max_loss",
    "rejection_reasons",
    "simulated",
    "live_order",
    "data_label",
)


def build_decision(
    *,
    record_id: str,
    decision: str,
    instrument: str,
    exchange: str = "NSE",
    strategy_id: str,
    strategy_version: str,
    config_digest: str,
    evidence_for: list[str],
    evidence_against: list[str],
    rejection_reasons: list[str] | None = None,
    quantity: int = 0,
    entry: float | None = None,
    stop: float | None = None,
    exit_plan: str = "",
    gross_expected: float | None = None,
    costs_expected: float | None = None,
    net_expected: float | None = None,
    calibrated_probability: float | None = None,
    probability_basis: str | None = None,
    adverse_move: float | None = None,
    max_loss: float | None = None,
    data_label: str = "UNAVAILABLE",
    prompt_version: str | None = None,
    code_version: str = "setu-0.1.0",
    decided_at: datetime | None = None,
) -> dict[str, Any]:
    """Return a complete record. TRADE requires a positive whole-share size and a stop."""
    kind = decision.upper()
    if kind not in {"TRADE", "NO_TRADE"}:
        raise ValueError("decision must be TRADE or NO_TRADE")
    if not record_id or not instrument or not strategy_id:
        raise ValueError("record_id, instrument and strategy_id are required")
    if calibrated_probability is not None and not 0.0 <= calibrated_probability <= 1.0:
        raise ValueError("calibrated_probability must sit in [0, 1] or be omitted")
    if calibrated_probability is not None and not probability_basis:
        raise ValueError("a calibrated probability needs a stated basis")
    reasons = list(rejection_reasons or [])
    if kind == "TRADE":
        if quantity < 1:
            raise ValueError("a TRADE record needs a positive whole-share quantity")
        if entry is None or entry <= 0 or stop is None or stop <= 0:
            raise ValueError("a TRADE record needs a positive entry and stop")
        if reasons:
            raise ValueError("a TRADE record cannot carry rejection reasons")
    else:
        if quantity != 0:
            raise ValueError("a NO_TRADE record has quantity 0")
        if not reasons:
            raise ValueError("a NO_TRADE record needs at least one rejection reason")
    stamp = decided_at or datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "record_version": RECORD_VERSION,
        "record_id": record_id,
        "decision": kind,
        "instrument": instrument,
        "exchange": exchange,
        "timestamps": {"decided_at": stamp.isoformat()},
        "versions": {
            "strategy_id": strategy_id,
            "strategy_version": strategy_version,
            "prompt_version": prompt_version,
            "config_digest": config_digest,
            "code_version": code_version,
        },
        "evidence_for": list(evidence_for),
        "evidence_against": list(evidence_against),
        "entry": entry,
        "exit_plan": exit_plan,
        "gross_expected": gross_expected,
        "costs_expected": costs_expected,
        "net_expected": net_expected,
        "calibrated_probability": calibrated_probability,
        "probability_basis": probability_basis,
        "adverse_move": adverse_move,
        "quantity": quantity,
        "max_loss": max_loss,
        "rejection_reasons": reasons,
        "simulated": True,
        "live_order": False,
        "data_label": data_label,
    }
    missing = [name for name in RECORD_FIELDS if name not in payload]
    if missing:
        raise ValueError("incomplete decision record: " + ", ".join(missing))
    return payload


def store_decision(session: Session, payload: dict[str, Any]) -> DecisionRecord:
    if payload.get("live_order"):
        raise ValueError("this build does not store a live order")
    row = DecisionRecord(
        record_id=str(payload["record_id"]),
        decision=str(payload["decision"]),
        symbol=str(payload["instrument"]),
        payload=payload,
    )
    session.add(row)
    session.flush()
    return row
