"""Liquidity, price-cap, and surveillance constants for the bhavcopy universe.

The three low-price ids are scored inside the evidence search, in
`strategy.confluence.EVIDENCE_IDEAS`. They are not a second trial budget.
The ₹20 count is a slice of the ₹50 trades, not a separate candidate.
"""

from __future__ import annotations

from dataclasses import dataclass

# Fixed before the bhavcopy run.
PRICE_CAP = 50.0
PRICE_CAP_TIGHT = 20.0
MIN_MEDIAN_TURNOVER = 500_000.0
TURNOVER_LOOKBACK = 20
MAX_BAR_RANGE = 0.10
BREAKOUT_LOOKBACK = 252
# Series printed on the bhavcopy that day. ASM/GSM names that stay in EQ are not in this set.
SURVEILLANCE_SERIES = frozenset({"BE", "BZ", "BL", "BT"})
TRADEABLE_SERIES = frozenset({"EQ"})
SMALL_ACCOUNT_HOLD_SESSIONS = 60
SMALL_ACCOUNT_MAX_POSITIONS = 2
# Gross two-R must clear this multiple of the round-trip cost, including the DP charge.
EDGE_COST_MULTIPLE = 3.0


@dataclass(frozen=True)
class LowPriceIdea:
    id: str
    description: str

    @property
    def family(self) -> str:
        return "lowprice"


LOWPRICE_IDEAS: tuple[LowPriceIdea, ...] = (
    LowPriceIdea(
        "lowprice_breakout_nifty",
        "Buy the next open after an EQ-series close under ₹50 that is a new 252-session high, adjusted only for splits and bonuses whose ex-date is already known, while the previous Nifty close is above its 200-day average. Median turnover and the bar-range proxy have to pass. Surveillance series on that bhavcopy are excluded.",
    ),
    LowPriceIdea(
        "lowprice_promoter_open_market",
        "The round-3 open-market promoter rule, unchanged at 0.10% of market cap, restricted to names whose previous NSE bhavcopy close is under ₹50 and whose series that day is EQ.",
    ),
    LowPriceIdea(
        "lowprice_ensemble_agree",
        "Buy only when the breakout rule and the promoter rule both name the same symbol for the same next open. No other combination is searched.",
    ),
)


def lowprice_trials() -> int:
    return len(LOWPRICE_IDEAS)


def circuit_lock(open_: float, high: float, low: float, close: float, previous_close: float) -> bool:
    """A one-price bar that did not print at the previous close.

    This is the locked-bar proxy available from the bhavcopy. It is not an official price-band file.
    """
    if min(open_, high, low, close, previous_close) <= 0:
        return False
    locked = open_ == high == low == close
    return locked and close != previous_close


def passes_liquidity(turnovers: list[float], high: float, low: float, close: float) -> tuple[bool, str | None]:
    window = [value for value in turnovers if value == value and value >= 0]
    if len(window) < TURNOVER_LOOKBACK:
        return False, "turnover_history_short"
    median = sorted(window)[len(window) // 2]
    if median < MIN_MEDIAN_TURNOVER:
        return False, "median_turnover_below_floor"
    if close <= 0 or high < low:
        return False, "bad_bar"
    if (high - low) / close > MAX_BAR_RANGE:
        return False, "range_proxy_wide"
    return True, None
