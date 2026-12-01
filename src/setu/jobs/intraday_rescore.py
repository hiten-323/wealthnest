"""Re-score the built families as same-day square-offs under intraday costs.

Overnight holds stay in the earlier delivery reports. They are not rerun as
if the intraday tax schedule applied to a multi-day position. Every rule in
this file is one new trial, added to the trials already counted.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise, walk_forward
from setu.jobs.downside_study import _buys, _cash_yield, _entries, _market as downside_market
from setu.jobs.defence_study import _market as defence_market
from setu.jobs.event_study import _signals
from setu.jobs.gainer_study import _book, _flag_matrix
from setu.jobs.uplift_study import _combine, _masks, prior_trials
from setu.jobs.variant_study import _book as variant_book
from setu.jobs.variant_study import _choose, _features, _mask
from setu.paths import artifact_dir
from setu.research.enablement import MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.costs import execution_drag_rate, intraday_schedule, trade_costs
from setu.strategy.event_engine import category_ids, mappings
from setu.strategy.gainer_forensics import RULES
from setu.strategy.uplift import scored_ids
from setu.strategy.variants import round_trip_pnl, variant_specs
from setu.timeutil import now_ist

DOWNSIDE_RULES = ("relative_strength_down_days", "low_beta_catalyst", "high_while_index_weak")


def intraday_trial_count() -> int:
    """Delivery trials already scored, plus one same-day trial for each rule rerun here."""
    if prior_trials() != 573 or len(scored_ids()) != 16 or len(RULES) != 10:
        raise RuntimeError("intraday prior trial count drifted")
    prior = prior_trials() + len(scored_ids()) + len(RULES)
    fresh = len(variant_specs()) + len(scored_ids()) + len(RULES) + len(DOWNSIDE_RULES) + len(mappings()) + len(category_ids())
    return prior + fresh


def run_intraday_rescore() -> dict:
    schedule = intraday_schedule()
    trials = intraday_trial_count()
    rows: list[dict] = []
    rows.extend(_events(schedule, trials))
    rows.extend(_panel(schedule, trials))
    enabled = [row["id"] for row in rows if row["pass"]]
    payload = {
        "generated_at": now_ist().isoformat(),
        "cost_model": schedule.name,
        "brokerage_inr": 0.0,
        "dp_inr": 0.0,
        "stt_sell": schedule.stt_delivery,
        "stt_on_buy": schedule.stt_on_buy,
        "stamp_buy": schedule.stamp_buy,
        "leverage": False,
        "same_day_square_off": True,
        "tried": len(rows),
        "passed": len(enabled),
        "enabled": enabled,
        "trials": trials,
        "prior_trials": trials - len(rows),
        "min_trades": MIN_TRADES,
        "min_profit_factor": MIN_PROFIT_FACTOR,
        "min_deflated_sharpe": MIN_DEFLATED_SHARPE,
        "gate_relaxed": False,
        "variants": rows,
        "test_window_used": False,
        "note": (
            "Each rule enters at the open and is out by that session's close. "
            "Quantity is the most whole shares whose buy outlay fits in cash. There is no margin multiplier and no F&O. "
            "Brokerage in this schedule is ₹0, the non-statutory rate already configured for this book. "
            "STT is 0.025% on the sell only. Stamp is 0.003% on the buy. There is no DP charge. "
            "The earlier delivery-cost trials stay in the deflated Sharpe count."
        ),
    }
    _write(payload)
    print(f"intraday passed {len(enabled)} tried {len(rows)} trials {trials}", flush=True)
    return payload


def _events(schedule, trials: int) -> list[dict]:
    frames, nifty, sessions = defence_market()
    if sessions[-1] >= TEST_START:
        raise RuntimeError("event panel includes the untouched test")
    catalogue = mappings()
    prepared = {item.id: _signals(item, frames, sessions) for item in catalogue}
    cash = _cash_yield(sessions)
    rows = []
    for item in catalogue:
        rows.append(_judge(f"intraday_{item.id}", prepared[item.id], frames, nifty, sessions, cash, schedule, trials))
        print(f"intraday event {item.id} trades {rows[-1]['trades']} pass {rows[-1]['pass']}", flush=True)
    for category in category_ids():
        benefit = [prepared[item.id] for item in catalogue if item.category == category and item.side == "benefit"]
        pooled: list[dict] = []
        for batch in benefit:
            pooled.extend(batch)
        rows.append(_judge(f"intraday_pool_{category}", pooled, frames, nifty, sessions, cash, schedule, trials))
        print(f"intraday pool {category} trades {rows[-1]['trades']} pass {rows[-1]['pass']}", flush=True)
    return rows


def _panel(schedule, trials: int) -> list[dict]:
    dates, _symbols, features = _features()
    if dates[-1] >= TEST_START:
        raise RuntimeError("intraday panel includes the untouched test")
    sessions = list(dates)
    cash = _cash_yield(sessions)
    val_start = next(index for index, day in enumerate(sessions) if day >= VALIDATION_START)
    rows = []
    for index, spec in enumerate(variant_specs(), start=1):
        same = replace(spec, hold=0)
        signal, score = _mask(same, features)
        chosen = _choose(signal, score)
        simulated = variant_book(same, sessions, chosen, features, cash, val_start, GATE_CAPITAL, schedule)
        rows.append(_from_book(f"intraday_{spec.id}", simulated, cash, trials))
        if index % 10 == 0 or index == len(variant_specs()):
            print(f"intraday variant {index}/{len(variant_specs())} {spec.id} trades {rows[-1]['trades']} pass {rows[-1]['pass']}", flush=True)
    masks = _masks(features)
    for identity in scored_ids():
        signal, score = _combine(identity, masks)
        simulated = _book(f"intraday_{identity}", signal, features, sessions, cash, schedule, score)
        rows.append(_from_book(f"intraday_{identity}", simulated, cash, trials))
        print(f"intraday uplift {identity} trades {rows[-1]['trades']} pass {rows[-1]['pass']}", flush=True)
    flags = _flag_matrix(features)
    for identity in RULES:
        simulated = _book(f"intraday_{identity}", flags[identity], features, sessions, cash, schedule)
        rows.append(_from_book(f"intraday_{identity}", simulated, cash, trials))
        print(f"intraday gainer {identity} trades {rows[-1]['trades']} pass {rows[-1]['pass']}", flush=True)
    rows.extend(_downside(schedule, trials))
    return rows


def _downside(schedule, trials: int) -> list[dict]:
    from setu.strategy.downside import beta_catalyst_signals, high_while_weak_signals, relative_strength_signals

    frames, nifty, _coverage = downside_market()
    sessions = [day for day in nifty.index if day < TEST_START]
    nifty_return = nifty["close"].astype(float).pct_change()
    deals, _deal_coverage = _buys()
    cash = _cash_yield(sessions)
    jobs = [
        ("relative_strength_down_days", _entries(frames, lambda frame: relative_strength_signals(frame, nifty_return), sessions)),
        ("high_while_index_weak", _entries(frames, lambda frame: high_while_weak_signals(frame, nifty["close"]), sessions)),
    ]
    if deals is not None:
        jobs.insert(1, ("low_beta_catalyst", _entries(frames, None, sessions, symbol_deals=deals, nifty_return=nifty_return)))
    rows = []
    for identity, entries in jobs:
        signals = [{"id": identity, "name": identity, "entry": day, "names": [symbol]} for symbol, days in entries.items() for day in days]
        rows.append(_judge(f"intraday_{identity}", signals, frames, nifty, sessions, cash, schedule, trials))
        print(f"intraday downside {identity} trades {rows[-1]['trades']} pass {rows[-1]['pass']}", flush=True)
    return rows


def _judge(identity, signals, frames, nifty, sessions, cash, schedule, trials: int) -> dict:
    book = _square_frames(identity, signals, frames, nifty, sessions, cash, schedule)
    return _from_book(identity, book, cash, trials)


def _square_frames(identity, signals, frames, nifty, sessions, cash_yield, schedule) -> dict:
    drag = execution_drag_rate(schedule)
    by_entry: dict[date, list[str]] = {}
    for signal in signals:
        entry = signal["entry"]
        if entry < VALIDATION_START or entry > VALIDATION_END:
            continue
        names = []
        for symbol in signal["names"]:
            frame = frames.get(symbol)
            if frame is None or entry not in frame.index:
                continue
            raw_open = float(frame.loc[entry, "open"])
            raw_close = float(frame.loc[entry, "close"])
            if not np.isfinite(raw_open) or not np.isfinite(raw_close) or raw_open <= 0 or raw_close <= 0:
                continue
            names.append(symbol)
        if names:
            by_entry.setdefault(entry, [])
            for symbol in names:
                if symbol not in by_entry[entry]:
                    by_entry[entry].append(symbol)
    cash_amount = float(GATE_CAPITAL)
    trades: list[ClosedTrade] = []
    points = []
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    for day in sessions:
        if day < VALIDATION_START or day > VALIDATION_END:
            continue
        rate = cash_yield.get(day, np.nan) if len(cash_yield) else np.nan
        if np.isfinite(rate):
            cash_amount *= 1.0 + float(rate)
        names = by_entry.get(day) or []
        if names and cash_amount > 0:
            slot = cash_amount / len(names)
            spent = 0.0
            pnl_sum = 0.0
            for symbol in names:
                frame = frames[symbol]
                raw_open = float(frame.loc[day, "open"])
                raw_close = float(frame.loc[day, "close"])
                buy_px = raw_open * (1.0 + drag)
                room = slot if spent + slot <= cash_amount else cash_amount - spent
                qty = int(room // buy_px) if buy_px > 0 and room > 0 else 0
                while qty >= 1:
                    outlay = buy_px * qty + trade_costs("BUY", buy_px * qty, "NSE", schedule).total
                    if outlay <= room and spent + outlay <= cash_amount:
                        break
                    qty -= 1
                if qty < 1:
                    continue
                result = round_trip_pnl(raw_open, raw_close, qty, schedule)
                outlay = result["buy_px"] * qty + (result["costs"] - trade_costs("SELL", result["sell_px"] * qty, "NSE", schedule).total)
                if spent + outlay > cash_amount + 1e-6:
                    continue
                spent += outlay
                pnl_sum += result["pnl"]
                total_costs += result["costs"]
                total_slippage += result["slippage"]
                total_notional += result["buy_px"] * qty
                trades.append(
                    ClosedTrade(
                        symbol=symbol,
                        qty=qty,
                        entry_date=day,
                        exit_date=day,
                        entry_price=result["buy_px"],
                        exit_price=result["sell_px"],
                        pnl=result["pnl"],
                        costs=result["costs"],
                        slippage=result["slippage"],
                        event_type=identity,
                        regime="",
                        holding_sessions=0,
                    )
                )
            cash_amount += pnl_sum
        points.append((day, cash_amount))
    equity = pd.Series({day: value for day, value in points}, dtype="float64")
    bench = pd.Series(nifty["close"].astype(float), index=nifty.index).reindex(equity.index)
    metrics = summarise(equity, bench, trades, total_notional, total_costs, total_slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    folded = walk_forward(equity, bench, trades) if len(equity) else []
    return {"equity": equity, "metrics": metrics, "walk": folded}


def _from_book(identity: str, book: dict, cash, trials: int) -> dict:
    metrics = book["metrics"]
    gate = evaluate_candidate(book["equity"], metrics, book["walk"], cash, trials)
    trades = int(metrics.get("trades") or 0)
    return {
        "id": identity,
        "pass": bool(gate["pass"]),
        "sample_too_small_for_gate": trades < MIN_TRADES,
        "reasons": list(gate.get("reasons") or []),
        "trades": trades,
        "win_rate": metrics.get("win_rate"),
        "profit_factor": metrics.get("profit_factor"),
        "avg_trade_pnl": metrics.get("avg_trade_pnl"),
        "net_return": metrics.get("net_return"),
        "max_drawdown": metrics.get("max_drawdown"),
        "deflated_sharpe_probability": gate.get("deflated_sharpe_probability"),
        "walk_forward_windows": gate.get("walk_forward_windows"),
        "walk_forward_positive_fraction": gate.get("walk_forward_positive_fraction"),
        "plain": _plain(identity, bool(gate["pass"]), trades, metrics),
    }


def _plain(identity: str, passed: bool, trades: int, metrics: dict) -> str:
    state = "PASS" if passed else "FAIL"
    small = " Sample is too small for the 30-trade gate." if trades < MIN_TRADES else ""
    average = metrics.get("avg_trade_pnl")
    return (
        f"{identity}: {state}. Trades {trades}. Profit factor {_fmt(metrics.get('profit_factor'))}. "
        f"Average trade ₹{_fmt(average)}. Account net {_fmt(metrics.get('net_return'))}.{small}"
    )


def _fmt(value) -> str:
    if value is None:
        return "—"
    number = float(value)
    if not np.isfinite(number):
        return "—"
    return f"{number:.3f}"


def _write(payload: dict) -> None:
    root = artifact_dir()
    (root / "strategy_gate_intraday.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_intraday.md").write_text(_markdown(payload), encoding="utf-8")


def _markdown(payload: dict) -> str:
    lines = [
        "# Intraday square-off rescore",
        "",
        "Paper only. Same-day exit. Window through 2021-12-31. Nothing from 2022 was loaded.",
        "",
        f"Tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}.",
        "",
        payload["note"],
        "",
        "Rules:",
        "",
    ]
    for row in payload["variants"]:
        if row["pass"] or (row.get("profit_factor") or 0) >= 1:
            lines.append(f"- {row['plain']}")
    lines.extend(["", "Enabled: " + (", ".join(payload["enabled"]) if payload["enabled"] else "none") + ".", ""])
    fails = [row for row in payload["variants"] if not row["pass"]]
    lines.append(f"Failed rules: {len(fails)}.")
    lines.append("")
    return "\n".join(lines)


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, np.integer):
        return int(value)
    raise TypeError(type(value).__name__)
