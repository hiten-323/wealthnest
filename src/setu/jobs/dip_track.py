"""Unproven paper track for three dip rules that failed the deflated Sharpe test.

This is not a passed strategy. It does not add a trial. It does not send an order.
The ₹500 pilot is a different ledger.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx
import numpy as np

from setu.data.bhav_history import iter_weekdays
from setu.data.bhavcopy import _BROWSER
from setu.data.calendar import next_trading_day, previous_trading_day
from setu.jobs.acquire import cache_dir
from setu.jobs.dip_study import _hist_rows, _locate, _udiff_rows
from setu.paths import artifact_dir
from setu.strategy.costs import CostSchedule, trade_costs
from setu.strategy.dips import HOLDS, JUMP, SYMBOLS, jump, signals, stcg_tax
from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER
from setu.strategy.variants import round_trip_pnl
from setu.timeutil import now_ist

LEDGER_NAME = "paper_dip_ledger.json"
TRACK_CAPITAL = 25_000.0
TRACK_RULES = (
    ("dip_5_hold_20", "dip_5"),
    ("dip_3_hold_20", "dip_3"),
    ("pullback_50_hold_20", "pullback_50"),
)
SECTOR_INDEXES = ("Nifty Bank", "Nifty IT", "Nifty FMCG", "Nifty Pharma", "Nifty 50")
_WARM_START = date(2025, 1, 2)


def track_label() -> dict:
    return {
        "label": "unproven_paper_tracking",
        "gate_passed": False,
        "strategy_passed": False,
        "live_order_sent": False,
        "leverage": False,
        "starting_balance": TRACK_CAPITAL,
        "variants": [rule for rule, _entry in TRACK_RULES],
        "new_trials": 0,
        "note": (
            "These three variants failed only the deflated Sharpe test. "
            "This forward book is unproven paper tracking. It is not a passed strategy."
        ),
    }


def choose_signals(fired: dict[str, set[str]]) -> list[dict]:
    """One rule per name. The stricter dip wins over the wider dip, then the pullback."""
    chosen = []
    for symbol in SYMBOLS:
        hits = fired.get(symbol) or set()
        for rule, entry in TRACK_RULES:
            if entry in hits:
                chosen.append({"symbol": symbol, "rule": rule, "entry": entry})
                break
    return chosen


def run_dip_track(as_of: date, official_rows: list[dict] | None = None, root: Path | None = None) -> dict:
    """Update the ₹25,000 book. Without today's official rows, signals stay pending."""
    root = root or artifact_dir()
    ledger = _load(root)
    if official_rows is None:
        _refresh_pending(ledger, as_of)
    else:
        _apply_official_day(ledger, as_of, official_rows)
    ledger["updated_at"] = now_ist().isoformat()
    ledger["live_order_sent"] = False
    ledger["gate_passed"] = False
    _save(root, ledger)
    return _snapshot(ledger)


def sector_moves(day: date, prior: date | None = None) -> dict:
    """Official index closes. A missing file is not filled in."""
    prior = prior or previous_trading_day(day)
    today = _index_closes(day)
    yesterday = _index_closes(prior)
    rows = []
    for name in SECTOR_INDEXES:
        if name == "Nifty 50" and name not in today and "CNX Nifty" in today:
            left, right = today.get("CNX Nifty"), yesterday.get("CNX Nifty") or yesterday.get(name)
            label = "Nifty 50"
        else:
            left, right = today.get(name), yesterday.get(name)
            label = name
        change = None
        if left is not None and right not in (None, 0):
            change = left / right - 1.0
        rows.append({"index": label, "close": left, "prior_close": right, "change": change})
    return {
        "session": day.isoformat(),
        "prior_session": prior.isoformat(),
        "status": "official" if today else "index_file_unreadable",
        "rows": rows,
        "note": "Index closes are levels, not a constituent list. A name was not assigned to a sector from an undated membership file.",
    }


