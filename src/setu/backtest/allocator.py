"""Whole-unit allocation between one instrument and cash.

This is not the preservation book. It does not use the 15-session exit, the
50-day exit, or the 0.25% risk sizer. It holds the first affordable instrument
in the day's list, trades only when that instrument changes, and leaves the
residual in cash. The cost schedule is the equity-delivery schedule already in
the repo, which is harsher than an ETF-specific STT.
"""

from __future__ import annotations

import math
from datetime import date

import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise
from setu.strategy.costs import CostSchedule, execution_drag_rate, trade_costs, variable_cost_rate


def run_allocation_book(
    prices: dict[str, pd.DataFrame],
    benchmark: pd.DataFrame,
    targets: dict[date, list[str]],
    cash_yield: pd.Series | None,
    dividends: dict[str, pd.Series] | None,
    start: date,
    end: date,
    starting_equity: float,
    costs: CostSchedule | None = None,
    strategy_id: str = "allocation",
):
    from setu.backtest.book import BookRun

    costs = costs or CostSchedule()
    frames = {symbol: _dates(frame) for symbol, frame in prices.items() if frame is not None and not frame.empty}
    bench = _dates(benchmark)
    sessions = [day for day in bench.index if start <= day <= end]
    notes = [
        "Fills are simulated at the open. The target was chosen from the previous session.",
        "A position is sold only when the target instrument changes. Whole units only.",
        "Buying power is cash plus what a sale of the current holding would raise today. Residual cash below the price of one more unit does not close a holding that is still the target.",
        "If none of the listed targets has a bar today, the current holding is carried and marked at its previous close. Cash is not left below zero.",
        f"Costs use {costs.name}. That is the equity-delivery schedule, including 0.1% STT on each side and the ₹15.93 DP assumption on a sell. It is harsher than a typical ETF STT.",
        "Residual cash that cannot buy one unit earns the liquid-fund ex-date yield when that yield was observed. It is a model, not a LIQUIDBEES unit.",
        "A dividend paid by the held instrument is credited in cash on the ex-date. It is not also applied to the units as a price drop.",
        f"Candidate id {strategy_id}.",
    ]
    empty = pd.Series(dtype="float64")
    if len(sessions) < 2:
        return BookRun(empty, empty, [], summarise(empty, empty, [], 0.0, 0.0, 0.0, 0.0), {}, notes)

    drag = execution_drag_rate(costs)
    buy_rate = variable_cost_rate("BUY", "NSE", costs)
    cash = float(starting_equity)
    held: str | None = None
    qty = 0
    entry_fill = 0.0
    entry_costs = 0.0
    entry_slip = 0.0
    entry_date: date | None = None
    closed: list[ClosedTrade] = []
    equity_points = []
    bench_points = []
    exposure_samples = []
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    skips: dict[str, int] = {}
    last_close: dict[str, float] = {}
    yield_rate = _yield(cash_yield)
    dividend_amounts = {symbol: _yield(series) for symbol, series in (dividends or {}).items()}

    for today in sessions:
        dividend = 0.0 if held is None else dividend_amounts.get(held, pd.Series(dtype="float64")).get(today, 0.0)
        if held is not None and dividend and math.isfinite(float(dividend)):
            cash += qty * float(dividend)
        rate = yield_rate.get(today)
        if rate is not None and cash > 0 and math.isfinite(float(rate)):
            cash += cash * float(rate)
        preference = targets.get(today) or []
        sale_delta = None if held is None or qty < 1 else _sale_delta(held, qty, frames, today, costs, drag)
        buying_power = cash if sale_delta is None else cash + sale_delta
        chosen, status = _resolve(preference, frames, today, buying_power, drag, buy_rate, held, qty)
        if status == "no_bar":
            skips["carried_missing_bar"] = skips.get("carried_missing_bar", 0) + 1
        elif chosen != held and held is not None and qty and sale_delta is None:
            skips["carried_cannot_sell"] = skips.get("carried_cannot_sell", 0) + 1
        elif chosen != held:
            if held is not None and qty:
                report = _sell(held, qty, frames, today, cash, costs, drag)
                if report is None:
                    skips["sell_missing_open"] = skips.get("sell_missing_open", 0) + 1
                else:
                    cash = report["cash"]
                    total_costs += report["costs"]
                    total_slippage += report["slippage"]
                    total_notional += report["notional"]
                    closed.append(
                        ClosedTrade(
                            symbol=held,
                            qty=qty,
                            entry_date=entry_date or today,
                            exit_date=today,
                            entry_price=entry_fill,
                            exit_price=report["fill"],
                            pnl=report["proceeds"] - (entry_fill * qty + entry_costs),
                            costs=entry_costs + report["costs"],
                            slippage=entry_slip + report["slippage"],
                            event_type="target_change",
                            regime="",
                            holding_sessions=_hold_sessions(bench.index, entry_date, today),
                        )
                    )
                    held, qty = None, 0
            if chosen is not None:
                report = _buy(chosen, frames, today, cash, costs, drag, buy_rate)
                if report is None or report["qty"] < 1:
                    skips["unaffordable"] = skips.get("unaffordable", 0) + 1
                else:
                    cash = report["cash"]
                    total_costs += report["costs"]
                    total_slippage += report["slippage"]
                    total_notional += report["notional"]
                    held = chosen
                    qty = report["qty"]
                    entry_fill = report["fill"]
                    entry_costs = report["costs"]
                    entry_slip = report["slippage"]
                    entry_date = today
        if cash < 0:
            cash = 0.0
            skips["cash_floored"] = skips.get("cash_floored", 0) + 1
        mark = cash
        if held is not None:
            price = _marked_close(frames, held, today, last_close)
            if price is not None:
                mark += qty * price
        equity_points.append((today, mark))
        bench_points.append((today, float(bench.loc[today, "close"])))
        exposure_samples.append(0.0 if mark <= 0 else (mark - cash) / mark)

    equity = pd.Series({day: value for day, value in equity_points}, dtype="float64")
    bench_series = pd.Series({day: value for day, value in bench_points}, dtype="float64")
    exposure = float(sum(exposure_samples) / len(exposure_samples)) if exposure_samples else 0.0
    metrics = summarise(equity, bench_series, closed, total_notional, total_costs, total_slippage, exposure)
    metrics["avg_trade_pnl"] = None if not closed else float(sum(trade.pnl for trade in closed) / len(closed))
    metrics["starting_equity"] = starting_equity
    metrics["open_symbol"] = held
    metrics["open_qty"] = qty
    metrics["residual_cash"] = cash
    return BookRun(equity, bench_series, closed, metrics, skips, notes)


