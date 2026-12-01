"""One new trial: buy the next open after a close near that day's high, sell the close.

2016–2021 is the gate. 2022 onward is a holdout. The rule is not enabled here.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections import defaultdict, deque
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise, walk_forward
from setu.data.bhav_history import cache_path, iter_weekdays
from setu.jobs.acquire import cache_dir
from setu.jobs.dip_study import _UDIFF_START, dip_trial_count
from setu.jobs.downside_study import _cash_yield
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.close_near_high import CLOSE_NEAR_HIGH
from setu.strategy.costs import CostSchedule, intraday_schedule, trade_costs
from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER
from setu.strategy.variants import round_trip_pnl
from setu.timeutil import now_ist

_CAPITALS = (500.0, 25_000.0, float(GATE_CAPITAL))


def close_near_high_trial_count() -> int:
    prior = dip_trial_count()
    if prior != 777:
        raise RuntimeError(f"close-near-high prior trial count drifted: {prior}")
    return prior + 1


def run_close_near_high() -> dict:
    trials = close_near_high_trial_count()
    schedule = intraday_schedule()
    books = {capital: _Book(capital) for capital in _CAPITALS}
    sessions = _stream(books, schedule)
    validation_days = [day for day in sessions if VALIDATION_START <= day <= VALIDATION_END]
    cash = _cash_yield(validation_days)
    gate_book = books[float(GATE_CAPITAL)]
    equity = _equity(gate_book, validation_days, cash)
    trades = [trade for trade in gate_book.trades if VALIDATION_START <= trade.entry_date <= VALIDATION_END]
    metrics = summarise(equity, equity, trades, gate_book.notional, gate_book.costs, gate_book.slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    folded = walk_forward(equity, equity, trades) if len(equity) else []
    gate = evaluate_candidate(equity, metrics, folded, cash, trials)
    holdout = [trade for trade in gate_book.trades if trade.entry_date >= TEST_START]
    payload = {
        "generated_at": now_ist().isoformat(),
        "id": "close_near_high_next_open",
        "threshold": CLOSE_NEAR_HIGH,
        "trials": trials,
        "prior_trials": trials - 1,
        "new_trials": 1,
        "gate_relaxed": False,
        "orders_sent": False,
        "enabled": [ "close_near_high_next_open" ] if gate["pass"] else [],
        "pass": bool(gate["pass"]),
        "reasons": list(gate.get("reasons") or []),
        "trades": int(metrics.get("trades") or 0),
        "hit_rate": metrics.get("win_rate"),
        "profit_factor": metrics.get("profit_factor"),
        "avg_trade_pnl": metrics.get("avg_trade_pnl"),
        "avg_trade_pct": _avg_pct(trades),
        "net_return": metrics.get("net_return"),
        "max_drawdown": metrics.get("max_drawdown"),
        "walk_forward_windows": gate.get("walk_forward_windows"),
        "walk_forward_positive_fraction": gate.get("walk_forward_positive_fraction"),
        "deflated_sharpe_probability": gate.get("deflated_sharpe_probability"),
        "cost_model": schedule.name,
        "holdout": {
            "trades": len(holdout),
            "hit_rate": None if not holdout else sum(1 for trade in holdout if trade.pnl > 0) / len(holdout),
            "avg_trade_pnl": None if not holdout else float(sum(trade.pnl for trade in holdout) / len(holdout)),
            "profit_factor": _factor(holdout),
            "pass": False,
        },
        "tickets": {
            str(int(capital)): {
                "trades": len(books[capital].trades_validation),
                "avg_trade_pnl": _avg(books[capital].trades_validation),
                "hit_rate": None if not books[capital].trades_validation else sum(1 for trade in books[capital].trades_validation if trade.pnl > 0) / len(books[capital].trades_validation),
            }
            for capital in (500.0, 25_000.0)
        },
        "note": (
            "The signal is a close at least 95% of that bar's high, known at the close. "
            "The buy is the next open and the sell is that session's close. "
            "One liquid EQ name per day, the highest signal-day turnover. "
            "Costs are the intraday square-off schedule. This is one new trial on top of 777."
        ),
    }
    root = artifact_dir()
    (root / "strategy_gate_close_near_high.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    print(f"close_near_high pass {payload['pass']} trades {payload['trades']} avg {payload['avg_trade_pnl']}", flush=True)
    return payload


class _Book:
    def __init__(self, capital: float):
        self.capital = float(capital)
        self.cash = float(capital)
        self.trades: list[ClosedTrade] = []
        self.trades_validation: list[ClosedTrade] = []
        self.notional = 0.0
        self.costs = 0.0
        self.slippage = 0.0
        self.points: list[tuple[date, float]] = []


def _stream(books: dict[float, _Book], schedule: CostSchedule) -> list[date]:
    from setu.strategy.costs import execution_drag_rate

    drag = execution_drag_rate(schedule)
    memory: dict[str, deque] = defaultdict(lambda: deque(maxlen=20))
    pending: list[tuple[str, float]] = []
    sessions: list[date] = []
    for day in iter_weekdays(date(2014, 7, 1), date(2026, 11, 17)):
        path, kind = _locate(day)
        if path is None:
            continue
        sessions.append(day)
        bars = _read(path, kind)
        if pending:
            _enter(day, pending, bars, books, schedule, drag)
        pending = []
        for symbol, bar in bars.items():
            if bar["turnover"] is None or bar["turnover"] <= 0:
                continue
            memory[symbol].append(bar["turnover"])
            if not _signal(bar, memory[symbol]):
                continue
            pending.append((symbol, bar["turnover"]))
        if len(sessions) % 400 == 0:
            print(f"near-high {day.isoformat()}", flush=True)
    return sessions


def _signal(bar: dict, turnovers: deque) -> bool:
    high = bar["high"]
    close = bar["close"]
    prev = bar["prev"]
    if high is None or close is None or prev is None or high <= 0 or close <= 0 or prev <= 0:
        return False
    if close / high < CLOSE_NEAR_HIGH:
        return False
    jump = abs(close / prev - 1.0)
    span = (bar["high"] - bar["low"]) / prev if bar["low"] is not None else 1.0
    if jump > 0.20 or span > 0.10:
        return False
    if len(turnovers) < 20:
        return False
    window = list(turnovers)
    if not all(value and value > 0 for value in window):
        return False
    return float(np.median(window)) >= MIN_MEDIAN_TURNOVER


def _enter(day, pending, bars, books, schedule, drag):
    choices = []
    for symbol, turnover in pending:
        bar = bars.get(symbol)
        if bar is None or bar["open"] is None or bar["close"] is None or bar["prev"] is None:
            continue
        if bar["open"] <= 0 or bar["close"] <= 0 or bar["prev"] <= 0:
            continue
        if abs(bar["open"] / bar["prev"] - 1.0) > 0.20:
            continue
        choices.append((turnover, symbol, bar))
    if not choices:
        for book in books.values():
            if _in_book(day, book.capital):
                _mark(book, day, None)
        return
    _turnover, symbol, bar = max(choices)
    for capital, book in books.items():
        if not _in_book(day, capital):
            continue
        qty, _buy_costs, buy_px = _qty(bar["open"], book.cash, schedule, drag)
        trade = None
        if qty >= 1:
            result = round_trip_pnl(bar["open"], bar["close"], qty, schedule)
            book.cash += result["pnl"]
            book.notional += result["buy_px"] * qty
            book.costs += result["costs"]
            book.slippage += result["slippage"]
            pct = result["pnl"] / (result["buy_px"] * qty)
            trade = ClosedTrade(
                symbol=symbol,
                qty=qty,
                entry_date=day,
                exit_date=day,
                entry_price=result["buy_px"],
                exit_price=result["sell_px"],
                pnl=result["pnl"],
                costs=result["costs"],
                slippage=result["slippage"],
                event_type="close_near_high_next_open",
                regime=f"{pct:.8f}",
                holding_sessions=0,
            )
            book.trades.append(trade)
            if VALIDATION_START <= day <= VALIDATION_END:
                book.trades_validation.append(trade)
        _mark(book, day, trade)


def _in_book(day: date, capital: float) -> bool:
    if capital == float(GATE_CAPITAL):
        return True
    return VALIDATION_START <= day <= VALIDATION_END or day >= TEST_START


def _mark(book: _Book, day: date, trade) -> None:
    if not (VALIDATION_START <= day <= VALIDATION_END):
        return
    book.points.append((day, book.cash))


def _qty(raw_entry, cash_amount, schedule, drag):
    buy_px = raw_entry * (1.0 + drag)
    qty = int(cash_amount // buy_px) if buy_px > 0 else 0
    buy_costs = 0.0
    while qty >= 1:
        buy_costs = trade_costs("BUY", buy_px * qty, "NSE", schedule).total
        if buy_px * qty + buy_costs <= cash_amount + 1e-6:
            break
        qty -= 1
    if qty < 1:
        return 0, 0.0, buy_px
    return qty, buy_costs, buy_px


def _equity(book: _Book, days: list[date], cash: pd.Series) -> pd.Series:
    """Replay validation cash with the liquid yield, using the stored trade pnl on trade days."""
    by_day = {trade.entry_date: trade for trade in book.trades_validation}
    amount = float(GATE_CAPITAL)
    points = []
    for day in days:
        rate = cash.get(day, np.nan) if len(cash) else np.nan
        if np.isfinite(rate):
            amount *= 1.0 + float(rate)
        trade = by_day.get(day)
        if trade is not None:
            amount += trade.pnl
        points.append((day, amount))
    return pd.Series({day: value for day, value in points}, dtype="float64")


def _locate(day: date):
    bhav_root = cache_dir() / "nse_bhav_cm"
    udiff_root = cache_dir() / "nse_udiff_cm"
    hist = cache_path(bhav_root, day)
    udiff = udiff_root / f"{day.year}" / f"BhavCopy_NSE_CM_0_0_0_{day.strftime('%Y%m%d')}_F_0000.csv.zip"
    if day < _UDIFF_START and hist.exists() and hist.stat().st_size > 0:
        return hist, "hist"
    if udiff.exists() and udiff.stat().st_size > 200:
        return udiff, "udiff"
    if hist.exists() and hist.stat().st_size > 0:
        return hist, "hist"
    return None, None


def _read(path, kind: str) -> dict[str, dict]:
    with zipfile.ZipFile(path) as archive:
        text = archive.read(archive.namelist()[0]).decode("utf-8", "replace")
    reader = csv.DictReader(io.StringIO(text))
    out = {}
    for raw in reader:
        item = {str(key).strip(): str(value or "").strip() for key, value in raw.items() if key}
        if kind == "hist":
            if item.get("SERIES") != "EQ":
                continue
            symbol = item.get("SYMBOL", "").upper()
            values = [_float(item.get(name)) for name in ("OPEN", "HIGH", "LOW", "CLOSE", "PREVCLOSE", "TOTTRDVAL")]
        else:
            if item.get("FinInstrmTp") not in {"", "STK"} or item.get("SctySrs") not in {"", "EQ"}:
                continue
            symbol = item.get("TckrSymb", "").upper()
            values = [_float(item.get(name)) for name in ("OpnPric", "HghPric", "LwPric", "ClsPric", "PrvsClsgPric", "TtlTrfVal")]
        if not symbol or values[3] is None or values[3] <= 0:
            continue
        out[symbol] = {
            "open": values[0] or values[3],
            "high": values[1] or values[3],
            "low": values[2] or values[3],
            "close": values[3],
            "prev": values[4],
            "turnover": values[5],
        }
    return out


def _float(text: str | None) -> float | None:
    cleaned = str(text or "").replace(",", "").strip()
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if not np.isfinite(value) or value < 0:
        return None
    return value


def _avg(trades) -> float | None:
    if not trades:
        return None
    return float(sum(trade.pnl for trade in trades) / len(trades))


def _avg_pct(trades) -> float | None:
    if not trades:
        return None
    values = [float(trade.regime) for trade in trades]
    return float(sum(values) / len(values))


def _factor(trades) -> float | None:
    wins = sum(trade.pnl for trade in trades if trade.pnl > 0)
    losses = abs(sum(trade.pnl for trade in trades if trade.pnl <= 0))
    if not trades or losses == 0:
        return None
    return wins / losses


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    raise TypeError(type(value).__name__)


if __name__ == "__main__":
    run_close_near_high()