def render_dip_section(record: dict) -> list[str]:
    snap = record.get("dip_track") or {}
    if not snap or snap.get("status") == "not_started":
        return []
    lines = [
        "",
        "## Dip track, ₹25,000, unproven",
        "",
        snap.get("note") or track_label()["note"],
        "",
        f"Gate passed: {snap.get('gate_passed')}. Live order sent: {snap.get('live_order_sent')}. New trials: {snap.get('new_trials', 0)}.",
        f"Cash {snap.get('cash')}. Open positions {len(snap.get('positions') or [])}.",
        "",
    ]
    lines.append("Signals:")
    signals_now = snap.get("signals") or []
    if not signals_now:
        lines.append("- None.")
    for row in signals_now:
        lines.append(
            f"- {row.get('symbol')} {row.get('rule')} from the {row.get('signal_session')} close. "
            f"Entry session {row.get('entry_session')}. Status {row.get('status')}."
        )
    lines.extend(["", "Exits today:", ""])
    exits = snap.get("exits_today") or []
    if not exits:
        lines.append("- None.")
    for row in exits:
        lines.append(
            f"- {row.get('symbol')} {row.get('rule')}: cost P&L ₹{row.get('pnl_after_costs')}, "
            f"tax ₹{row.get('tax')}, net ₹{row.get('net')}. DP is inside the cost."
        )
    lines.append(f"Running balance ₹{snap.get('balance')}.")
    gainers = [
        row.get("symbol")
        for row in ((record.get("gainers") or {}).get("close_to_close") or [])
        if row.get("exchange") == "NSE"
    ]
    armed = {row.get("symbol") for row in signals_now if row.get("status") != "already_open"}
    flagged = [symbol for symbol in gainers if symbol in armed]
    lines.extend(
        [
            "",
            "Pre-open flags versus today's NSE gainers:",
            f"- Dip signals that could be known before the open: {', '.join(sorted(armed)) or 'none'}.",
            f"- Top NSE gainers also on that list: {', '.join(flagged) or 'none'}.",
            "- The opening gap and the early-volume window are not scored. They could not flag a name before the opening print.",
            "",
        ]
    )
    sectors = record.get("sectors") or {}
    if sectors:
        lines.extend(["## Sector indexes", "", sectors.get("note") or "", ""])
        if sectors.get("status") != "official":
            lines.append(f"- {sectors.get('status')}. No move was invented.")
        for row in sectors.get("rows") or []:
            change = row.get("change")
            shown = "—" if change is None else f"{change:.2%}"
            lines.append(f"- {row.get('index')}: close {row.get('close')}, prior close {row.get('prior_close')}, change {shown}.")
        lines.append("")
    return lines


def _refresh_pending(ledger: dict, as_of: date) -> None:
    signal_day = previous_trading_day(as_of)
    sessions, frames = _frames(signal_day, ledger.get("bars"))
    if not sessions or sessions[-1] != signal_day:
        ledger["signals"] = []
        ledger["signal_gap"] = f"no official bar for {signal_day.isoformat()}"
        return
    ledger["signal_gap"] = None
    pending = []
    held = {row["symbol"] for row in ledger.get("positions") or []}
    for item in _signals_on_last(sessions, frames):
        status = "already_open" if item["symbol"] in held else "pending_official_open"
        pending.append({**item, "signal_session": signal_day.isoformat(), "entry_session": as_of.isoformat(), "status": status})
    ledger["signals"] = pending
    ledger["last_signal_session"] = signal_day.isoformat()


def _apply_official_day(ledger: dict, day: date, official_rows: list[dict]) -> None:
    if day.isoformat() in set(ledger.get("processed_sessions") or []):
        _refresh_pending_after_close(ledger, day, official_rows)
        return
    prints = _official_map(official_rows)
    cash = float(ledger["cash"])
    positions = list(ledger.get("positions") or [])
    exits = []
    still = []
    schedule = CostSchedule()
    for position in positions:
        position["sessions_held"] = int(position["sessions_held"]) + 1
        if position["sessions_held"] < HOLDS["hold_20"]:
            still.append(position)
            continue
        bar = prints.get(position["symbol"])
        if bar is None or bar["close"] is None:
            position["exit_gap"] = "official_close_missing"
            still.append(position)
            continue
        cash, closed = _exit_position(position, bar["close"], day, cash, schedule)
        exits.append(closed)
    filled = []
    seen = {row["symbol"] for row in still}
    for signal in list(ledger.get("signals") or []):
        if signal.get("entry_session") != day.isoformat() or signal.get("status") == "already_open":
            continue
        if signal["symbol"] in seen:
            signal["status"] = "already_open"
            continue
        status, position = decide_fill(signal, prints.get(signal["symbol"]), cash, seen, schedule, day)
        signal["status"] = status
        if position is None:
            continue
        cash -= position["outlay"]
        still.append(position["position"])
        seen.add(signal["symbol"])
        signal["qty"] = position["position"]["qty"]
        signal["fill"] = position["fill"]
        filled.append(signal)
    ledger["cash"] = cash
    ledger["positions"] = still
    ledger["exits_today"] = exits
    ledger["fills_today"] = filled
    ledger.setdefault("processed_sessions", []).append(day.isoformat())
    ledger["balance"] = _marked(cash, still, prints)
    _remember_bars(ledger, day, prints)
    _refresh_pending_after_close(ledger, day, official_rows)


