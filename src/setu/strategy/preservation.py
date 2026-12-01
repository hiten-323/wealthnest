"""Capital-preservation helpers. The numbers are fixed and were not fit to a sample."""

from __future__ import annotations

import pandas as pd

# Cash is the position in a downtrend or a high-vol regime. Range is still eligible
# for the event scorer; a quant entry also requires price above the 200-day average.
CASH_REGIMES = {"weak_down", "high_vol"}
GAP_LOOKBACK = 60


def worst_adverse_gap(frame: pd.DataFrame, asof, lookback: int = GAP_LOOKBACK) -> float:
    """Largest prior close-to-open drop, in rupees per share, using bars on or before `asof`.

    Today's open is not included. A missing history returns 0, and the stop distance remains the risk unit.
    """
    if frame is None or frame.empty or "open" not in frame.columns or "close" not in frame.columns:
        return 0.0
    dates = [day for day in frame.index if day <= asof]
    if len(dates) < 2:
        return 0.0
    dates = dates[-(lookback + 1) :]
    worst = 0.0
    for earlier, later in zip(dates, dates[1:]):
        prev_close = float(frame.loc[earlier, "close"])
        opened = float(frame.loc[later, "open"])
        if prev_close == prev_close and opened == opened:
            worst = max(worst, prev_close - opened)
    return float(worst)


def locked_stop(entry: float, initial_stop: float, close: float, current_stop: float, atr_trail: float | None) -> float:
    """Raise the stop. Never lower it.

    After one unit of initial risk in favour of the trade, the stop moves to the entry.
    After two units, it locks one unit of profit. An ATR trail can only raise it further.
    """
    stop = current_stop
    if atr_trail is not None and atr_trail == atr_trail:
        stop = max(stop, atr_trail)
    risk = entry - initial_stop
    if risk <= 0 or close != close:
        return stop
    gain = close - entry
    if gain >= 2 * risk:
        stop = max(stop, entry + risk)
    elif gain >= risk:
        stop = max(stop, entry)
    return stop
