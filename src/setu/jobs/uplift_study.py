"""Gate the runnable uplift catalysts. Blocked ones are not trials.

Hold is five sessions, fixed before the run. Each single and each
pre-declared combination is one trial.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np

from setu.jobs.defence_study import _simulate
from setu.jobs.downside_study import _cash_yield
from setu.jobs.event_study import EVENT_PRIOR_TRIALS, _specs
from setu.jobs.variant_study import _features
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, VALIDATION_END, VALIDATION_START
from setu.strategy.event_engine import mappings
from setu.strategy.uplift import (
    BLOCKED,
    HOLD_SESSIONS,
    SINGLES,
    apply_screens,
    assert_panel_before_test,
    high_breakout_signal,
    hold_path_ok,
    liquid_mask,
    ma_reclaim_signal,
    rs_rank_signal,
    scored_ids,
    volume_delivery_signal,
    weight_for,
)
from setu.timeutil import now_ist


def prior_trials() -> int:
    """Every scored search already on disk, including the event engine."""
    if EVENT_PRIOR_TRIALS != 173:
        raise RuntimeError(f"prior trial count drifted: {EVENT_PRIOR_TRIALS}")
    total = EVENT_PRIOR_TRIALS + len(_specs(mappings()))
    if total != 573:
        raise RuntimeError(f"event trial count drifted: {total}")
    return total


def run_uplift() -> dict:
    dates, _symbols, features = _features()
    assert_panel_before_test(dates)
    masks = _masks(features)
    sessions = list(dates)
    cash = _cash_yield(sessions)
    frames = {}
    nifty = features_as_nifty(features, sessions)
    trials = prior_trials() + len(scored_ids())
    rows = []
    for index, identity in enumerate(scored_ids(), start=1):
        signal = _combine(identity, masks)
        book = _book(identity, signal, features, sessions, cash, frames, nifty)
        metrics = book["metrics"]
        gate = evaluate_candidate(book["equity"], metrics, book["walk"], cash, trials)
        trades = int(metrics.get("trades") or 0)
        passed = bool(gate["pass"])
        _require_finite(identity, trades, metrics)
        weight = weight_for(identity, passed, metrics.get("avg_trade_pnl"))
        rows.append(
            {
                "id": identity,
                "kind": "single" if identity in SINGLES else "combination",
                "pass": passed,
                "weight": weight,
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
                "plain": _plain(identity, passed, trades, metrics),
            }
        )
        print(f"uplift {index}/{len(scored_ids())} {identity} trades {trades} pass {passed}", flush=True)
    enabled = [row["id"] for row in rows if row["pass"]]
    weights = {row["id"]: row["weight"] for row in rows if row["kind"] == "single"}
    payload = {
        "generated_at": now_ist().isoformat(),
        "tried": len(rows),
        "passed": len(enabled),
        "enabled": enabled,
        "trials": trials,
        "prior_trials": EVENT_PRIOR_TRIALS,
        "hold_sessions": HOLD_SESSIONS,
        "min_trades": MIN_TRADES,
        "gate_relaxed": False,
        "weights": weights,
        "blocked": list(BLOCKED),
        "variants": rows,
        "test_window_used": False,
        "note": (
            "One name per session, the strongest score among names where the catalyst fired. "
            "The fill is the next open. The exit is the open five sessions later. "
            "The standing liquidity floor is a 20-session median turnover of ₹5,00,000, known at the signal close. It was not searched. "
            "A single catalyst weighs its own after-cost average trade only when it passed. A fail weighs zero. "
            "Combinations are trials, not extra weights. A price jump was not read as a bonus or a split. "
            "A name whose entry open, exit open, or a close during the hold is missing is skipped, and the next name on that day's score is used."
        ),
    }
    _write(payload)
    print(f"uplift passed {len(enabled)} tried {len(rows)} trials {trials}", flush=True)
    return payload


def _masks(features: dict) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    allowed = apply_screens(np.ones(features["base_ok"].shape, dtype=bool), features["base_ok"], features["median_turnover"])
    if not np.array_equal(allowed, features["base_ok"] & liquid_mask(features["median_turnover"])):
        raise RuntimeError("liquidity screen drifted")
    high = apply_screens(high_breakout_signal(features["close"]), features["base_ok"], features["median_turnover"])
    volume = apply_screens(
        volume_delivery_signal(features["volume"], features["delivery"], features["close"], features["prev"]),
        features["base_ok"],
        features["median_turnover"],
    )
    rank = rs_rank_signal(features["close"], features["nifty_close"], allowed)
    reclaim = apply_screens(ma_reclaim_signal(features["close"], features["prev"]), features["base_ok"], features["median_turnover"])
    bulk = apply_screens(features["buy"], features["base_ok"], features["median_turnover"])
    high_score = features["close"] / pd_prior_high(features["close"])
    volume_score = features["volume"] / np.maximum(prior_median(features["volume"]), 1e-9)
    return {
        "high_breakout": (high, high_score),
        "volume_delivery": (volume, volume_score),
        "rs_rank": (rank, features["stock_return"]),
        "ma_reclaim": (reclaim, features["stock_return"]),
        "bulk_buyer": (bulk, features["stock_return"]),
    }


def pd_prior_high(close: np.ndarray) -> np.ndarray:
    import pandas as pd

    return pd.DataFrame(close).rolling(252).max().shift(1).to_numpy()


def prior_median(volume: np.ndarray) -> np.ndarray:
    from setu.strategy.variants import prior_rolling_median

    return prior_rolling_median(volume, 20)


def _combine(identity: str, masks: dict) -> tuple[np.ndarray, np.ndarray]:
    if identity == "all_five":
        parts = list(SINGLES)
    elif identity in SINGLES:
        parts = [identity]
    else:
        parts = identity.split("__")
    signal = np.ones(masks[parts[0]][0].shape, dtype=bool)
    score = np.zeros(signal.shape)
    for part in parts:
        flag, part_score = masks[part]
        signal = signal & flag
        score = score + np.nan_to_num(part_score, nan=0.0)
    return signal, score


def _book(identity: str, signal_score, features, sessions, cash, frames: dict, nifty) -> dict:
    signal, score = signal_score
    symbols = features["symbols"]
    chosen_signals = []
    for index in range(1, len(sessions)):
        entry = sessions[index]
        if entry < VALIDATION_START or entry > VALIDATION_END:
            continue
        column = _pick_column(signal[index - 1], score[index - 1], features, index)
        if column is None:
            continue
        chosen_signals.append(
            {
                "id": identity,
                "name": identity,
                "entry": entry,
                "signal_day": sessions[index - 1],
                "names": [symbols[column]],
            }
        )
    needed = {row["names"][0] for row in chosen_signals}
    _ensure_frames(frames, features, sessions, needed)
    return _simulate(chosen_signals, frames, nifty, sessions, HOLD_SESSIONS, cash, GATE_CAPITAL)


def _pick_column(signal_row: np.ndarray, score_row: np.ndarray, features, entry_index: int) -> int | None:
    cols = np.flatnonzero(signal_row)
    if len(cols) == 0:
        return None
    values = score_row[cols]
    rank = np.where(np.isfinite(values), -values, np.inf)
    for pick in np.argsort(rank, kind="stable"):
        column = int(cols[int(pick)])
        if hold_path_ok(features["open"][:, column], features["close"][:, column], entry_index, HOLD_SESSIONS):
            return column
    return None


def _ensure_frames(frames: dict, features, sessions, needed: set[str]) -> None:
    """The shared simulator looks up OHLC by symbol. Build a frame only for a name that was chosen."""
    import pandas as pd

    missing = [symbol for symbol in needed if symbol not in frames]
    if not missing:
        return
    places = {symbol: index for index, symbol in enumerate(features["symbols"])}
    index = pd.Index(sessions)
    for symbol in missing:
        column = places[symbol]
        frames[symbol] = pd.DataFrame(
            {
                "open": features["open"][:, column],
                "high": features["high"][:, column],
                "low": features["low"][:, column],
                "close": features["close"][:, column],
                "prev_close": features["prev"][:, column],
                "turnover": features["turnover"][:, column],
            },
            index=index,
        )


def features_as_nifty(features, sessions):
    import pandas as pd

    return pd.DataFrame({"close": features["nifty_close"]}, index=pd.Index(sessions))


def _require_finite(identity: str, trades: int, metrics: dict) -> None:
    net = metrics.get("net_return")
    if net is None or not np.isfinite(float(net)):
        raise RuntimeError(f"{identity} account net is not finite")
    if not trades:
        return
    average = metrics.get("avg_trade_pnl")
    if average is None or not np.isfinite(float(average)):
        raise RuntimeError(f"{identity} average trade is not finite")


def _plain(identity: str, passed: bool, trades: int, metrics: dict) -> str:
    state = "PASS" if passed else "FAIL"
    small = " Sample is too small for the 30-trade gate." if trades < MIN_TRADES else ""
    return (
        f"{identity}: {state}. Trades {trades}. Profit factor {_fmt(metrics.get('profit_factor'))}. "
        f"Average trade ₹{_fmt(metrics.get('avg_trade_pnl'))}. Account net {_fmt(metrics.get('net_return'))}.{small}"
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
    (root / "strategy_gate_uplift.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_uplift.md").write_text(_markdown(payload), encoding="utf-8")


def _markdown(payload: dict) -> str:
    lines = [
        "# Uplift catalysts",
        "",
        "Paper only. Window through 2021-12-31. Nothing from 2022 was loaded.",
        "",
        f"Tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}.",
        f"Hold is {payload['hold_sessions']} sessions, fixed before the run. The 30-trade hurdle was not lowered.",
        "",
        payload["note"],
        "",
        "Blocked for lack of data:",
        "",
    ]
    for row in payload["blocked"]:
        lines.append(f"- {row['id']}: {row['plain']}")
    lines.extend(["", "Scored:", ""])
    for row in payload["variants"]:
        lines.append(f"- {row['plain']}")
    weights = payload.get("weights") or {}
    lines.extend(["", "Weights used on the daily score (rupees of own after-cost average trade, else zero):", ""])
    for name, weight in weights.items():
        lines.append(f"- {name}: {weight}")
    lines.extend(["", f"Enabled: {', '.join(payload['enabled']) if payload['enabled'] else 'none'}.", ""])
    return "\n".join(lines)


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, (np.integer,)):
        return value.item()
    raise TypeError(type(value).__name__)


def load_uplift_shadow(root=None) -> dict:
    path = (root or artifact_dir()) / "strategy_gate_uplift.json"
    if not path.exists():
        return {"status": "not_attached", "enabled": [], "passed": None, "tried": None, "weights": {}, "blocked": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable", "enabled": [], "passed": None, "tried": None, "weights": {}, "blocked": []}
    return {
        "status": "attached",
        "enabled": list(payload.get("enabled") or []),
        "passed": payload.get("passed"),
        "tried": payload.get("tried"),
        "trials": payload.get("trials"),
        "weights": payload.get("weights") or {},
        "blocked": payload.get("blocked") or [],
        "variants": [
            {"id": row["id"], "kind": row.get("kind"), "pass": row["pass"], "plain": row["plain"]}
            for row in payload.get("variants") or []
        ],
    }
