"""Score every pre-declared event mapping. 2022 is not loaded.

A mapping times a holding period is one trial. A category pool is another
trial. Blocked families are not in the deflated-Sharpe count.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np

from setu.jobs.defence_study import _market, _simulate
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import TEST_START
from setu.strategy.defence import first_open_after
from setu.strategy.event_engine import BLOCKED, Mapping, assert_catalogue_before_2022, category_ids, mappings
from setu.strategy.variants import trial_count, variant_specs
from setu.timeutil import now_ist

# 44 earlier searches + 69 variants + 60 defence holds.
EVENT_PRIOR_TRIALS = trial_count(len(variant_specs())) + 60


def run_event_engine() -> dict:
    assert_catalogue_before_2022()
    if EVENT_PRIOR_TRIALS != 173:
        raise RuntimeError(f"prior trial count drifted: {EVENT_PRIOR_TRIALS}")
    frames, nifty, sessions = _market()
    if sessions[-1] >= TEST_START:
        raise RuntimeError("event panel includes the untouched test")
    catalogue = mappings()
    specs = _specs(catalogue)
    trials = EVENT_PRIOR_TRIALS + len(specs)
    from setu.jobs.downside_study import _cash_yield

    cash = _cash_yield(sessions)
    prepared = {item.id: _signals(item, frames, sessions) for item in catalogue}
    rows = []
    for index, spec in enumerate(specs, start=1):
        signals = _spec_signals(spec, prepared, catalogue)
        result = _score(spec, signals, frames, nifty, sessions, cash, trials)
        rows.append(result)
        if index % 40 == 0 or index == len(specs):
            print(f"event {index}/{len(specs)} {spec['id']} trades {result['trades']} pass {result['pass']}", flush=True)
    enabled = [row["id"] for row in rows if row["pass"]]
    enabled_categories = sorted({row["category"] for row in rows if row["pass"] and row["kind"] == "pool"})
    payload = {
        "generated_at": now_ist().isoformat(),
        "tried": len(specs),
        "passed": len(enabled),
        "enabled": enabled,
        "enabled_categories": enabled_categories,
        "trials": trials,
        "prior_trials": EVENT_PRIOR_TRIALS,
        "min_trades": MIN_TRADES,
        "gate_relaxed": False,
        "blocked": list(BLOCKED),
        "mappings": [
            {
                "id": item.id,
                "category": item.category,
                "side": item.side,
                "description": item.description,
                "symbols": list(item.symbols),
                "events": [event.id for event in item.events],
            }
            for item in catalogue
        ],
        "variants": rows,
        "test_window_used": False,
        "note": (
            "Benefit lists are the long book. Hurt lists are also bought, because the book cannot short, and each of those buys is a trial. "
            "Entry is the first open after the public timestamp. Names must already be listed and liquid. "
            "Holds of 1 to 20 sessions are separate trials. The 30-trade line was not lowered."
        ),
    }
    _write(payload)
    print(f"event passed {len(enabled)} categories {enabled_categories} tried {len(specs)} trials {trials}", flush=True)
    return payload


def _specs(catalogue: tuple[Mapping, ...]) -> list[dict]:
    rows = []
    for item in catalogue:
        for hold in range(1, 21):
            rows.append({"id": f"event_{item.id}_h{hold}", "kind": "mapping", "mapping": item.id, "category": item.category, "side": item.side, "hold": hold})
    for category in category_ids():
        for hold in range(1, 21):
            rows.append({"id": f"event_pool_{category}_h{hold}", "kind": "pool", "mapping": "", "category": category, "side": "benefit", "hold": hold})
    return rows


def _signals(mapping: Mapping, frames, sessions) -> list[dict]:
    out = []
    for event in mapping.events:
        entry = first_open_after(sessions, event.public_at)
        if entry is None:
            continue
        place = sessions.index(entry) if entry in sessions else -1
        if place <= 0:
            continue
        signal_day = sessions[place - 1]
        names, _skipped = _mapped_names(mapping.symbols, frames, signal_day, entry)
        out.append({"id": event.id, "name": event.name, "entry": entry, "signal_day": signal_day, "names": names})
    return out


def _mapped_names(symbols, frames, signal_day, entry):
    from setu.strategy.defence import liquid_on

    names = []
    skipped = []
    for symbol in symbols:
        frame = frames.get(symbol)
        if frame is None or signal_day not in frame.index:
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


def _spec_signals(spec, prepared, catalogue) -> list[dict]:
    if spec["kind"] == "mapping":
        return prepared[spec["mapping"]]
    benefit = [item.id for item in catalogue if item.category == spec["category"] and item.side == "benefit"]
    rows = []
    for identity in benefit:
        rows.extend(prepared[identity])
    return rows


def _score(spec, signals, frames, nifty, sessions, cash, trials) -> dict:
    book = _simulate(signals, frames, nifty, sessions, spec["hold"], cash, 1_000_000.0)
    metrics = book["metrics"]
    gate = evaluate_candidate(book["equity"], metrics, book["walk"], cash, trials)
    trades = int(metrics.get("trades") or 0)
    too_small = trades < MIN_TRADES
    per_event = {}
    for row in book["by_event"]:
        per_event[row["id"]] = row["trades"]
    return {
        "id": spec["id"],
        "kind": spec["kind"],
        "mapping": spec["mapping"],
        "category": spec["category"],
        "side": spec["side"],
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
        "events_used": book["events_used"],
        "trades_by_event": per_event,
        "plain": _plain(spec, trades, too_small, gate, metrics),
    }


def _plain(spec, trades, too_small, gate, metrics) -> str:
    state = "PASS" if gate.get("pass") else "FAIL"
    size = " Sample is too small for the 30-trade gate." if too_small else ""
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
    (root / "strategy_gate_events.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_events.md").write_text(_markdown(payload), encoding="utf-8")


def _markdown(payload: dict) -> str:
    lines = [
        "# Event engine",
        "",
        "Paper only. Window through 2021-12-31. Nothing from 2022 was loaded.",
        "",
        f"Tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}.",
        "The 30-trade hurdle was not lowered. A hold that passed an earlier, smaller trial count does not stay passed at this count.",
        "",
        payload["note"],
        "",
        "Not scored:",
        "",
    ]
    for row in payload["blocked"]:
        lines.append(f"- {row['id']}: {row['plain']}")
    lines.extend(["", "Mappings, fixed before the run:", ""])
    for row in payload["mappings"]:
        lines.append(f"- {row['id']} ({row['category']}, {row['side']}): {row['description']} Symbols: {', '.join(row['symbols'])}. Events: {', '.join(row['events'])}.")
    lines.extend(["", "Category pools at 1, 5, 10 and 20 sessions, plus any pass:", ""])
    for row in payload["variants"]:
        show = row["kind"] == "pool" and row["hold"] in (1, 5, 10, 20)
        if show or row["pass"]:
            lines.append(f"- {row['plain']}")
    lines.extend(["", "Mapping results at a 5-session hold:", ""])
    for row in payload["variants"]:
        if row["kind"] == "mapping" and row["hold"] == 5:
            detail = ", ".join(f"{key} {value}" for key, value in sorted(row["trades_by_event"].items()))
            lines.append(f"- {row['plain']} By event: {detail or 'none'}.")
    lines.extend(["", f"Enabled ids: {', '.join(payload['enabled']) if payload['enabled'] else 'none'}.", f"Enabled categories for a paper order: {', '.join(payload['enabled_categories']) if payload['enabled_categories'] else 'none'}. Other headline tags are review flags.", ""])
    return "\n".join(lines)


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    raise TypeError(type(value).__name__)


def load_event_shadow(root=None) -> dict:
    path = (root or artifact_dir()) / "strategy_gate_events.json"
    if not path.exists():
        return {"status": "not_attached", "enabled": [], "enabled_categories": [], "passed": None, "tried": None}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable", "enabled": [], "enabled_categories": [], "passed": None, "tried": None}
    highlights = [
        {"id": row["id"], "pass": row["pass"], "trades": row["trades"], "sample_too_small_for_gate": row["sample_too_small_for_gate"], "plain": row["plain"]}
        for row in payload.get("variants") or []
        if row.get("pass") or (row.get("kind") == "pool" and row.get("hold") in (1, 5, 10, 20)) or (row.get("kind") == "mapping" and row.get("hold") == 5)
    ]
    return {
        "status": "attached",
        "enabled": list(payload.get("enabled") or []),
        "enabled_categories": list(payload.get("enabled_categories") or []),
        "passed": payload.get("passed"),
        "tried": payload.get("tried"),
        "trials": payload.get("trials"),
        "highlights": highlights,
        "blocked": payload.get("blocked") or [],
    }


def apply_headline_flags(flags: list[dict], enabled_categories: list[str]) -> list[dict]:
    """A headline can arm a paper order only for a category that passed."""
    out = []
    allowed = set(enabled_categories)
    for flag in flags:
        categories = list(flag.get("categories") or [])
        passed = [item for item in categories if item in allowed]
        out.append({**flag, "passed_categories": passed, "auto_trade": bool(passed), "human_review": not bool(passed)})
    return out