def _refresh_pending_after_close(ledger: dict, day: date, official_rows: list[dict]) -> None:
    sessions, frames = _frames(previous_trading_day(day), ledger.get("bars"))
    sessions, frames = _overlay(sessions, frames, day, official_rows)
    if not sessions or sessions[-1] != day:
        return
    nxt = next_trading_day(day)
    held = {row["symbol"] for row in ledger.get("positions") or []}
    pending = []
    for item in _signals_on_last(sessions, frames):
        status = "already_open" if item["symbol"] in held else "pending_official_open"
        pending.append({**item, "signal_session": day.isoformat(), "entry_session": nxt.isoformat(), "status": status})
    ledger["signals"] = pending
    ledger["last_signal_session"] = day.isoformat()


def _signals_on_last(sessions, frames) -> list[dict]:
    if not sessions:
        return []
    fired: dict[str, set[str]] = {}
    closes = {}
    for symbol in SYMBOLS:
        frame = frames[symbol]
        flags = signals(frame["close"], frame["high"], frame["low"])
        last = len(sessions) - 1
        if jump(frame["close"], frame["prev"], last):
            continue
        liquid = _liquid(frame["turnover"], last)
        if not liquid:
            continue
        hits = {entry for _rule, entry in TRACK_RULES if bool(flags[entry][last])}
        if hits:
            fired[symbol] = hits
            closes[symbol] = float(frame["close"][last])
    chosen = []
    for row in choose_signals(fired):
        chosen.append({**row, "signal_close": closes.get(row["symbol"]), "live_order_sent": False})
    return chosen


def _liquid(turnover: np.ndarray, index: int) -> bool:
    if index < 19:
        return False
    window = turnover[index - 19 : index + 1]
    if not np.isfinite(window).all():
        return False
    return float(np.median(window)) >= MIN_MEDIAN_TURNOVER


def _frames(last: date, saved: dict | None = None):
    dates = []
    bags = []
    for day in iter_weekdays(_WARM_START, last):
        bag = _bag(day, saved)
        if bag is None:
            continue
        bags.append(bag)
        dates.append(day)
    frames = {}
    for symbol in SYMBOLS:
        columns = {name: np.full(len(dates), np.nan) for name in ("open", "high", "low", "close", "prev", "turnover")}
        for index, rows in enumerate(bags):
            item = rows.get(symbol)
            if item is None:
                continue
            for name in columns:
                columns[name][index] = item[name]
        frames[symbol] = columns
    return dates, frames


def _bag(day: date, saved: dict | None = None):
    """One session of the three names. A remembered official print covers a missing zip."""
    bhav_root = cache_dir() / "nse_bhav_cm"
    udiff_root = cache_dir() / "nse_udiff_cm"
    path, kind = _locate(bhav_root, udiff_root, day)
    if path is not None:
        return _hist_rows(path) if kind == "hist" else _udiff_rows(path)
    remembered = (saved or {}).get(day.isoformat())
    return remembered or None


def _remember_bars(ledger: dict, day: date, prints: dict[str, dict]) -> None:
    kept = {}
    for symbol, bar in prints.items():
        kept[symbol] = {name: bar.get(name) for name in ("open", "high", "low", "close", "prev", "turnover")}
    ledger.setdefault("bars", {})[day.isoformat()] = kept


def _overlay(sessions, frames, day: date, official_rows: list[dict]):
    prints = _official_map(official_rows)
    if day in sessions:
        index = sessions.index(day)
    else:
        sessions = [*sessions, day]
        index = len(sessions) - 1
        for symbol in SYMBOLS:
            for name in frames[symbol]:
                frames[symbol][name] = np.append(frames[symbol][name], np.nan)
    for symbol, bar in prints.items():
        frame = frames[symbol]
        for name in ("open", "high", "low", "close", "prev", "turnover"):
            if bar[name] is not None:
                frame[name][index] = bar[name]
    return sessions, frames


def _official_map(rows: list[dict]) -> dict[str, dict]:
    out = {}
    for row in rows:
        if row.get("exchange") not in {None, "NSE"}:
            continue
        if str(row.get("series") or "EQ").upper() not in {"EQ", ""}:
            continue
        symbol = str(row.get("symbol") or "").upper()
        if symbol not in SYMBOLS:
            continue
        out[symbol] = {
            "open": _num(row.get("open")),
            "high": _num(row.get("high")),
            "low": _num(row.get("low")),
            "close": _num(row.get("close")),
            "prev": _num(row.get("prev_close") if "prev_close" in row else row.get("prev")),
            "turnover": _num(row.get("turnover_inr") if "turnover_inr" in row else row.get("turnover")),
        }
    return out


def _exit_position(position, raw_exit: float, day: date, cash: float, schedule: CostSchedule):
    result = round_trip_pnl(position["raw_entry"], raw_exit, position["qty"], schedule)
    tax = stcg_tax(result["pnl"], day)
    sell_costs = result["costs"] - position["buy_costs"]
    cash += position["qty"] * result["sell_px"] - sell_costs - tax
    return cash, {
        "symbol": position["symbol"],
        "rule": position["rule"],
        "exit_session": day.isoformat(),
        "pnl_after_costs": result["pnl"],
        "tax": tax,
        "net": result["pnl"] - tax,
        "dp_inr": schedule.dp_charge_inr,
        "live_order_sent": False,
    }


