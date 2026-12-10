"""Fail-closed intraday Nifty session regime classification.

This is a deterministic research primitive. It consumes a timestamped market
snapshot supplied by a future licensed feed adapter; it does not fetch prices,
rank stocks, emit orders, or authorise trading. Thresholds are provisional
classification heuristics and require validation before strategy use.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta
from math import isfinite
from typing import Literal
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)

# Provisional regime thresholds; not calibrated trade-entry thresholds.
BULL_BREADTH = 0.60
BEAR_BREADTH = 0.40
HIGH_VOL_PERCENTILE = 90.0


@dataclass(frozen=True)
class NiftySessionSnapshot:
    observed_at: datetime
    source_timestamp: datetime
    source_name: str
    source_status: str
    nifty_open: float
    nifty_high: float
    nifty_low: float
    nifty_last: float
    nifty_vwap: float
    return_15m_pct: float
    advancers: int
    decliners: int
    unchanged: int
    sector_positive_ratio: float
    volatility_percentile: float


@dataclass(frozen=True)
class SessionRegimeAssessment:
    status: Literal["AVAILABLE", "UNAVAILABLE"]
    regime: Literal["BULLISH", "BEARISH", "SIDEWAYS", "HIGH_VOLATILITY", "UNCERTAIN"]
    long_only_posture: Literal[
        "PREFER_RELATIVE_STRENGTH_LONGS",
        "NO_NEW_LONGS",
        "SELECTIVE_LONGS_ONLY",
        "WAIT_FOR_CONFIRMATION",
        "NO_TRADE",
    ]
    reasons: tuple[str, ...]
    observed_at: str | None
    data_age_seconds: int | None
    breadth_ratio: float | None
    sector_positive_ratio: float | None
    volatility_percentile: float | None
    trade_authorized: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def classify_nifty_session(
    snapshot: NiftySessionSnapshot | None,
    *,
    now: datetime,
    max_age: timedelta = timedelta(minutes=10),
) -> SessionRegimeAssessment:
    """Classify the current NSE session; missing/stale/invalid inputs fail closed."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if max_age <= timedelta(0):
        raise ValueError("max_age must be positive")
    if snapshot is None:
        return _unavailable("snapshot_missing")

    observed = _aware(snapshot.observed_at, "observed_at")
    source_time = _aware(snapshot.source_timestamp, "source_timestamp")
    current = now.astimezone(IST)
    observed_ist = observed.astimezone(IST)
    source_ist = source_time.astimezone(IST)

    if not isinstance(snapshot.source_name, str) or not snapshot.source_name.strip() or snapshot.source_status != "ok":
        return _unavailable("source_not_healthy", observed)
    observed_age = (now.astimezone(IST) - observed_ist).total_seconds()
    if observed_age < -60:
        return _unavailable("observation_timestamp_in_future", observed, int(observed_age))
    if observed_age > max_age.total_seconds():
        return _unavailable("stale_observation", observed, int(observed_age))
    if source_ist > observed_ist + timedelta(minutes=1):
        return _unavailable("source_timestamp_after_observation", observed)
    if not (MARKET_OPEN <= current.time() <= MARKET_CLOSE):
        return _unavailable("outside_nse_cash_session", observed)
    if not (MARKET_OPEN <= observed_ist.time() <= MARKET_CLOSE):
        return _unavailable("observation_outside_nse_cash_session", observed)
    age = int((now.astimezone(IST) - source_ist).total_seconds())
    if age < -60:
        return _unavailable("source_timestamp_in_future", observed, age)
    if age > max_age.total_seconds():
        return _unavailable("stale_market_snapshot", observed, age)

    numeric = {
        "nifty_open": snapshot.nifty_open,
        "nifty_high": snapshot.nifty_high,
        "nifty_low": snapshot.nifty_low,
        "nifty_last": snapshot.nifty_last,
        "nifty_vwap": snapshot.nifty_vwap,
        "return_15m_pct": snapshot.return_15m_pct,
        "sector_positive_ratio": snapshot.sector_positive_ratio,
        "volatility_percentile": snapshot.volatility_percentile,
    }
    try:
        finite_inputs = all(isfinite(float(value)) for value in numeric.values())
    except (TypeError, ValueError):
        finite_inputs = False
    if not finite_inputs:
        return _unavailable("non_finite_market_input", observed, age)
    if any(numeric[key] <= 0 for key in ("nifty_open", "nifty_high", "nifty_low", "nifty_last", "nifty_vwap")):
        return _unavailable("non_positive_index_price", observed, age)
    if snapshot.nifty_high < max(snapshot.nifty_open, snapshot.nifty_last, snapshot.nifty_low):
        return _unavailable("inconsistent_index_high_low", observed, age)
    if snapshot.nifty_low > min(snapshot.nifty_open, snapshot.nifty_last, snapshot.nifty_high):
        return _unavailable("inconsistent_index_high_low", observed, age)
    counts = (snapshot.advancers, snapshot.decliners, snapshot.unchanged)
    if any(isinstance(value, bool) or not isinstance(value, int) for value in counts):
        return _unavailable("invalid_breadth_count", observed, age)
    if min(counts) < 0:
        return _unavailable("negative_breadth_count", observed, age)
    total = snapshot.advancers + snapshot.decliners + snapshot.unchanged
    if total <= 0:
        return _unavailable("breadth_unavailable", observed, age)
    if not 0.0 <= snapshot.sector_positive_ratio <= 1.0:
        return _unavailable("invalid_sector_breadth", observed, age)
    if not 0.0 <= snapshot.volatility_percentile <= 100.0:
        return _unavailable("invalid_volatility_percentile", observed, age)

    breadth = snapshot.advancers / total
    above_vwap = snapshot.nifty_last > snapshot.nifty_vwap
    above_open = snapshot.nifty_last > snapshot.nifty_open
    positive_momentum = snapshot.return_15m_pct > 0
    below_vwap = snapshot.nifty_last < snapshot.nifty_vwap
    below_open = snapshot.nifty_last < snapshot.nifty_open
    negative_momentum = snapshot.return_15m_pct < 0

    if snapshot.volatility_percentile >= HIGH_VOL_PERCENTILE:
        regime, posture = "HIGH_VOLATILITY", "WAIT_FOR_CONFIRMATION"
        reasons = ["volatility_in_top_decile", "long_entries_require_separate_confirmation"]
    elif above_vwap and above_open and positive_momentum and breadth >= BULL_BREADTH and snapshot.sector_positive_ratio >= BULL_BREADTH:
        regime, posture = "BULLISH", "PREFER_RELATIVE_STRENGTH_LONGS"
        reasons = ["index_above_vwap_and_open", "positive_15m_momentum", "broad_market_and_sector_confirmation"]
    elif below_vwap and below_open and negative_momentum and breadth <= BEAR_BREADTH and snapshot.sector_positive_ratio <= BEAR_BREADTH:
        regime, posture = "BEARISH", "NO_NEW_LONGS"
        reasons = ["index_below_vwap_and_open", "negative_15m_momentum", "weak_market_and_sector_breadth", "short_selling_not_permitted"]
    else:
        regime, posture = "SIDEWAYS", "SELECTIVE_LONGS_ONLY"
        reasons = ["mixed_or_insufficient_directional_confirmation"]

    return SessionRegimeAssessment(
        status="AVAILABLE",
        regime=regime,
        long_only_posture=posture,
        reasons=tuple(reasons),
        observed_at=observed.isoformat(),
        data_age_seconds=max(0, age),
        breadth_ratio=round(breadth, 4),
        sector_positive_ratio=round(snapshot.sector_positive_ratio, 4),
        volatility_percentile=round(snapshot.volatility_percentile, 2),
        trade_authorized=False,
    )


def _aware(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value


def _unavailable(
    reason: str,
    observed: datetime | None = None,
    age: int | None = None,
) -> SessionRegimeAssessment:
    return SessionRegimeAssessment(
        status="UNAVAILABLE",
        regime="UNCERTAIN",
        long_only_posture="NO_TRADE",
        reasons=(reason,),
        observed_at=observed.isoformat() if observed else None,
        data_age_seconds=max(0, age) if age is not None else None,
        breadth_ratio=None,
        sector_positive_ratio=None,
        volatility_percentile=None,
        trade_authorized=False,
    )
