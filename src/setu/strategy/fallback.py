"""Default allocator when no stock candidate is enabled.

The rule was fixed before this run: previous Nifty close above its 200-day average
means hold NIFTYBEES, otherwise hold the liquid ETF. It is not selected by a
search, and the untouched test is not used to change it.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from setu.backtest.metrics import max_drawdown
from setu.strategy.new_ideas import LIQUID_ETF, NIFTY_ETF, nifty_trend_targets
from setu.strategy.signals import _num, _prepare, _previous_map

RULE = (
    "Previous session Nifty close above the 200-day average: hold whole NIFTYBEES units. "
    "Otherwise hold whole LIQUIDBEES units. Switch only when that state changes. "
    "Residual cash that cannot buy one unit stays cash. A mutual-fund liquid SIP can hold "
    "that residual; this study does not invent an SIP return."
)


def index_timing_path(benchmark: pd.DataFrame, cash_yield: pd.Series | None, start: date, end: date, starting_equity: float) -> dict:
    """Index points, no ETF and no costs. Not a holding and not a gate input."""
    bench = _prepare(benchmark)
    previous_of = _previous_map(bench.index)
    equity = float(starting_equity)
    points = []
    invested = 0
    for today in bench.index:
        if today < start or today > end:
            continue
        previous = previous_of.get(today)
        prev_close = None if previous is None else _num(bench.loc[previous], "close")
        dma = None if previous is None else _num(bench.loc[previous], "dma200")
        today_close = _num(bench.loc[today], "close")
        if prev_close and dma and today_close and prev_close > 0 and prev_close > dma:
            equity *= today_close / prev_close
            invested += 1
        elif cash_yield is not None and today in cash_yield.index:
            rate = float(cash_yield.loc[today])
            if rate == rate:
                equity *= 1.0 + rate
        points.append((today, equity))
    series = pd.Series({day: value for day, value in points}, dtype="float64")
    if series.empty:
        return {"sessions": 0}
    return {
        "start": str(series.index[0]),
        "end": str(series.index[-1]),
        "sessions": int(len(series)),
        "sessions_in_the_index": invested,
        "starting_equity": starting_equity,
        "ending_equity": float(series.iloc[-1]),
        "net_return": float(series.iloc[-1] / starting_equity - 1),
        "max_drawdown": max_drawdown(series),
        "costs": 0.0,
        "note": "Nifty price-index points when the previous close is above the 200-day average, otherwise the observed liquid-fund yield, otherwise unchanged cash. No ETF, no costs, no whole-unit constraint.",
    }


def level_return(series: pd.Series, start: date, end: date) -> dict:
    if series is None or len(series) == 0:
        return {"sessions": 0}
    window = series.loc[(series.index >= start) & (series.index <= end)]
    if len(window) < 2 or float(window.iloc[0]) <= 0:
        return {"sessions": int(len(window)), "start": None if window.empty else str(window.index[0]), "end": None if window.empty else str(window.index[-1])}
    return {
        "start": str(window.index[0]),
        "end": str(window.index[-1]),
        "sessions": int(len(window)),
        "start_level": float(window.iloc[0]),
        "end_level": float(window.iloc[-1]),
        "net_return": float(window.iloc[-1] / window.iloc[0] - 1),
        "max_drawdown": max_drawdown(window.astype(float)),
    }


def load_nifty_tri(directory) -> pd.DataFrame:
    frames = []
    for path in sorted(directory.glob("*.json")):
        payload = pd.read_json(path)
        frames.append(payload)
    if not frames:
        return pd.DataFrame(columns=["tri", "ntr"])
    combined = pd.concat(frames, ignore_index=True)
    combined["day"] = pd.to_datetime(combined["Date"], format="%d %b %Y").dt.date
    combined["tri"] = pd.to_numeric(combined["TotalReturnsIndex"], errors="coerce")
    combined["ntr"] = pd.to_numeric(combined["NTR_Value"], errors="coerce")
    combined = combined.dropna(subset=["day", "tri"]).drop_duplicates("day", keep="last").sort_values("day")
    out = combined.set_index("day")[["tri", "ntr"]]
    return out


def load_membership_archives(directory) -> list[dict]:
    rows = []
    for path in sorted(directory.glob("*.csv")):
        stamp = path.stem.rsplit("_", 1)[-1]
        captured = date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:8]))
        frame = pd.read_csv(path)
        symbol_col = next(column for column in frame.columns if column.strip().lower() == "symbol")
        symbols = sorted({str(value).strip().upper() for value in frame[symbol_col] if str(value).strip()})
        kind = "nifty200" if "nifty200" in path.name else "nifty500"
        rows.append({"index": kind, "captured": captured.isoformat(), "symbols": len(symbols), "names": symbols})
    return rows


def targets_for_range(benchmark: pd.DataFrame, start: date, end: date) -> dict[date, list[str]]:
    return nifty_trend_targets(benchmark, start, end)


def fresh_account(benchmark: pd.DataFrame, prices: dict[str, pd.DataFrame], equity: float) -> dict:
    """Units a new account could buy at the last close. The close is not a fill."""
    from setu.backtest.allocator import whole_units

    bench = _prepare(benchmark)
    if bench.empty:
        return {"available": False}
    last = bench.index[-1]
    close = _num(bench.loc[last], "close")
    dma = _num(bench.loc[last], "dma200")
    if close is None or dma is None:
        target = None
    elif close > dma:
        target = NIFTY_ETF
    else:
        target = LIQUID_ETF
    price = _last_close(prices.get(target)) if target else None
    units = whole_units(equity, price if price else 0.0)
    liquid_price = _last_close(prices.get(LIQUID_ETF))
    nifty_price = _last_close(prices.get(NIFTY_ETF))
    return {
        "available": True,
        "asof": str(last),
        "nifty_close": close,
        "dma200": dma,
        "above_dma200": None if close is None or dma is None else close > dma,
        "target": target,
        "target_last_close": price,
        "starting_equity": equity,
        "quantity": units["quantity"],
        "residual_cash": units["residual_cash"],
        "niftybees_last_close": nifty_price,
        "liquidbees_last_close": liquid_price,
        "liquidbees_units_this_equity_could_buy": whole_units(equity, liquid_price or 0.0)["quantity"],
        "price_is": "last close, indicative, not a simulated fill",
    }


def _last_close(frame: pd.DataFrame | None) -> float | None:
    if frame is None or frame.empty or "close" not in frame.columns:
        return None
    close = frame["close"].astype(float).dropna()
    if close.empty:
        return None
    return float(close.iloc[-1])