def whole_units(cash: float, price: float, costs: CostSchedule | None = None) -> dict:
    """How many units `cash` can buy at `price`, and what is left over."""
    costs = costs or CostSchedule()
    if price is None or price <= 0 or cash <= 0:
        return {"quantity": 0, "residual_cash": cash, "deployed": 0.0}
    drag = execution_drag_rate(costs)
    rate = variable_cost_rate("BUY", "NSE", costs)
    fill = price * (1 + drag)
    unit = fill * (1 + rate)
    qty = int(cash // unit)
    deployed = qty * unit
    return {"quantity": qty, "fill": fill, "residual_cash": cash - deployed, "deployed": deployed}


def _resolve(preference, frames, today, buying_power, drag, buy_rate, held, qty) -> tuple[str | None, str]:
    """First listed name one unit of buying power can buy.

    A name already held is kept when it is the first listed name with a bar,
    even if the residual cash cannot buy another unit. `no_bar` means nothing
    in the list printed today, so the caller carries the current holding.
    """
    if not preference:
        return None, "cash"
    saw_bar = False
    for symbol in preference:
        open_ = _open(frames, symbol, today)
        if open_ is None:
            continue
        saw_bar = True
        if symbol == held and qty >= 1:
            return symbol, "chosen"
        unit = open_ * (1 + drag) * (1 + buy_rate)
        if buying_power >= unit:
            return symbol, "chosen"
    if not saw_bar:
        return None, "no_bar"
    return None, "unaffordable"


def _marked_close(frames, symbol, today, last_close: dict[str, float]) -> float | None:
    frame = frames.get(symbol)
    if frame is not None and today in frame.index:
        close = float(frame.loc[today, "close"])
        if math.isfinite(close) and close > 0:
            last_close[symbol] = close
    price = last_close.get(symbol)
    return price if price is not None and price > 0 else None


def _open(frames, symbol, today) -> float | None:
    frame = frames.get(symbol)
    if frame is None or today not in frame.index:
        return None
    open_ = float(frame.loc[today, "open"])
    if not math.isfinite(open_) or open_ <= 0:
        return None
    return open_


def _buy(symbol, frames, today, cash, costs, drag, buy_rate) -> dict | None:
    open_ = float(frames[symbol].loc[today, "open"])
    fill = open_ * (1 + drag)
    unit = fill * (1 + buy_rate)
    qty = int(cash // unit)
    if qty < 1:
        return None
    notional = fill * qty
    paid = trade_costs("BUY", notional, "NSE", costs).total
    while qty > 0 and notional + paid > cash + 1e-6:
        qty -= 1
        notional = fill * qty
        paid = trade_costs("BUY", notional, "NSE", costs).total if qty else 0.0
    if qty < 1:
        return None
    return {
        "qty": qty,
        "fill": fill,
        "cash": cash - notional - paid,
        "costs": paid,
        "slippage": (fill - open_) * qty,
        "notional": notional,
    }


def _sell(symbol, qty, frames, today, cash, costs, drag) -> dict | None:
    delta = _sale_delta(symbol, qty, frames, today, costs, drag)
    if delta is None:
        return None
    open_ = _open(frames, symbol, today)
    fill = open_ * (1 - drag)
    notional = fill * qty
    paid = trade_costs("SELL", notional, "NSE", costs).total
    return {
        "fill": fill,
        "proceeds": delta,
        "cash": cash + delta,
        "costs": paid,
        "slippage": (open_ - fill) * qty,
        "notional": notional,
    }


def _sale_delta(symbol, qty, frames, today, costs, drag) -> float | None:
    open_ = _open(frames, symbol, today)
    if open_ is None:
        return None
    fill = open_ * (1 - drag)
    notional = fill * qty
    paid = trade_costs("SELL", notional, "NSE", costs).total
    return notional - paid


def _dates(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out.index = [value if isinstance(value, date) and not hasattr(value, "hour") else value.date() for value in out.index]
    out = out[~pd.Index(out.index).duplicated(keep="last")]
    return out.sort_index()


def _yield(series) -> pd.Series:
    if series is None or len(series) == 0:
        return pd.Series(dtype="float64")
    out = series.copy()
    out.index = [value if isinstance(value, date) and not hasattr(value, "hour") else value.date() for value in out.index]
    return out.groupby(level=0).sum()


def _hold_sessions(index, start: date | None, end: date) -> int:
    if start is None:
        return 0
    days = [day for day in index if start <= day <= end]
    return max(len(days) - 1, 0)
