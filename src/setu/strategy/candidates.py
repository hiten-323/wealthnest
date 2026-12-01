"""Pre-registered candidates. Nothing in this file is chosen from a backtest.

The gate in `setu.research.enablement` is the only thing that can enable one of
these ids. Adding a candidate raises the multiple-testing count.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# Fixed before any run on this universe. The untouched test starts the next session.
DATA_START = date(2006, 1, 1)
VALIDATION_START = date(2016, 1, 1)
VALIDATION_END = date(2021, 12, 31)
TEST_START = date(2022, 1, 1)

# The gate is judged at this capital so the question is edge, not the ₹75 notional cap.
# Other capitals are a cost check, not extra strategies.
GATE_CAPITAL = 1_000_000.0
CAPITAL_GRID = (500.0, 1_000.0, 10_000.0, 100_000.0, 1_000_000.0)

MIN_ADTV = 50_000_000.0
ORDER_MATERIALITY = 0.05
LOW_VOL_HV20 = 0.25
UPTREND_REGIMES = frozenset({"strong_up", "weak_up"})
TRADEABLE_REGIMES = frozenset({"strong_up", "weak_up", "range"})


@dataclass(frozen=True)
class Candidate:
    id: str
    family: str
    description: str
    needs_events: bool
    needs_financials: bool


CANDIDATES: tuple[Candidate, ...] = (
    Candidate(
        "positive_quarter_drift",
        "event",
        "Results filing only when the point-in-time quarter already shows positive net profit and positive revenue growth. This is not a surprise versus an analyst consensus; no consensus feed is wired.",
        True,
        True,
    ),
    Candidate(
        "material_order",
        "event",
        "Order-win filing only when the stated order value is at least 5% of point-in-time trailing revenue. Missing revenue or a missing order value does not trade.",
        True,
        True,
    ),
    Candidate(
        "rs_uptrend",
        "price",
        "Close above the 200-day average, 20-day above 50-day, positive 60-day slope, positive 60-day relative strength versus the Nifty, liquidity floor, and a strong_up or weak_up regime only.",
        False,
        False,
    ),
    Candidate(
        "trend_regime",
        "price",
        "Close above the 200-day average with a positive 60-day slope, liquidity floor, and the benchmark outside weak_down and high_vol. Relative strength is not required.",
        False,
        False,
    ),
    Candidate(
        "low_vol_quality",
        "price",
        "Close above the 200-day average, 20-day realised volatility under 0.25, point-in-time net profit positive, liquidity floor, benchmark outside weak_down and high_vol.",
        False,
        True,
    ),
    Candidate(
        "buyback_uptrend",
        "event",
        "Buyback filing, close above the 200-day average, liquidity floor, strong_up or weak_up regime.",
        True,
        False,
    ),
    Candidate(
        "dividend_uptrend",
        "event",
        "Dividend filing, close above the 200-day average, liquidity floor, strong_up or weak_up regime.",
        True,
        False,
    ),
)


def candidate_ids() -> tuple[str, ...]:
    return tuple(item.id for item in CANDIDATES)


def trials() -> int:
    """Configurations examined. Capital levels are not extra trials."""
    return len(CANDIDATES)