def decide_fill(signal: dict, bar: dict | None, cash: float, held: set[str], schedule: CostSchedule, day: date):
    """Paper fill at the official open. A missing print is not a guessed price."""
    if signal["symbol"] in held:
        return "already_open", None
    if bar is None or bar.get("open") is None or bar.get("prev") is None or bar["prev"] <= 0:
        return "official_open_missing", None
    if abs(bar["open"] / bar["prev"] - 1.0) > JUMP:
        return "set_aside_jump", None
    qty, buy_costs, buy_px = _qty(bar["open"], cash, schedule)
    if qty < 1:
        return "unaffordable", None
    return "filled_paper", {
        "outlay": buy_px * qty + buy_costs,
        "fill": buy_px,
        "position": {
            "symbol": signal["symbol"],
            "rule": signal["rule"],
            "entry_session": day.isoformat(),
            "raw_entry": bar["open"],
            "qty": qty,
            "buy_costs": buy_costs,
            "sessions_held": 1,
            "live_order_sent": False,
        },
    }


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


def _marked(cash: float, positions: list[dict], prints: dict[str, dict]) -> float:
    marked = cash
    for position in positions:
        bar = prints.get(position["symbol"]) or {}
        price = bar.get("close")
        if price:
            marked += position["qty"] * float(price)
    return marked


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(number) or number < 0:
        return None
    return number


def _index_closes(day: date) -> dict[str, float]:
    stamp = day.strftime("%d%m%Y")
    url = f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{stamp}.csv"
    try:
        response = httpx.get(url, headers=_BROWSER, timeout=30, follow_redirects=True)
    except httpx.HTTPError:
        return {}
    if response.status_code != 200 or response.content[:1] == b"<":
        return {}
    text = response.content.decode("utf-8", "replace")
    return parse_index_closes(text)


def parse_index_closes(text: str) -> dict[str, float]:
    out = {}
    for line in text.splitlines()[1:]:
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 6 or parts[0] not in set(SECTOR_INDEXES) | {"CNX Nifty"}:
            continue
        try:
            out[parts[0]] = float(parts[5])
        except ValueError:
            continue
    return out


def _new() -> dict:
    base = track_label()
    base.update(
        {
            "cash": TRACK_CAPITAL,
            "balance": TRACK_CAPITAL,
            "positions": [],
            "signals": [],
            "exits_today": [],
            "fills_today": [],
            "processed_sessions": [],
            "signal_gap": None,
        }
    )
    return base


def _snapshot(ledger: dict) -> dict:
    return {
        "status": "tracking",
        "label": ledger["label"],
        "gate_passed": False,
        "strategy_passed": False,
        "live_order_sent": False,
        "leverage": False,
        "new_trials": 0,
        "note": ledger["note"],
        "cash": ledger.get("cash"),
        "balance": ledger.get("balance"),
        "positions": ledger.get("positions") or [],
        "signals": ledger.get("signals") or [],
        "exits_today": ledger.get("exits_today") or [],
        "fills_today": ledger.get("fills_today") or [],
        "last_signal_session": ledger.get("last_signal_session"),
        "signal_gap": ledger.get("signal_gap"),
        "variants": ledger.get("variants"),
    }


def _load(root: Path) -> dict:
    path = root / LEDGER_NAME
    if not path.exists():
        return _new()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _new()
    payload["gate_passed"] = False
    payload["live_order_sent"] = False
    return payload


def _save(root: Path, ledger: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / LEDGER_NAME).write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    (root / "paper_dip_latest.md").write_text(_markdown(ledger), encoding="utf-8")


def _markdown(ledger: dict) -> str:
    lines = [
        "# Dip track",
        "",
        ledger["note"],
        "",
        f"Cash {ledger.get('cash')}. Balance {ledger.get('balance')}. Gate passed: false. Live order sent: false.",
        "",
        "## Signals",
        "",
    ]
    if not ledger.get("signals"):
        lines.append("None.")
    for row in ledger.get("signals") or []:
        lines.append(
            f"- {row.get('symbol')} {row.get('rule')} signal {row.get('signal_session')} "
            f"entry {row.get('entry_session')} status {row.get('status')} close {row.get('signal_close')}."
        )
    lines.extend(["", "## Positions", ""])
    if not ledger.get("positions"):
        lines.append("None.")
    for row in ledger.get("positions") or []:
        lines.append(f"- {row.get('symbol')} {row.get('rule')} from {row.get('entry_session')} qty {row.get('qty')} held {row.get('sessions_held')}.")
    lines.append("")
    return "\n".join(lines)
