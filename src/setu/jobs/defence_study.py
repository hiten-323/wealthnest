"""Score the defence event book on 2016–2021. The gate is not relaxed.

Each holding period is a trial. Events and listed names are pooled inside one
holding period. A family with fewer than 30 trades fails that hurdle.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise, walk_forward
from setu.jobs.acquire import cache_dir
from setu.jobs.downside_study import _cash_yield
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.costs import CostSchedule
from setu.strategy.defence import (
    HOLDS,
    UNIVERSE,
    blocked_order_wins,
    budget_events,
    escalation_events,
    first_open_after,
    liquid_on,
    reject_untouched,
)
from setu.strategy.variants import round_trip_pnl, trial_count, variant_specs
from setu.timeutil import now_ist


def run_defence() -> dict:
    events = escalation_events() + budget_events()
    reject_untouched(events)
    frames, nifty, sessions = _market()
    specs = _specs()
    trials = trial_count(len(variant_specs())) + len(specs)
    cash = _cash_yield(sessions)
    rows = []
    per_event = []
    for spec in specs:
        result = _run_one(spec, events, frames, nifty, sessions, cash, trials)
        rows.append(result["summary"])
        if spec["hold"] == 5:
            per_event.extend(result["by_event"])
        print(spec["id"], result["summary"]["trades"], result["summary"]["pass"], flush=True)
    enabled = [row["id"] for row in rows if row["pass"]]
    payload = {
        "generated_at": now_ist().isoformat(),
        "tried": len(specs),
        "passed": len(enabled),
        "enabled": enabled,
        "trials": trials,
        "prior_trials": trial_count(len(variant_specs())),
        "min_trades": MIN_TRADES,
        "gate_relaxed": False,
        "official_index": {
            "name": "Nifty India Defence",
            "launch": "2022-01-19",
            "used": False,
            "plain": "The index was launched on 19 January 2022. Its back history was not used. The basket below is the equal-weight set of names that already had an EQ print.",
        },
        "order_wins": blocked_order_wins(),
        "events": [
            {
                "id": event.id,
                "family": event.family,
                "name": event.name,
                "public_at": event.public_at.isoformat(),
                "source": event.source,
                "source_title": event.source_title,
            }
            for event in events
        ],
        "universe_first_print": _first_prints(frames),
        "data_patterns_note": "DATAPATTNS has an EQ print on 24 December 2021 in the NSE bhavcopy. It has fewer than 20 sessions before the window ends, so it is not in the panel and takes no trade.",
        "variants": rows,
        "trades_per_event_hold5": per_event,
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "test_window_used": False,
        "note": (
            "Entry is the first session open after the public timestamp. "
            "A name is used only if its EQ series had already printed and the prior 20 sessions cleared the turnover floor. "
            "Holds of 1 to 20 sessions are separate trials. The 30-trade hurdle is unchanged."
        ),
    }
    _write(payload)
    print(f"defence passed {len(enabled)} tried {len(specs)}", flush=True)
    return payload


def _specs() -> list[dict]:
    rows = []
    for family in ("escalation", "budget", "basket_rs"):
        for hold in HOLDS:
            rows.append({"id": f"defence_{family}_h{hold}", "family": family, "hold": hold})
    return rows


def _run_one(spec, events, frames, nifty, sessions, cash, trials) -> dict:
    signals = _signals(spec["family"], events, frames, nifty, sessions)
    book = _simulate(signals, frames, nifty, sessions, spec["hold"], cash, GATE_CAPITAL)
    small = _simulate(signals, frames, nifty, sessions, spec["hold"], cash, 500.0)
    metrics = book["metrics"]
    gate = evaluate_candidate(book["equity"], metrics, book["walk"], cash, trials)
    trades = int(metrics.get("trades") or 0)
    too_small = trades < MIN_TRADES
    return {
        "summary": {
            "id": spec["id"],
            "family": spec["family"],
            "hold": spec["hold"],
            "pass": bool(gate["pass"]),
            "sample_too_small_for_gate": too_small,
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
            "trades_at_500": small["metrics"].get("trades"),
            "net_at_500": small["metrics"].get("net_return"),
            "events_used": book["events_used"],
            "plain": _plain(spec, trades, too_small, gate, metrics),
        },
        "by_event": book["by_event"],
    }


def _signals(family: str, events, frames, nifty, sessions) -> list[dict]:
    if family == "basket_rs":
        return _basket_signals(frames, nifty, sessions)
    chosen = [event for event in events if event.family == family]
    out = []
    for event in chosen:
        entry = first_open_after(sessions, event.public_at)
        if entry is None or entry < VALIDATION_START or entry > VALIDATION_END:
            continue
        signal_day = _previous(sessions, entry)
        if signal_day is None:
            continue
        names, skipped = _names(frames, signal_day, entry)
        out.append({"id": event.id, "name": event.name, "entry": entry, "signal_day": signal_day, "names": names, "skipped": skipped})
    return out


def _basket_signals(frames, nifty, sessions) -> list[dict]:
    nifty_return = nifty["close"].astype(float).pct_change()
    out = []
    for index, day in enumerate(sessions):
        if day < VALIDATION_START or index + 1 >= len(sessions):
            continue
        market = nifty_return.get(day, np.nan)
        if not np.isfinite(market) or market >= 0:
            continue
        entry = sessions[index + 1]
        if entry > VALIDATION_END:
            continue
        rets = []
        for symbol, _label in UNIVERSE:
            frame = frames.get(symbol)
            if not liquid_on(frame, day):
                continue
            row = frame.loc[day]
            prev = float(row["prev_close"])
            if prev <= 0:
                continue
            rets.append(float(row["close"]) / prev - 1.0)
        if len(rets) < 3 or float(np.mean(rets)) <= 0:
            continue
        names, skipped = _names(frames, day, entry)
        out.append({"id": f"basket_rs_{day.isoformat()}", "name": "Defence basket up, Nifty down", "entry": entry, "signal_day": day, "names": names, "skipped": skipped})
    return out


def _names(frames, signal_day: date, entry: date) -> tuple[list[str], list[dict]]:
    names = []
    skipped = []
    for symbol, _label in UNIVERSE:
        frame = frames.get(symbol)
        if frame is None or signal_day not in getattr(frame, "index", []):
            skipped.append({"symbol": symbol, "reason": "not_listed"})
            continue
        if entry not in frame.index:
            skipped.append({"symbol": symbol, "reason": "no_entry_bar"})
            continue
        if not liquid_on(frame, signal_day):
            skipped.append({"symbol": symbol, "reason": "illiquid_or_wide_bar"})
            continue
        raw_open = float(frame.loc[entry, "open"])
        previous = float(frame.loc[entry, "prev_close"])
        if previous <= 0 or abs(raw_open / previous - 1.0) > 0.20:
            skipped.append({"symbol": symbol, "reason": "entry_gap"})
            continue
        names.append(symbol)
    return names, skipped


def _simulate(signals, frames, nifty, sessions, hold: int, cash_yield: pd.Series, capital: float) -> dict:
    schedule = CostSchedule()
    pos = {day: index for index, day in enumerate(sessions)}
    by_entry: dict[date, list[dict]] = {}
    for signal in signals:
        entry = signal["entry"]
        exit_index = pos.get(entry, -1) + hold
        if exit_index <= pos.get(entry, -1) or exit_index >= len(sessions):
            continue
        exit_day = sessions[exit_index]
        if exit_day > VALIDATION_END:
            continue
        kept = []
        for symbol in signal["names"]:
            if exit_day not in frames[symbol].index:
                continue
            kept.append(symbol)
        if not kept:
            continue
        by_entry.setdefault(entry, []).append({**signal, "names": kept, "exit": exit_day})
    cash = float(capital)
    open_positions: list[dict] = []
    trades: list[ClosedTrade] = []
    equity_points = []
    by_event: dict[str, dict] = {}
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    val_days = [day for day in sessions if VALIDATION_START <= day <= VALIDATION_END]
    for day in val_days:
        rate = cash_yield.get(day, np.nan) if len(cash_yield) else np.nan
        if np.isfinite(rate):
            cash *= 1.0 + float(rate)
        still = []
        for position in open_positions:
            if position["exit"] != day:
                still.append(position)
                continue
            raw_exit = float(frames[position["symbol"]].loc[day, "open"])
            pnl_row = round_trip_pnl(position["raw_entry"], raw_exit, position["qty"])
            cash += position["qty"] * pnl_row["sell_px"] - (pnl_row["costs"] - position["buy_costs"])
            total_costs += pnl_row["costs"]
            total_slippage += pnl_row["slippage"]
            total_notional += position["qty"] * pnl_row["buy_px"]
            trades.append(
                ClosedTrade(
                    symbol=position["symbol"],
                    qty=position["qty"],
                    entry_date=position["entry"],
                    exit_date=day,
                    entry_price=pnl_row["buy_px"],
                    exit_price=pnl_row["sell_px"],
                    pnl=pnl_row["pnl"],
                    costs=pnl_row["costs"],
                    slippage=pnl_row["slippage"],
                    event_type=position["event"],
                    regime="",
                    holding_sessions=hold,
                )
            )
            bucket = by_event.setdefault(position["event"], {"id": position["event"], "name": position["event_name"], "trades": 0, "symbols": []})
            bucket["trades"] += 1
            bucket["symbols"].append(position["symbol"])
        open_positions = still
        batch = by_entry.get(day) or []
        fresh = []
        seen = set()
        for signal in batch:
            for symbol in signal["names"]:
                if symbol in seen:
                    continue
                seen.add(symbol)
                fresh.append((signal, symbol))
        if fresh and cash > 0:
            slot = cash / len(fresh)
            for signal, symbol in fresh:
                raw_open = float(frames[symbol].loc[day, "open"])
                qty = int(slot // raw_open) if raw_open > 0 else 0
                if qty < 1:
                    continue
                priced = round_trip_pnl(raw_open, raw_open, qty)
                buy_costs = _buy_only(raw_open, qty)
                outlay = qty * priced["buy_px"] + buy_costs
                if outlay > cash:
                    continue
                cash -= outlay
                open_positions.append(
                    {
                        "symbol": symbol,
                        "qty": qty,
                        "raw_entry": raw_open,
                        "entry": day,
                        "exit": signal["exit"],
                        "event": signal["id"],
                        "event_name": signal["name"],
                        "buy_costs": buy_costs,
                    }
                )
        marked = cash
        for position in open_positions:
            marked += position["qty"] * float(frames[position["symbol"]].loc[day, "close"])
        equity_points.append((day, marked))
    equity = pd.Series({day: value for day, value in equity_points}, dtype="float64")
    bench = pd.Series(nifty["close"].astype(float), index=nifty.index).reindex(equity.index)
    metrics = summarise(equity, bench, trades, total_notional, total_costs, total_slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    metrics["starting_equity"] = capital
    folded = walk_forward(equity, bench, trades) if len(equity) else []
    return {"equity": equity, "metrics": metrics, "walk": folded, "by_event": list(by_event.values()), "events_used": len(by_event)}


def _buy_only(raw_open: float, qty: int) -> float:
    from setu.strategy.costs import trade_costs

    row = round_trip_pnl(raw_open, raw_open, qty)
    sell = trade_costs("SELL", row["sell_px"] * qty, "NSE").total
    return row["costs"] - sell


def _sell_only(raw_open: float, qty: int) -> float:
    from setu.strategy.costs import trade_costs

    row = round_trip_pnl(raw_open, raw_open, qty)
    return trade_costs("SELL", row["sell_px"] * qty, "NSE").total


def _previous(sessions: list[date], day: date) -> date | None:
    prior = [value for value in sessions if value < day]
    return prior[-1] if prior else None


def _market():
    payload = pd.read_pickle(cache_dir() / "downside_market.pkl")
    frames = payload["frames"]
    nifty = payload["nifty"]
    nifty = nifty[nifty.index < TEST_START].sort_index()
    sessions = [day for day in nifty.index if isinstance(day, date)]
    return frames, nifty, sessions


def _first_prints(frames) -> list[dict]:
    rows = []
    for symbol, label in UNIVERSE:
        frame = frames.get(symbol)
        rows.append(
            {
                "symbol": symbol,
                "name": label,
                "first_eq_print": None if frame is None else frame.index.min().isoformat(),
                "in_panel": frame is not None,
            }
        )
    return rows


def _plain(spec, trades, too_small, gate, metrics) -> str:
    state = "PASS" if gate.get("pass") else "FAIL"
    size = " The sample is too small for the gate, which needs 30 or more trades." if too_small else ""
    return (
        f"{spec['id']}: {state}. Trades {trades}. Profit factor {_fmt(metrics.get('profit_factor'))}. "
        f"Average trade ₹{_fmt(metrics.get('avg_trade_pnl'))}. Account net {_fmt(metrics.get('net_return'))}.{size}"
    )


def _fmt(value) -> str:
    if value is None:
        return "—"
    number = float(value)
    if number != 0 and abs(number) < 1e-4:
        return f"{number:.2e}"
    return f"{number:.3f}"


def _write(payload: dict) -> None:
    root = artifact_dir()
    (root / "strategy_gate_defence.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_defence.md").write_text(_markdown(payload), encoding="utf-8")


def _markdown(payload: dict) -> str:
    lines = [
        "# Defence event book",
        "",
        "Paper only. Window 2016-01-01 through 2021-12-31. Nothing from 2022 was loaded, including later India-Pakistan events.",
        "",
        f"Tried {payload['tried']} holding-period variants. Passed {payload['passed']}.",
        f"Deflated Sharpe uses {payload['trials']} trials. The 30-trade hurdle was not lowered (it is {payload['min_trades']}).",
        "",
        payload["official_index"]["plain"],
        "",
        payload["order_wins"]["plain"],
        "",
        payload["data_patterns_note"],
        "",
        "Cited events:",
        "",
    ]
    for event in payload["events"]:
        lines.append(f"- {event['name']} ({event['public_at']}): {event['source_title']} {event['source']}")
    lines.extend(["", "First EQ print in this panel:", ""])
    for row in payload["universe_first_print"]:
        lines.append(f"- {row['symbol']} ({row['name']}): {row['first_eq_print'] or 'not in the panel'}")
    lines.extend(["", "Results:", ""])
    for row in payload["variants"]:
        if row["hold"] in (1, 5, 10, 20) or row["sample_too_small_for_gate"] is False or row["pass"]:
            lines.append(f"- {row['plain']}")
    lines.extend(
        [
            "",
            "The pooled escalation list clears 30 trades. Each event by itself is 4 to 9 names, which is too small to stand alone. The gate was applied to the pool and was not lowered.",
            "Quiet days credit idle cash with Quantum Liquid Direct. A walk-forward window with no defence trade can be positive for that reason. The stock trades are seven cited escalations, not 39 separate crises.",
            "",
            "Trades by cited event, five-session hold:",
            "",
        ]
    )
    for row in payload["trades_per_event_hold5"]:
        if str(row["id"]).startswith("basket_rs_"):
            continue
        lines.append(f"- {row['name']}: {row['trades']} trades ({', '.join(row['symbols']) or 'none'})")
    if not payload["trades_per_event_hold5"]:
        lines.append("- None.")
    lines.extend(["", f"Enabled: {', '.join(payload['enabled']) if payload['enabled'] else 'none'}. A future escalation headline is for human review unless a variant above has passed.", ""])
    return "\n".join(lines)


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    raise TypeError(type(value).__name__)


def load_defence_shadow(root=None) -> dict:
    path = (root or artifact_dir()) / "strategy_gate_defence.json"
    if not path.exists():
        return {"status": "not_attached", "enabled": [], "passed": None, "tried": None}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable", "enabled": [], "passed": None, "tried": None}
    return {
        "status": "attached",
        "enabled": list(payload.get("enabled") or []),
        "passed": payload.get("passed"),
        "tried": payload.get("tried"),
        "trials": payload.get("trials"),
        "sample_note": payload.get("note"),
        "variants": [
            {
                "id": row["id"],
                "pass": row["pass"],
                "trades": row["trades"],
                "sample_too_small_for_gate": row["sample_too_small_for_gate"],
                "plain": row["plain"],
            }
            for row in payload.get("variants") or []
            if row.get("pass") or row.get("hold") in (1, 5, 10, 20)
        ],
    }


def fetch_headline_review() -> dict:
    """Public headlines only. A match is a review flag, not an order."""
    import httpx

    from setu.strategy.defence import review_headlines

    url = "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"
    try:
        response = httpx.get(url, timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
    except httpx.HTTPError as exc:
        return {"status": "unavailable", "error": exc.__class__.__name__, "flags": [], "auto_trade": False, "human_review": True}
    if response.status_code != 200 or "<item" not in response.text.lower():
        return {"status": "unavailable", "error": f"http_{response.status_code}", "flags": [], "auto_trade": False, "human_review": True}
    headlines = []
    chunks = response.text.split("<item")
    for chunk in chunks[1:]:
        title = _tag(chunk, "title")
        link = _tag(chunk, "link")
        published = _tag(chunk, "pubDate")
        if title:
            headlines.append({"title": title, "url": link, "published": published})
    flags = review_headlines(headlines)
    return {
        "status": "checked",
        "source": url,
        "headlines": len(headlines),
        "headlines_raw": headlines,
        "flags": flags,
        "auto_trade": False,
        "human_review": True,
    }


def _tag(chunk: str, name: str) -> str:
    start = chunk.lower().find(f"<{name}")
    if start < 0:
        return ""
    open_end = chunk.find(">", start)
    close = chunk.lower().find(f"</{name}>", open_end)
    if open_end < 0 or close < 0:
        return ""
    return chunk[open_end + 1 : close].replace("<![CDATA[", "").replace("]]>", "").strip()
