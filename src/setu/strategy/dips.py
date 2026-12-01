"""Buy-the-dip rules fixed before the run. The fill is the next open.

The close that defines the dip is not the entry price. A later close is not
an input to an earlier signal.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

SYMBOLS = ("BAJFINANCE", "BHARTIARTL", "ICICIBANK")
HIGH_WINDOW = 20
SMA_FAST = 50
SMA_SLOW = 200
RSI_PERIOD = 14
RSI_MAX = 35.0
TARGET = 0.06
STOP = 0.04
TIME_STOP = 20
JUMP = 0.20

ENTRIES = ("dip_3", "dip_5", "dip_8", "rsi_35", "pullback_50")
EXITS = ("hold_5", "hold_10", "hold_20", "bracket_6_4")
HOLDS = {"hold_5": 5, "hold_10": 10, "hold_20": 20}
CAPITALS = (500.0, 25_000.0)

# Listed-equity STCG. Headline 15% until the 23 July 2024 change, then 20%.
# Cess on the tax was 3% before 1 April 2018 and 4% after that. Surcharge is
# not applied: these tickets do not reach a surcharge slab.
_STCG_HEADLINE_CHANGE = date(2024, 7, 23)
_CESS_CHANGE = date(2018, 4, 1)


def rule_ids() -> tuple[str, ...]:
    return tuple(f"{entry}_{exit_name}" for entry in ENTRIES for exit_name in EXITS)


def stcg_rate(exit_day: date) -> float:
    """Point-in-time short-term rate, including cess, for a listed equity sell."""
    headline = 0.20 if exit_day >= _STCG_HEADLINE_CHANGE else 0.15
    cess = 0.04 if exit_day >= _CESS_CHANGE else 0.03
    return headline * (1.0 + cess)


def stcg_tax(pnl: float, exit_day: date) -> float:
    """Tax on a winning trade. A loss does not create a tax credit in this line."""
    if pnl <= 0:
        return 0.0
    return pnl * stcg_rate(exit_day)


def sma(values: np.ndarray, window: int) -> np.ndarray:
    """Simple average ending on this row. A short history stays empty."""
    return pd.Series(values).rolling(window, min_periods=window).mean().to_numpy()


def rolling_high(high: np.ndarray, window: int) -> np.ndarray:
    """Highest high of the last `window` rows, including this row."""
    return pd.Series(high).rolling(window, min_periods=window).max().to_numpy()


def wilder_rsi(close: np.ndarray, period: int = RSI_PERIOD) -> np.ndarray:
    """Wilder RSI. The seed is the simple average of the first `period` changes."""
    out = np.full(len(close), np.nan)
    if len(close) <= period:
        return out
    delta = np.diff(close, prepend=np.nan)
    gain = np.where(np.isfinite(delta), np.maximum(delta, 0.0), np.nan)
    loss = np.where(np.isfinite(delta), np.maximum(-delta, 0.0), np.nan)
    if not np.isfinite(gain[1 : period + 1]).all() or not np.isfinite(loss[1 : period + 1]).all():
        return out
    avg_gain = float(np.mean(gain[1 : period + 1]))
    avg_loss = float(np.mean(loss[1 : period + 1]))
    out[period] = _rsi_value(avg_gain, avg_loss)
    for index in range(period + 1, len(close)):
        if not np.isfinite(gain[index]) or not np.isfinite(loss[index]):
            avg_gain = np.nan
            avg_loss = np.nan
            continue
        if not np.isfinite(avg_gain) or not np.isfinite(avg_loss):
            continue
        avg_gain = (avg_gain * (period - 1) + gain[index]) / period
        avg_loss = (avg_loss * (period - 1) + loss[index]) / period
        out[index] = _rsi_value(avg_gain, avg_loss)
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def dip_signal(close: np.ndarray, high: np.ndarray, slow: np.ndarray, pct: float) -> np.ndarray:
    """Close at least `pct` under the 20-session high, and still above the 200-day average."""
    peak = rolling_high(high, HIGH_WINDOW)
    return (
        np.isfinite(close)
        & np.isfinite(peak)
        & np.isfinite(slow)
        & (peak > 0)
        & (slow > 0)
        & (close > slow)
        & (close <= peak * (1.0 - pct))
    )


def rsi_signal(close: np.ndarray, slow: np.ndarray) -> np.ndarray:
    """RSI(14) below 35 while the close is above the 200-day average."""
    strength = wilder_rsi(close, RSI_PERIOD)
    return np.isfinite(strength) & np.isfinite(slow) & (close > slow) & (slow > 0) & (strength < RSI_MAX)


def pullback_signal(close: np.ndarray, low: np.ndarray, fast: np.ndarray, slow: np.ndarray) -> np.ndarray:
    """Uptrend, and this bar tags the 50-day average after closing above it last session."""
    tagged = np.isfinite(low) & np.isfinite(fast) & (fast > 0) & (low <= fast)
    uptrend = np.isfinite(close) & np.isfinite(slow) & (slow > 0) & (close > slow)
    prior_above = np.zeros(len(close), dtype=bool)
    if len(close) > 1:
        prior_above[1:] = np.isfinite(close[:-1]) & np.isfinite(fast[:-1]) & (close[:-1] > fast[:-1])
    return tagged & uptrend & prior_above


def signals(close: np.ndarray, high: np.ndarray, low: np.ndarray) -> dict[str, np.ndarray]:
    fast = sma(close, SMA_FAST)
    slow = sma(close, SMA_SLOW)
    return {
        "dip_3": dip_signal(close, high, slow, 0.03),
        "dip_5": dip_signal(close, high, slow, 0.05),
        "dip_8": dip_signal(close, high, slow, 0.08),
        "rsi_35": rsi_signal(close, slow),
        "pullback_50": pullback_signal(close, low, fast, slow),
    }


def hold_exit(close: np.ndarray, entry_index: int, sessions: int):
    """Close of the Nth session, counting the entry session as day one."""
    last = entry_index + sessions - 1
    if last >= len(close):
        return None
    price = float(close[last])
    if not np.isfinite(price) or price <= 0:
        return None
    return last, price, "hold"


def bracket_exit(open_: np.ndarray, high: np.ndarray, low: np.ndarray, close: np.ndarray, entry_index: int, raw_entry: float):
    """+6% target, −4% stop, else the close after 20 sessions. A stop is filled before a target in the same bar.

    An open that is already through the stop or the target is filled at that open.
    """
    stop_px = raw_entry * (1.0 - STOP)
    target_px = raw_entry * (1.0 + TARGET)
    last = entry_index + TIME_STOP - 1
    if last >= len(close):
        return None
    for index in range(entry_index, last + 1):
        opened = float(open_[index])
        if not np.isfinite(opened) or opened <= 0:
            return None
        if opened <= stop_px:
            return index, opened, "gap_stop"
        if opened >= target_px:
            return index, opened, "gap_target"
        lo = float(low[index])
        hi = float(high[index])
        if not np.isfinite(lo) or not np.isfinite(hi):
            return None
        if lo <= stop_px:
            return index, stop_px, "stop"
        if hi >= target_px:
            return index, target_px, "target"
    ended = float(close[last])
    if not np.isfinite(ended) or ended <= 0:
        return None
    return last, ended, "time"


def plan_trades(signal, open_, high, low, close, prev, turnover, exit_name: str) -> tuple[list[dict], int]:
    """One position at a time. The fill is the next open. A 20% bar is set aside.

    The second value is how many planned exits were dropped because a bar in the
    hold moved more than 20% against the previous close.
    """
    from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER

    liquid = pd.Series(turnover).rolling(20, min_periods=20).median().to_numpy()
    trades: list[dict] = []
    set_aside = 0
    index = 0
    while index < len(close) - 1:
        if not signal[index] or not np.isfinite(liquid[index]) or liquid[index] < MIN_MEDIAN_TURNOVER:
            index += 1
            continue
        if jump(close, prev, index):
            index += 1
            continue
        entry = index + 1
        raw_entry = float(open_[entry])
        before = float(prev[entry])
        if not np.isfinite(raw_entry) or raw_entry <= 0 or not np.isfinite(before) or before <= 0:
            index += 1
            continue
        if abs(raw_entry / before - 1.0) > JUMP:
            index += 1
            continue
        if exit_name in HOLDS:
            outcome = hold_exit(close, entry, HOLDS[exit_name])
        elif exit_name == "bracket_6_4":
            outcome = bracket_exit(open_, high, low, close, entry, raw_entry)
        else:
            raise ValueError(exit_name)
        if outcome is None:
            index += 1
            continue
        exit_index, raw_exit, reason = outcome
        if any(jump(close, prev, cursor) for cursor in range(entry, exit_index + 1)):
            set_aside += 1
            index = exit_index + 1
            continue
        trades.append(
            {
                "signal_index": index,
                "entry_index": entry,
                "exit_index": exit_index,
                "raw_entry": raw_entry,
                "raw_exit": float(raw_exit),
                "reason": reason,
            }
        )
        index = exit_index + 1
    return trades, set_aside


def jump(close: np.ndarray, prev: np.ndarray, index: int) -> bool:
    """A close more than 20% from the previous close. Used to set a corporate-action bar aside."""
    if index < 0 or index >= len(close):
        return True
    before = float(prev[index])
    price = float(close[index])
    if not np.isfinite(before) or not np.isfinite(price) or before <= 0 or price <= 0:
        return True
    return abs(price / before - 1.0) > JUMP
