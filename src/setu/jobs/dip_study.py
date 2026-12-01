"""Gate the pre-declared dip rules. 2022 is a holdout, not a pass.

Each entry times each exit, at ₹500 and at ₹25,000, is one trial. A sleeve
for one stock is a split of that trial. The pass is the three-name pool.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise, walk_forward
from setu.data.bhav_history import cache_path, iter_weekdays
from setu.jobs.acquire import cache_dir
from setu.jobs.downside_study import _cash_yield
from setu.jobs.premove_study import premove_trial_count
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.costs import CostSchedule, trade_costs
from setu.strategy.dips import (
    CAPITALS,
    ENTRIES,
    EXITS,
    SYMBOLS,
    plan_trades,
    signals,
    stcg_tax,
)
from setu.strategy.dips import rule_ids as dip_rules
from setu.strategy.variants import round_trip_pnl
from setu.timeutil import now_ist

_FIELDS = ("open", "high", "low", "close", "prev", "turnover")
_UDIFF_START = date(2024, 7, 8)


def dip_trial_count() -> int:
    prior = premove_trial_count(True)
    if prior != 737:
        raise RuntimeError(f"dip prior trial count drifted: {prior}")
    return prior + len(dip_rules()) * len(CAPITALS)


def run_dips() -> dict:
    sessions, frames = _panel()
    if not sessions or sessions[0] >= VALIDATION_START:
        raise RuntimeError("dip warmup is not on disk")
    if sessions[-1] < TEST_START:
        raise RuntimeError("dip holdout is not on disk")
    cash = _cash_yield(sessions)
    holdout_cash = _yield_through(sessions)
    trials = dip_trial_count()
    schedule = CostSchedule()
    prepared = {}
    for symbol in SYMBOLS:
        frame = frames[symbol]
        prepared[symbol] = {
            "signals": signals(frame["close"], frame["high"], frame["low"]),
            "plans": {},
        }
        for exit_name in EXITS:
            for entry_name in ENTRIES:
                planned, set_aside = plan_trades(
                    prepared[symbol]["signals"][entry_name],
                    frame["open"],
                    frame["high"],
                    frame["low"],
                    frame["close"],
                    frame["prev"],
                    frame["turnover"],
                    exit_name,
                )
                prepared[symbol]["plans"][(entry_name, exit_name)] = (planned, set_aside)
    rows = []
    break_evens = {}
    for entry_name in ENTRIES:
        for exit_name in EXITS:
            identity = f"{entry_name}_{exit_name}"
            raw = {symbol: prepared[symbol]["plans"][(entry_name, exit_name)][0] for symbol in SYMBOLS}
            set_aside = {symbol: prepared[symbol]["plans"][(entry_name, exit_name)][1] for symbol in SYMBOLS}
            for capital in CAPITALS:
                pooled, sleeves = _pool(identity, raw, frames, sessions, cash, schedule, capital, "validation")
                holdout, _ = _pool(identity, raw, frames, sessions, holdout_cash, schedule, capital, "holdout")
                gate = evaluate_candidate(pooled["equity"], pooled["metrics"], pooled["walk"], cash, trials)
                row = _row(identity, entry_name, exit_name, capital, pooled, sleeves, holdout, gate, set_aside, cash)
                if identity not in break_evens:
                    break_evens[identity] = _break_even_ticket(raw, sessions, schedule)
                row["break_even_ticket"] = break_evens[identity]
                row["plain"] = _plain(row) + " " + _break_even_sentence(break_evens[identity])
                rows.append(row)
                print(
                    f"dip {identity} {int(capital)} trades {row['trades']} pass {row['pass']} avg {row['avg_trade_pnl']}",
                    flush=True,
                )
    enabled = [row["id"] for row in rows if row["pass"]]
    holds = {symbol: _buy_hold(frames[symbol], sessions, schedule) for symbol in SYMBOLS}
    payload = {
        "generated_at": now_ist().isoformat(),
        "symbols": list(SYMBOLS),
        "sessions": len(sessions),
        "first_session": sessions[0].isoformat(),
        "last_session": sessions[-1].isoformat(),
        "holdout_sessions": sum(1 for day in sessions if day >= TEST_START),
        "tried": len(rows),
        "passed": len(enabled),
        "enabled": enabled,
        "trials": trials,
        "prior_trials": trials - len(rows),
        "new_trials": len(rows),
        "gate_relaxed": False,
        "orders_sent": False,
        "brokerage_inr": schedule.brokerage_flat_inr,
        "dp_inr": schedule.dp_charge_inr,
        "cost_model": schedule.name,
        "min_trades": MIN_TRADES,
        "buy_and_hold": holds,
        "variants": rows,
        "test_window_used_for_pass": False,
        "note": (
            "A dip is known at the close. The buy is the next open. One position per name, with no add while it is open. "
            "The ticket is the cash for that name. The pool is the sum of the three names. "
            "Delivery costs use the April 2026 cash schedule. Brokerage in that schedule is ₹0. "
            "DP is ₹15.93 on each sell. Short-term capital gains tax is a separate line and is taken out of a winning trade. "
            "The pass uses 2016–2021 only. 2022 onward is reported and is not a pass. "
            f"Deflated Sharpe counts these {len(rows)} trials on top of the 737 already scored."
        ),
    }
    root = artifact_dir()
    (root / "strategy_gate_dips.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_dips.md").write_text(_markdown(payload), encoding="utf-8")
    print(f"dip passed {len(enabled)} tried {len(rows)} trials {trials}", flush=True)
    return payload


def _yield_through(sessions: list[date]) -> pd.Series:
    """Liquid-fund daily return through the last published NAV. The validation gate does not use this."""
    path = artifact_dir() / "cash_sweep.json"
    if not path.exists():
        return pd.Series(dtype="float64")
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = (payload.get("navs") or {}).get("103734") or []
    nav = pd.Series({date.fromisoformat(row["day"]): float(row["nav"]) for row in rows}).sort_index()
    change = nav.pct_change()
    session_set = set(sessions)
    pending = 1.0
    points: dict[date, float] = {}
    for day, value in change.items():
        if not np.isfinite(value):
            continue
        pending *= 1.0 + float(value)
        if day in session_set:
            points[day] = pending - 1.0
            pending = 1.0
    return pd.Series(points, dtype="float64").sort_index()


def _panel():
    bhav_root = cache_dir() / "nse_bhav_cm"
    udiff_root = cache_dir() / "nse_udiff_cm"
    dates: list[date] = []
    bags: list[dict] = []
    for day in iter_weekdays(date(2014, 7, 1), date(2026, 11, 13)):
        path, kind = _locate(bhav_root, udiff_root, day)
        if path is None:
            continue
        rows = _hist_rows(path) if kind == "hist" else _udiff_rows(path)
        dates.append(day)
        bags.append(rows)
        if len(dates) % 500 == 0:
            print(f"dip read {dates[-1].isoformat()} {len(dates)}", flush=True)
    if len(dates) < 400:
        raise RuntimeError("dip history is not on disk")
    frames = {}
    for symbol in SYMBOLS:
        columns = {name: np.full(len(dates), np.nan) for name in _FIELDS}
        for index, rows in enumerate(bags):
            item = rows.get(symbol)
            if item is None:
                continue
            for name in _FIELDS:
                columns[name][index] = item[name]
        frames[symbol] = columns
        finite = int(np.isfinite(columns["close"]).sum())
        print(f"dip {symbol} prints {finite}", flush=True)
    return dates, frames


def _locate(bhav_root, udiff_root, day: date):
    hist = cache_path(bhav_root, day)
    udiff = udiff_root / f"{day.year}" / f"BhavCopy_NSE_CM_0_0_0_{day.strftime('%Y%m%d')}_F_0000.csv.zip"
    if day < _UDIFF_START and hist.exists() and hist.stat().st_size > 0:
        return hist, "hist"
    if udiff.exists() and udiff.stat().st_size > 200:
        return udiff, "udiff"
    if hist.exists() and hist.stat().st_size > 0:
        return hist, "hist"
    return None, None


def _hist_rows(path) -> dict:
    with zipfile.ZipFile(path) as archive:
        text = archive.read(archive.namelist()[0]).decode("utf-8", "replace")
    return _pick(text, "SYMBOL", "SERIES", "OPEN", "HIGH", "LOW", "CLOSE", "PREVCLOSE", "TOTTRDVAL", historical=True)


def _udiff_rows(path) -> dict:
    with zipfile.ZipFile(path) as archive:
        text = archive.read(archive.namelist()[0]).decode("utf-8", "replace")
    return _pick(text, "TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric", "PrvsClsgPric", "TtlTrfVal", historical=False)


def _pick(text, symbol, series, open_, high, low, close, prev, turnover, historical: bool) -> dict:
    reader = csv.DictReader(io.StringIO(text))
    out = {}
    wanted = set(SYMBOLS)
    for raw in reader:
        item = {str(key).strip(): str(value or "").strip() for key, value in raw.items() if key}
        if historical:
            if item.get(series) != "EQ":
                continue
        else:
            if item.get("FinInstrmTp") not in {"", "STK"}:
                continue
            if item.get(series) not in {"", "EQ"}:
                continue
        name = item.get(symbol, "").upper()
        if name not in wanted:
            continue
        values = [_float(item.get(column)) for column in (open_, high, low, close, prev, turnover)]
        if values[3] is None or values[3] <= 0:
            continue
        filled = []
        for field_index, value in enumerate(values):
            if value is None and field_index < 4:
                filled.append(values[3])
            elif value is None:
                filled.append(np.nan)
            else:
                filled.append(value)
        out[name] = dict(zip(_FIELDS, filled, strict=True))
    return out


def _float(text: str | None) -> float | None:
    cleaned = str(text or "").replace(",", "").strip()
    if cleaned in {"", "-", "NA"}:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if not np.isfinite(value) or value < 0:
        return None
    return value


def _pool(identity, raw, frames, sessions, cash, schedule, capital, window: str):
    sleeves = {}
    equities = []
    trades: list[ClosedTrade] = []
    tax = 0.0
    costs = 0.0
    slippage = 0.0
    notional = 0.0
    unaffordable = 0
    for symbol in SYMBOLS:
        sleeve = _sleeve(symbol, raw[symbol], frames[symbol], sessions, cash, schedule, capital, window)
        sleeves[symbol] = sleeve
        equities.append(sleeve["equity"])
        trades.extend(sleeve["trades"])
        tax += sleeve["tax"]
        costs += sleeve["costs"]
        slippage += sleeve["slippage"]
        notional += sleeve["notional"]
        unaffordable += sleeve["unaffordable"]
    equity = sum(equities)
    bench = equity
    metrics = summarise(equity, bench, trades, notional, costs, slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    folded = walk_forward(equity, bench, trades) if window == "validation" and len(equity) else []
    percents = [trade.regime for trade in trades]
    numbers = [float(value) for value in percents if value not in {"", None}]
    return {
        "equity": equity,
        "metrics": metrics,
        "walk": folded,
        "trades": trades,
        "tax": tax,
        "costs": costs,
        "unaffordable": unaffordable,
        "avg_pct": None if not numbers else float(sum(numbers) / len(numbers)),
    }, sleeves


def _sleeve(symbol, planned, frame, sessions, cash, schedule, capital, window: str) -> dict:
    start, end = (VALIDATION_START, VALIDATION_END) if window == "validation" else (TEST_START, date(2099, 1, 1))
    chosen = []
    for trade in planned:
        entry_day = sessions[trade["entry_index"]]
        exit_day = sessions[trade["exit_index"]]
        if entry_day < start or entry_day > end or exit_day > end or exit_day < start:
            continue
        if window == "validation" and (entry_day >= TEST_START or exit_day >= TEST_START):
            continue
        chosen.append(trade)
    by_entry = {trade["entry_index"]: trade for trade in chosen}
    cash_amount = float(capital)
    holding = None
    closed: list[ClosedTrade] = []
    points = []
    tax_total = 0.0
    cost_total = 0.0
    slip_total = 0.0
    notional = 0.0
    unaffordable = 0
    for index, day in enumerate(sessions):
        if day < start or day > end or (window == "validation" and day >= TEST_START):
            continue
        rate = cash.get(day, np.nan) if len(cash) else np.nan
        if np.isfinite(rate):
            cash_amount *= 1.0 + float(rate)
        if holding is not None and index == holding["exit_index"]:
            cash_amount, holding, tax_total, cost_total, slip_total, notional = _sell(
                symbol, holding, day, index, schedule, cash_amount, closed, tax_total, cost_total, slip_total, notional
            )
        planned_trade = by_entry.get(index)
        if holding is None and planned_trade is not None:
            raw_entry = planned_trade["raw_entry"]
            qty, buy_costs, buy_px = _qty(raw_entry, cash_amount, schedule)
            if qty < 1:
                unaffordable += 1
            else:
                cash_amount -= buy_px * qty + buy_costs
                holding = {
                    **planned_trade,
                    "qty": qty,
                    "buy_costs": buy_costs,
                    "entry_date": day,
                    "identity": symbol,
                }
                if holding["exit_index"] == index:
                    cash_amount, holding, tax_total, cost_total, slip_total, notional = _sell(
                        symbol, holding, day, index, schedule, cash_amount, closed, tax_total, cost_total, slip_total, notional
                    )
        price = float(frame["close"][index])
        marked = cash_amount
        if holding is not None and np.isfinite(price) and price > 0:
            marked += holding["qty"] * price
        points.append((day, marked))
    if holding is not None:
        raise RuntimeError(f"{symbol} dip position still open inside {window}")
    equity = pd.Series({day: value for day, value in points}, dtype="float64")
    return {
        "equity": equity,
        "trades": closed,
        "tax": tax_total,
        "costs": cost_total,
        "slippage": slip_total,
        "notional": notional,
        "unaffordable": unaffordable,
    }


def _sell(symbol, holding, day, index, schedule, cash_amount, closed, tax_total, cost_total, slip_total, notional):
    result = round_trip_pnl(holding["raw_entry"], holding["raw_exit"], holding["qty"], schedule)
    tax = stcg_tax(result["pnl"], day)
    sell_costs = result["costs"] - holding["buy_costs"]
    cash_amount += holding["qty"] * result["sell_px"] - sell_costs - tax
    net = result["pnl"] - tax
    pct = net / (result["buy_px"] * holding["qty"])
    closed.append(
        ClosedTrade(
            symbol=symbol,
            qty=holding["qty"],
            entry_date=holding["entry_date"],
            exit_date=day,
            entry_price=result["buy_px"],
            exit_price=result["sell_px"],
            pnl=net,
            costs=result["costs"],
            slippage=result["slippage"],
            event_type=holding["identity"],
            regime=f"{pct:.8f}",
            holding_sessions=index - holding["entry_index"],
        )
    )
    return cash_amount, None, tax_total + tax, cost_total + result["costs"], slip_total + result["slippage"], notional + result["buy_px"] * holding["qty"]


def _qty(raw_entry: float, cash_amount: float, schedule: CostSchedule):
    from setu.strategy.costs import execution_drag_rate

    buy_px = raw_entry * (1.0 + execution_drag_rate(schedule))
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


def _row(identity, entry_name, exit_name, capital, pooled, sleeves, holdout, gate, set_aside, cash) -> dict:
    metrics = pooled["metrics"]
    trades = int(metrics.get("trades") or 0)
    passed = bool(gate["pass"])
    sleeve_rows = []
    for symbol, sleeve in sleeves.items():
        folded = walk_forward(sleeve["equity"], sleeve["equity"], sleeve["trades"]) if len(sleeve["equity"]) else []
        sleeve_gate = evaluate_candidate(sleeve["equity"], _metrics_from_sleeve(sleeve), folded, cash, gate["trials"])
        # The sleeve uses the same trial count. It is not an extra search and it is not enabled on its own.
        sleeve_rows.append(
            {
                "symbol": symbol,
                "trades": len(sleeve["trades"]),
                "hit_rate": _hit(sleeve["trades"]),
                "avg_trade_pnl": _avg(sleeve["trades"]),
                "avg_trade_pct": _avg_pct(sleeve["trades"]),
                "profit_factor": _factor(sleeve["trades"]),
                "max_drawdown": _drawdown(sleeve["equity"]),
                "tax": sleeve["tax"],
                "unaffordable": sleeve["unaffordable"],
                "set_aside": set_aside[symbol],
                "hurdles_cleared": bool(sleeve_gate["pass"]),
            }
        )
    row = {
        "id": f"{identity}_{int(capital)}",
        "rule": identity,
        "entry": entry_name,
        "exit": exit_name,
        "capital": capital,
        "pass": passed,
        "reasons": list(gate.get("reasons") or []),
        "trades": trades,
        "hit_rate": metrics.get("win_rate"),
        "avg_trade_pnl": metrics.get("avg_trade_pnl"),
        "avg_trade_pct": pooled["avg_pct"],
        "profit_factor": metrics.get("profit_factor"),
        "net_return": metrics.get("net_return"),
        "max_drawdown": metrics.get("max_drawdown"),
        "walk_forward_windows": gate.get("walk_forward_windows"),
        "walk_forward_positive_fraction": gate.get("walk_forward_positive_fraction"),
        "deflated_sharpe_probability": gate.get("deflated_sharpe_probability"),
        "tax": pooled["tax"],
        "costs": pooled["costs"],
        "unaffordable": pooled["unaffordable"],
        "set_aside": set_aside,
        "holdout": _holdout_view(holdout),
        "sleeves": sleeve_rows,
        "break_even_ticket": None,
    }
    row["plain"] = _plain(row)
    return row


def _metrics_from_sleeve(sleeve) -> dict:
    equity = sleeve["equity"]
    trades = sleeve["trades"]
    metrics = summarise(equity, equity, trades, sleeve["notional"], sleeve["costs"], sleeve["slippage"], 0.0)
    metrics["avg_trade_pnl"] = _avg(trades)
    return metrics


def _empty_cash() -> pd.Series:
    return pd.Series(dtype="float64")


def _hit(trades) -> float | None:
    if not trades:
        return None
    return sum(1 for trade in trades if trade.pnl > 0) / len(trades)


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


def _drawdown(equity: pd.Series) -> float | None:
    if equity.empty:
        return None
    return float((equity / equity.cummax() - 1.0).min())


def _holdout_view(book) -> dict:
    metrics = book["metrics"]
    return {
        "trades": int(metrics.get("trades") or 0),
        "hit_rate": metrics.get("win_rate"),
        "avg_trade_pnl": metrics.get("avg_trade_pnl"),
        "avg_trade_pct": book["avg_pct"],
        "profit_factor": metrics.get("profit_factor"),
        "net_return": metrics.get("net_return"),
        "max_drawdown": metrics.get("max_drawdown"),
        "tax": book["tax"],
        "pass": False,
        "note": "Holdout. Not a gate pass.",
    }


def _buy_hold(frame, sessions, schedule) -> dict:
    out = {}
    for label, start, end in (
        ("validation", VALIDATION_START, VALIDATION_END),
        ("holdout", TEST_START, date(2099, 1, 1)),
    ):
        indexes = [index for index, day in enumerate(sessions) if start <= day <= end and np.isfinite(frame["open"][index]) and frame["open"][index] > 0]
        if len(indexes) < 2:
            out[label] = {"trades": 0}
            continue
        first, last = indexes[0], indexes[-1]
        units = 1.0
        dropped = 0
        price = float(frame["open"][first])
        for cursor in range(first + 1, last + 1):
            before = float(frame["close"][cursor - 1])
            now = float(frame["close"][cursor])
            if not np.isfinite(before) or not np.isfinite(now) or before <= 0 or now <= 0:
                continue
            if abs(now / before - 1.0) > 0.20:
                dropped += 1
                continue
            units *= now / before
        exit_price = price * units
        out[label] = {
            "dropped_jumps": dropped,
            "price_multiple": units,
            "tickets": {str(int(capital)): _hold_ticket(price, exit_price, sessions[last], capital, schedule) for capital in CAPITALS},
        }
    return out


def _hold_ticket(raw_entry, raw_exit, exit_day, capital, schedule) -> dict:
    qty, buy_costs, buy_px = _qty(raw_entry, capital, schedule)
    if qty < 1:
        return {"qty": 0, "pnl": None, "tax": None, "net": None}
    result = round_trip_pnl(raw_entry, raw_exit, qty, schedule)
    tax = stcg_tax(result["pnl"], exit_day)
    net = result["pnl"] - tax
    return {
        "qty": qty,
        "pnl": result["pnl"],
        "tax": tax,
        "net": net,
        "net_pct": net / (buy_px * qty),
        "costs": result["costs"],
    }


def _break_even_ticket(raw, sessions, schedule) -> dict:
    """Smallest ticket at which every 2016–2021 trade fits and the average after tax is at least zero."""
    book = []
    for symbol, trades in raw.items():
        for trade in trades:
            entry_day = sessions[trade["entry_index"]]
            exit_day = sessions[trade["exit_index"]]
            if entry_day < VALIDATION_START or exit_day > VALIDATION_END or entry_day >= TEST_START or exit_day >= TEST_START:
                continue
            book.append((trade, exit_day))
    if not book:
        return {"ticket": None, "average": None, "trades": 0, "reason": "no validation trade"}

    def average(capital: float):
        nets = []
        for trade, exit_day in book:
            qty, _, _ = _qty(trade["raw_entry"], capital, schedule)
            if qty < 1:
                return None, 0
            result = round_trip_pnl(trade["raw_entry"], trade["raw_exit"], qty, schedule)
            nets.append(result["pnl"] - stcg_tax(result["pnl"], exit_day))
        return float(sum(nets) / len(nets)), len(nets)

    hi_mean, hi_n = average(10_000_000.0)
    if hi_mean is None:
        return {"ticket": None, "average": None, "trades": 0, "reason": "a share does not fit in ₹1 crore"}
    if hi_mean < 0:
        return {"ticket": None, "average": hi_mean, "trades": hi_n, "reason": "average trade is still negative at ₹1 crore"}
    lo, hi = 500, 10_000_000
    answer = 10_000_000
    while lo <= hi:
        mid = (lo + hi) // 2
        mean, count = average(float(mid))
        if mean is not None and mean >= 0 and count == hi_n:
            answer = mid
            hi = mid - 1
        else:
            lo = mid + 1
    final, count = average(float(answer))
    return {"ticket": answer, "average": final, "trades": count, "reason": "average after tax is at least zero and every validation trade fits"}


def _break_even_sentence(result: dict) -> str:
    ticket = result.get("ticket")
    if ticket is None:
        return f"Break-even ticket: none. {result.get('reason')}."
    return f"Break-even ticket ₹{int(ticket)} (average ₹{_fmt(result.get('average'))} across {result.get('trades')} trades)."


def _plain(row: dict) -> str:
    state = "PASS" if row["pass"] else "FAIL"
    small = " Sample is too small for the 30-trade gate." if row["trades"] < MIN_TRADES else ""
    return (
        f"{row['id']}: {state}. Trades {row['trades']}. Hit rate {_fmt(row['hit_rate'])}. "
        f"Profit factor {_fmt(row['profit_factor'])}. Average trade ₹{_fmt(row['avg_trade_pnl'])} "
        f"({_fmt(row['avg_trade_pct'])} of the fill). Drawdown {_fmt(row['max_drawdown'])}. "
        f"Walk-forward positive {_fmt(row['walk_forward_positive_fraction'])}. "
        f"Deflated Sharpe {_fmt(row['deflated_sharpe_probability'])}. "
        f"Tax ₹{_fmt(row['tax'])}. Holdout trades {row['holdout']['trades']}, "
        f"holdout average ₹{_fmt(row['holdout']['avg_trade_pnl'])}.{small}"
    )


def _fmt(value) -> str:
    if value is None:
        return "—"
    number = float(value)
    if not np.isfinite(number):
        return "—"
    if number != 0 and abs(number) < 1e-4:
        return f"{number:.2e}"
    return f"{number:.3f}"


def _markdown(payload: dict) -> str:
    lines = [
        "# Buy the dip",
        "",
        "Paper only. NSE cash delivery. ICICIBANK, BHARTIARTL, and BAJFINANCE. No leverage and no F&O. No order was sent.",
        "",
        f"Rules tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}.",
        "",
        payload["note"],
        "",
        f"Tape {payload['first_session']} to {payload['last_session']}, {payload['sessions']} sessions, holdout sessions {payload['holdout_sessions']}.",
        "",
        "Buy and hold, with a session whose close moved more than 20% left out of the path:",
        "",
    ]
    for symbol, block in payload["buy_and_hold"].items():
        for window, item in block.items():
            tickets = item.get("tickets") or {}
            bits = []
            for capital, ticket in tickets.items():
                bits.append(f"₹{capital} net {_fmt(ticket.get('net'))}")
            lines.append(
                f"- {symbol} {window}: price multiple {_fmt(item.get('price_multiple'))}, jumps left out {item.get('dropped_jumps', 0)}. "
                + ", ".join(bits)
            )
    lines.extend(["", "Pooled gate. The ticket is per name. Tax is already out of the average:", ""])
    for row in payload["variants"]:
        lines.append(f"- {row['plain']}")
    lines.extend(["", "Per name, same trial count, not enabled on its own:", ""])
    for row in payload["variants"]:
        bits = [
            f"{sleeve['symbol']} trades {sleeve['trades']} hit {_fmt(sleeve['hit_rate'])} avg ₹{_fmt(sleeve['avg_trade_pnl'])} pf {_fmt(sleeve['profit_factor'])} hurdles {'cleared' if sleeve['hurdles_cleared'] else 'not cleared'}"
            for sleeve in row["sleeves"]
        ]
        lines.append(f"- {row['id']}: " + "; ".join(bits))
    lines.extend(["", f"Enabled: {', '.join(payload['enabled']) if payload['enabled'] else 'none'}.", ""])
    return "\n".join(lines)


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    raise TypeError(type(value).__name__)


if __name__ == "__main__":
    run_dips()
