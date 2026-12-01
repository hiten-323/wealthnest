"""Direct-plan mutual fund account.

Units are fractional. NAV is the AMFI net asset value, which is already net of
the scheme expense ratio. Purchases on or after 1 July 2020 pay the statutory
stamp duty. There is no DP charge and no STT in this book. A signal dated D
deals at the next published NAV after D. A switch sells at that NAV and buys
the other fund at the following published NAV.
"""

from __future__ import annotations

import math
from datetime import date

import pandas as pd

from setu.backtest.metrics import max_drawdown


def run_mutual_fund(
    index_nav: pd.Series,
    liquid_nav: pd.Series,
    signals: dict[date, str],
    contributions: list[tuple[date, float]],
    stamp_from: date,
    stamp_rate: float,
    index_exit_load: list[tuple[int, float]] | None = None,
    liquid_exit_load: list[tuple[int, float]] | None = None,
) -> dict:
    index_nav = _clean(index_nav)
    liquid_nav = _clean(liquid_nav)
    if index_nav.empty or liquid_nav.empty:
        return {"sessions": 0}
    days = sorted(set(index_nav.index) | set(liquid_nav.index) | set(signals) | {day for day, _ in contributions})
    contrib = {}
    for day, amount in contributions:
        contrib[day] = contrib.get(day, 0.0) + float(amount)
    lots = {"index": [], "liquid": []}
    units = {"index": 0.0, "liquid": 0.0}
    cash = 0.0
    pending_sell: list[tuple[date, str]] = []
    pending_buy: list[tuple[date, str, float]] = []
    held = None
    desired = None
    contributed = 0.0
    costs = 0.0
    switches = 0
    wealth = []
    tw_equity = 1.0
    tw_points = []
    last_signal = "liquid"

    def nav_on(fund, day):
        series = index_nav if fund == "index" else liquid_nav
        if day not in series.index:
            return None
        value = float(series.loc[day])
        return value if math.isfinite(value) and value > 0 else None

    def next_nav_day(fund, after: date) -> date | None:
        series = index_nav if fund == "index" else liquid_nav
        later = [day for day in series.index if day > after]
        return later[0] if later else None

    for today in days:
        market_before = _mark(cash, units, today, index_nav, liquid_nav, before=True)
        added = contrib.get(today, 0.0)
        if added:
            cash += added
            contributed += added
            target = signals.get(today, last_signal)
            deal = next_nav_day(target, today)
            if deal is not None:
                pending_buy.append((deal, target, added))
        # Sells before buys so switch proceeds can fund the later buy, which is scheduled on a later day.
        still_sell = []
        for due, fund in pending_sell:
            if due != today:
                still_sell.append((due, fund))
                continue
            price = nav_on(fund, today)
            if price is None or units[fund] <= 0:
                continue
            proceeds, load = _sell_lots(lots[fund], units[fund], price, today, index_exit_load if fund == "index" else liquid_exit_load)
            units[fund] = 0.0
            lots[fund] = []
            cash += proceeds
            costs += load
            held = None if units["index"] == 0 and units["liquid"] == 0 else held
        pending_sell = still_sell
        still_buy = []
        due_orders = []
        for due, fund, amount in pending_buy:
            if due != today:
                still_buy.append((due, fund, amount))
            else:
                due_orders.append((due, fund, amount))
        # Cash reserved for a later NAV stays in cash. A same-day switch cannot spend it.
        reserved = sum(amount for _, _, amount in still_buy if math.isfinite(amount))
        finite_due = [order for order in due_orders if math.isfinite(order[2])]
        infinite_due = [order for order in due_orders if not math.isfinite(order[2])]
        for _, fund, amount in finite_due + infinite_due:
            price = nav_on(fund, today)
            ceiling = cash if math.isfinite(amount) else max(cash - reserved, 0.0)
            spend = min(amount, ceiling) if math.isfinite(amount) else ceiling
            if price is None or spend <= 0:
                continue
            duty = spend * stamp_rate if today >= stamp_from else 0.0
            duty = min(duty, spend)
            bought = (spend - duty) / price
            units[fund] += bought
            lots[fund].append((today, bought))
            cash -= spend
            costs += duty
            held = fund
        pending_buy = still_buy
        market_after = _mark(cash, units, today, index_nav, liquid_nav)
        if market_before > 0:
            tw_equity *= max(market_after - added, 0.0) / market_before
        if nav_on("index", today) or nav_on("liquid", today):
            wealth.append((today, market_after))
            tw_points.append((today, tw_equity))
        signal = signals.get(today)
        if signal is not None:
            last_signal = signal
            if signal != desired:
                desired = signal
                if held is not None and units.get(held, 0.0) > 0 and held != signal:
                    sell_day = next_nav_day(held, today)
                    if sell_day is not None:
                        pending_sell.append((sell_day, held))
                        buy_day = next_nav_day(signal, sell_day)
                        if buy_day is not None:
                            pending_buy.append((buy_day, signal, math.inf))
                            switches += 1
                elif held != signal:
                    reserved_cash = sum(amount for _, _, amount in pending_buy if math.isfinite(amount))
                    free = cash - reserved_cash
                    if free > 1e-9:
                        buy_day = next_nav_day(signal, today)
                        if buy_day is not None:
                            pending_buy.append((buy_day, signal, free))

    if not wealth:
        return {"sessions": 0}
    path = pd.Series({day: value for day, value in wealth}, dtype="float64")
    tw = pd.Series({day: value for day, value in tw_points}, dtype="float64")
    ending = float(path.iloc[-1])
    return {
        "start": str(path.index[0]),
        "end": str(path.index[-1]),
        "sessions": int(len(path)),
        "contributed": contributed,
        "ending_value": ending,
        "profit": ending - contributed,
        "max_drawdown_of_wealth": max_drawdown(path),
        "time_weighted_return": float(tw.iloc[-1] - 1.0) if len(tw) else None,
        "time_weighted_max_drawdown": max_drawdown(tw) if len(tw) else None,
        "costs": costs,
        "switches": switches,
        "held": held,
        "index_units": units["index"],
        "liquid_units": units["liquid"],
        "residual_cash": cash,
        "index_nav": None if held != "index" else nav_on("index", path.index[-1]),
        "liquid_nav": None if path.index[-1] not in liquid_nav.index else float(liquid_nav.loc[path.index[-1]]),
    }


