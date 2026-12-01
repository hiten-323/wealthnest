"""Strategy C. Parameters were fixed before any scored run.

This rule is not in the enablement trial list. It is not paper-enabled.
Long only. The regime classifier has to allow `range` before an entry is used.
"""

from __future__ import annotations

MEAN_REVERSION_LOOKBACK = 20
MEAN_REVERSION_ATR_WINDOW = 14
MEAN_REVERSION_ATR_MULT = 2.0


def mean_reversion_state(high: list[float], low: list[float], close: list[float]) -> str:
    """Return entry, exit, or none from bars up to and including the last close.

    Entry: last close is at least two ATRs under the 20-day mean.
    Exit: the close has crossed back up through that mean.
    """
    if not (len(high) == len(low) == len(close)):
        raise ValueError("high, low and close must be the same length")
    if len(close) < MEAN_REVERSION_LOOKBACK:
        return "none"
    window = close[-MEAN_REVERSION_LOOKBACK:]
    if any(price <= 0 for price in window):
        return "none"
    mean = sum(window) / MEAN_REVERSION_LOOKBACK
    atr = _atr(high, low, close)
    last = close[-1]
    prior = close[-2]
    if atr is None or atr <= 0:
        return "none"
    if last <= mean - MEAN_REVERSION_ATR_MULT * atr:
        return "entry"
    if prior < mean <= last:
        return "exit"
    return "none"


def _atr(high: list[float], low: list[float], close: list[float]) -> float | None:
    if len(close) < MEAN_REVERSION_ATR_WINDOW + 1:
        return None
    ranges: list[float] = []
    start = len(close) - MEAN_REVERSION_ATR_WINDOW
    for index in range(start, len(close)):
        previous = close[index - 1]
        if previous <= 0:
            return None
        true_range = max(high[index] - low[index], abs(high[index] - previous), abs(low[index] - previous))
        if true_range < 0:
            return None
        ranges.append(true_range)
    return sum(ranges) / len(ranges)
