"""Record the open-time menu. Blocked signals are not added to the deflated Sharpe count."""

from __future__ import annotations

import json
from datetime import date, datetime

from setu.jobs.intraday_rescore import intraday_trial_count
from setu.paths import artifact_dir
from setu.research.enablement import MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.strategy.open_signals import BLOCKED
from setu.timeutil import now_ist


def run_open_signal_study(illustration: dict | None = None) -> dict:
    trials = intraday_trial_count()
    if trials != 717:
        raise RuntimeError(f"open-signal prior trial count drifted: {trials}")
    payload = {
        "generated_at": now_ist().isoformat(),
        "tried": 0,
        "passed": 0,
        "enabled": [],
        "trials": trials,
        "new_trials": 0,
        "min_trades": MIN_TRADES,
        "min_profit_factor": MIN_PROFIT_FACTOR,
        "min_deflated_sharpe": MIN_DEFLATED_SHARPE,
        "gate_relaxed": False,
        "blocked": list(BLOCKED),
        "cheapest_source": {
            "name": "Kite Connect historical candles",
            "price": "₹500 per app per month",
            "subscribed": False,
            "plain": (
                "NSE publishes the daily cash bhavcopy free. It does not publish a free historical minute file. "
                "The price already on file for a broker historical feed is Kite Connect at ₹500 a month. "
                "The free Personal plan excludes that history. Nothing was subscribed."
            ),
        },
        "illustration": illustration,
        "test_window_used": False,
        "note": (
            "Entry has to be after the opening window. The free tape has the 09:15 print and the close, and no print between them. "
            "Buying the opening print after reading it is not that entry. None of these signals was scored. The trial count is unchanged."
        ),
    }
    root = artifact_dir()
    (root / "strategy_gate_open.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_open.md").write_text(_markdown(payload), encoding="utf-8")
    return payload


def _markdown(payload: dict) -> str:
    lines = [
        "# Open-time signals",
        "",
        "Paper only. Nothing was enabled. The 2022 window was not loaded.",
        "",
        f"Tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}. New trials {payload['new_trials']}.",
        "",
        payload["note"],
        "",
        payload["cheapest_source"]["plain"],
        "",
        "Not scored:",
        "",
    ]
    for row in payload["blocked"]:
        lines.append(f"- {row['id']}: {row['plain']}")
    picture = payload.get("illustration") or {}
    if picture:
        lines.extend(["", f"## Illustration {picture.get('session') or ''}", "", picture.get("plain") or "", ""])
        for row in picture.get("names") or []:
            gap = row.get("gap")
            move = row.get("open_to_close")
            lines.append(
                f"- {row['symbol']}: previous close {row.get('previous_close')}, open {row.get('open')}, "
                f"gap {_pct(gap)}, later close {row.get('close')}, open-to-close {_pct(move)}. "
                f"Gap flag {row.get('gap_flag')}. Fill {row.get('fill')}. Auto trade {row.get('auto_trade')}."
            )
        lines.append("")
    lines.append("Enabled: none.")
    lines.append("")
    return "\n".join(lines)


def _pct(value) -> str:
    if value is None:
        return "—"
    return f"{float(value):.2%}"


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(type(value).__name__)