def _clean(series: pd.Series) -> pd.Series:
    if series is None or len(series) == 0:
        return pd.Series(dtype="float64")
    out = series.astype(float).copy()
    out.index = [value if isinstance(value, date) and not hasattr(value, "hour") else value.date() for value in out.index]
    out = out[out > 0]
    return out[~pd.Index(out.index).duplicated(keep="last")].sort_index()


def _mark(cash, units, today, index_nav, liquid_nav, before: bool = False) -> float:
    value = cash
    for fund, series in (("index", index_nav), ("liquid", liquid_nav)):
        if units[fund] <= 0:
            continue
        price = series.loc[series.index < today] if before else series.loc[:today]
        if len(price):
            value += units[fund] * float(price.iloc[-1])
    return value


def _sell_lots(lots, unit_count, price, today, schedule) -> tuple[float, float]:
    load = 0.0
    remaining = unit_count
    for bought_on, lot_units in lots:
        take = min(remaining, lot_units)
        if take <= 0:
            continue
        rate = _load_rate(schedule or [], (today - bought_on).days)
        gross = take * price
        load += gross * rate
        remaining -= take
    proceeds = unit_count * price - load
    return max(proceeds, 0.0), load


def _load_rate(schedule: list[tuple[int, float]], held_days: int) -> float:
    for limit, rate in schedule:
        if held_days <= limit:
            return rate
    return 0.0
