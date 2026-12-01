"""Notional sleeve book for index total-return series.

This is not the preservation book. A sleeve is held until the monthly target
changes. Switching pays the equity-delivery schedule on the notional, including
the DP assumption on a sale of a risk sleeve. The liquid sleeve is the cash
yield, not an ETF purchase.
"""

from __future__ import annotations

import math
from datetime import date

import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise
from setu.strategy.costs import CostSchedule, trade_costs

LIQUID = "LIQUID"


def run_sleeve_book(
    levels: dict[str, pd.Series],
    liquid_yield: pd.Series | None,
    targets: dict[date, str],
    sessions: list[date],
    start: date,
    end: date,
    starting_equity: float,
    costs: CostSchedule | None = None,
    strategy_id: str = "sleeve",
):
    from setu.backtest.book import BookRun

    costs = costs or CostSchedule()
    returns = {name: _returns(series) for name, series in levels.items()}
    liquid = _yield(liquid_yield)
    days = [day for day in sessions if start <= day <= end]
    notes = [
        f"Candidate id {strategy_id}.",
        "The target was chosen from data available on the previous session.",
        "A risk sleeve is marked with its level return. The liquid sleeve earns the observed ex-date yield and nothing on other days.",
        f"A switch pays {costs.name} on the notional. Selling a risk sleeve includes the ₹15.93 DP assumption. Moving into the liquid yield does not buy an ETF.",
        "A missing level does not zero the book. That session earns no return for that sleeve.",
    ]
    if len(days) < 2:
        empty = pd.Series(dtype="float64")
        return BookRun(empty, empty, [], summarise(empty, empty, [], 0.0, 0.0, 0.0, 0.0), {}, notes)

    equity = float(starting_equity)
    held = LIQUID
    entry_date: date | None = None
    entry_basis = equity
    entry_costs = 0.0
    closed: list[ClosedTrade] = []
    points = []
    total_costs = 0.0
    total_notional = 0.0

    for today in days:
        chosen = targets.get(today) or LIQUID
        if chosen not in returns and chosen != LIQUID:
            chosen = LIQUID
        if chosen != held:
            if held != LIQUID:
                paid = trade_costs("SELL", equity, "NSE", costs).total
                paid = min(paid, equity)
                equity -= paid
                total_costs += paid
                total_notional += equity + paid
                pnl = equity - entry_basis
                closed.append(
                    ClosedTrade(
                        symbol=held,
                        qty=1,
                        entry_date=entry_date or today,
                        exit_date=today,
                        entry_price=entry_basis,
                        exit_price=equity,
                        pnl=pnl,
                        costs=entry_costs + paid,
                        slippage=0.0,
                        event_type="target_change",
                        regime="",
                        holding_sessions=_sessions_between(days, entry_date, today),
                    )
                )
                held = LIQUID
                entry_date = None
                entry_costs = 0.0
            if chosen != LIQUID and equity > 0:
                basis = equity
                paid = trade_costs("BUY", equity, "NSE", costs).total
                paid = min(paid, equity)
                equity -= paid
                total_costs += paid
                total_notional += basis
                held = chosen
                entry_date = today
                entry_basis = basis
                entry_costs = paid
        if equity > 0:
            if held == LIQUID:
                rate = liquid.get(today)
                if rate is not None and math.isfinite(float(rate)):
                    equity *= 1.0 + float(rate)
            else:
                rate = returns[held].get(today)
                if rate is not None and math.isfinite(float(rate)):
                    equity *= 1.0 + float(rate)
        if equity < 0:
            equity = 0.0
        points.append((today, equity))

    series = pd.Series({day: value for day, value in points}, dtype="float64")
    bench = levels.get("NIFTY50_TRI")
    benchmark = series * 0.0
    if bench is not None and len(bench):
        benchmark = bench.reindex(series.index).ffill()
    metrics = summarise(series, benchmark if len(benchmark) else series, closed, total_notional, total_costs, 0.0, 0.0)
    metrics["avg_trade_pnl"] = None if not closed else float(sum(trade.pnl for trade in closed) / len(closed))
    metrics["starting_equity"] = starting_equity
    metrics["open_symbol"] = None if held == LIQUID else held
    metrics["open_qty"] = 0 if held == LIQUID else 1
    metrics["residual_cash"] = equity if held == LIQUID else 0.0
    return BookRun(series, benchmark if len(benchmark) else series, closed, metrics, {}, notes)


def _returns(series: pd.Series) -> dict[date, float]:
    if series is None or len(series) < 2:
        return {}
    level = series.astype(float).sort_index()
    out = {}
    previous = None
    for day, value in level.items():
        key = day if isinstance(day, date) and not hasattr(day, "hour") else day.date()
        if previous is not None and previous > 0 and value == value and value > 0:
            out[key] = float(value) / previous - 1.0
        if value == value and value > 0:
            previous = float(value)
    return out


def _yield(series) -> dict[date, float]:
    if series is None or len(series) == 0:
        return {}
    out = {}
    for day, value in series.items():
        key = day if isinstance(day, date) and not hasattr(day, "hour") else day.date()
        if value == value:
            out[key] = float(value)
    return out


def _sessions_between(days: list[date], start: date | None, end: date) -> int:
    if start is None:
        return 0
    count = sum(1 for day in days if start <= day <= end)
    return max(count - 1, 0)
