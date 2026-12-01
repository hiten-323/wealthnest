"""Gate the pre-declared gainer rules. Blocked sources are not trials.

The label is the next session's top-gainer list. The feature is the prior close.
Every runnable rule is one trial. A conjunction is added only when the
pre-declared stability rule selects at least two non-price features.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise, walk_forward
from setu.jobs.downside_study import _cash_yield
from setu.jobs.uplift_study import prior_trials
from setu.jobs.variant_study import _features
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, VALIDATION_END, VALIDATION_START
from setu.strategy.costs import CostSchedule, execution_drag_rate, trade_costs
from setu.strategy.gainer_forensics import (
    BLOCKED,
    BULK_SESSIONS,
    DELIVERY_MIN,
    PRICE_LOW,
    PRICE_MID,
    PRIOR_SURGE,
    RULES,
    TOP_N,
    VOLUME_MULTIPLE,
    conjunction_members,
    is_stable,
    near_high_feature,
    prior_return_feature,
)
from setu.strategy.uplift import assert_panel_before_test, scored_ids
from setu.strategy.variants import prior_rolling_median, round_trip_pnl
from setu.timeutil import now_ist


def trial_budget(combo: bool) -> int:
    if prior_trials() != 573 or len(scored_ids()) != 16:
        raise RuntimeError("gainer prior trial count drifted")
    return prior_trials() + len(scored_ids()) + len(RULES) + (1 if combo else 0)


def run_gainer_forensics() -> dict:
    sessions, _symbols, features = _features()
    assert_panel_before_test(sessions)
    flags = _flag_matrix(features)
    enrichment = _enrich(sessions, features, flags)
    stable = [row["id"] for row in enrichment if row["stable"]]
    members = conjunction_members(stable)
    trials = trial_budget(bool(members))
    cash = _cash_yield(sessions)
    rows = []
    for index, identity in enumerate(RULES, start=1):
        rows.append(_score(identity, flags[identity], features, sessions, cash, trials))
        print(f"gainer {index}/{len(RULES)} {identity} trades {rows[-1]['trades']} pass {rows[-1]['pass']}", flush=True)
    if members:
        mask = np.ones(flags[members[0]].shape, dtype=bool)
        for name in members:
            mask = mask & flags[name]
        combo = _score("stable_conjunction", mask, features, sessions, cash, trials)
        combo["members"] = list(members)
        rows.append(combo)
        print(f"gainer combo {members} trades {combo['trades']} pass {combo['pass']}", flush=True)
    enabled = [row["id"] for row in rows if row["pass"]]
    payload = {
        "generated_at": now_ist().isoformat(),
        "tried": len(rows),
        "passed": len(enabled),
        "enabled": enabled,
        "trials": trials,
        "prior_trials": prior_trials() + len(scored_ids()),
        "top_n": TOP_N,
        "min_trades": MIN_TRADES,
        "gate_relaxed": False,
        "stable": stable,
        "conjunction": list(members),
        "blocked": list(BLOCKED),
        "enrichment": enrichment,
        "variants": rows,
        "test_window_used": False,
        "note": (
            "Top 50 by close-to-close and by open-to-close, among names whose prior-close median turnover was at least ₹5,00,000. "
            "A move past 20%, or a bar wider than 10% of the previous close, was set aside rather than called a gainer. "
            "The baseline is the other liquid names in the same prior-turnover decile that day. "
            "A rule buys one name, the highest prior turnover among names where the feature fired, at the next open, and sells that close. "
            "The gap is not a rule. Sector, announcements, results, news, market cap, and index membership were not scored."
        ),
    }
    _write(payload)
    print(f"gainer passed {len(enabled)} tried {len(rows)} trials {trials}", flush=True)
    return payload


def _flag_matrix(features: dict) -> dict[str, np.ndarray]:
    change = prior_return_feature(features["close"], features["prev"])
    volume = prior_rolling_median(features["volume"], 20)
    with np.errstate(divide="ignore", invalid="ignore"):
        surge = np.isfinite(volume) & (volume > 0) & (features["volume"] >= VOLUME_MULTIPLE * volume)
    delivery = np.isfinite(features["delivery"]) & (features["delivery"] >= DELIVERY_MIN)
    near = near_high_feature(features["close"])
    bulk = _rolling_any(features["buy"], BULK_SESSIONS)
    nifty_down = np.isfinite(features["nifty_return"]) & (features["nifty_return"] < 0)
    weak = _nifty_weak(features["nifty_close"])
    price = features["close"]
    return {
        "prior_green": np.isfinite(change) & (change > 0),
        "prior_surge": np.isfinite(change) & (change >= PRIOR_SURGE),
        "volume_surge": surge,
        "delivery_50": delivery,
        "near_52w": near,
        "bulk_5d": bulk,
        "nifty_down": np.repeat(nifty_down[:, None], change.shape[1], axis=1),
        "nifty_weak": np.repeat(weak[:, None], change.shape[1], axis=1),
        "price_under_100": np.isfinite(price) & (price <= PRICE_LOW),
        "price_100_to_500": np.isfinite(price) & (price > PRICE_LOW) & (price <= PRICE_MID),
    }


def _rolling_any(buy: np.ndarray, window: int) -> np.ndarray:
    recent = pd.DataFrame(buy.astype(float)).rolling(window, min_periods=1).max().to_numpy()
    return recent > 0


def _nifty_weak(nifty_close: np.ndarray) -> np.ndarray:
    average = pd.Series(nifty_close).rolling(200).mean().to_numpy()
    return np.isfinite(average) & (nifty_close < average)


def _enrich(sessions, features, flags) -> list[dict]:
    close = features["close"]
    prev = features["prev"]
    open_ = features["open"]
    high = features["high"]
    low = features["low"]
    liquid = np.isfinite(features["median_turnover"]) & (features["median_turnover"] >= 500_000)
    with np.errstate(divide="ignore", invalid="ignore"):
        c2c = close / prev - 1.0
        o2c = close / open_ - 1.0
        span = (high - low) / prev
    totals = {name: _counter() for name in RULES}
    indexes = [index for index, day in enumerate(sessions) if VALIDATION_START <= day <= VALIDATION_END and index > 0]
    for index in indexes:
        signal = index - 1
        eligible = (
            np.isfinite(c2c[index])
            & np.isfinite(o2c[index])
            & np.isfinite(open_[index])
            & (open_[index] > 0)
            & (prev[index] > 0)
            & (np.abs(c2c[index]) <= 0.20)
            & np.isfinite(span[index])
            & (span[index] <= 0.10)
            & liquid[signal]
            & features["base_ok"][signal]
        )
        cols = np.flatnonzero(eligible)
        if len(cols) < 20:
            continue
        gainers = _gainer_columns(cols, c2c[index], o2c[index])
        if len(gainers) == 0:
            continue
        gainer_set = set(int(value) for value in gainers)
        turnover = features["turnover"][signal, cols]
        decile = _deciles(turnover)
        year = sessions[index].year
        for bucket in range(10):
            in_bucket = cols[decile == bucket]
            gains = [int(value) for value in in_bucket if int(value) in gainer_set]
            base = [int(value) for value in in_bucket if int(value) not in gainer_set]
            if not gains or not base:
                continue
            for name in RULES:
                column = flags[name]
                totals[name]["gainer_n"] += len(gains)
                totals[name]["gainer_hit"] += int(column[signal, gains].sum())
                totals[name]["base_n"] += len(base)
                totals[name]["base_hit"] += int(column[signal, base].sum())
                year_box = totals[name]["years"][year]
                year_box["gainer_n"] += len(gains)
                year_box["gainer_hit"] += int(column[signal, gains].sum())
                year_box["base_n"] += len(base)
                year_box["base_hit"] += int(column[signal, base].sum())
    rows = []
    for name in RULES:
        box = totals[name]
        gainer_rate = _rate(box["gainer_hit"], box["gainer_n"])
        baseline_rate = _rate(box["base_hit"], box["base_n"])
        lift = None if gainer_rate is None or baseline_rate in (None, 0) else gainer_rate / baseline_rate
        year_lifts = {}
        for year, year_box in box["years"].items():
            left = _rate(year_box["gainer_hit"], year_box["gainer_n"])
            right = _rate(year_box["base_hit"], year_box["base_n"])
            year_lifts[str(year)] = None if left is None or right in (None, 0) else left / right
        rows.append(
            {
                "id": name,
                "gainer_rate": gainer_rate,
                "baseline_rate": baseline_rate,
                "lift": lift,
                "gainer_n": box["gainer_n"],
                "base_n": box["base_n"],
                "year_lifts": year_lifts,
                "stable": is_stable(gainer_rate, baseline_rate, year_lifts),
                "plain": _enrich_plain(name, gainer_rate, baseline_rate, lift, is_stable(gainer_rate, baseline_rate, year_lifts)),
            }
        )
    return rows


def _gainer_columns(cols: np.ndarray, c2c: np.ndarray, o2c: np.ndarray) -> np.ndarray:
    chosen = []
    for values in (c2c, o2c):
        scores = values[cols]
        rising = np.flatnonzero(np.isfinite(scores) & (scores > 0))
        if len(rising) == 0:
            continue
        order = rising[np.argsort(-scores[rising], kind="stable")]
        chosen.extend(int(cols[int(item)]) for item in order[:TOP_N])
    if not chosen:
        return np.array([], dtype=int)
    return np.unique(np.array(chosen, dtype=int))


def _deciles(turnover: np.ndarray) -> np.ndarray:
    clean = np.where(np.isfinite(turnover), turnover, -1.0)
    order = np.argsort(clean, kind="stable")
    ranks = np.empty(len(clean), dtype=int)
    ranks[order] = np.arange(len(clean))
    if len(clean) == 0:
        return ranks
    return np.minimum(ranks * 10 // len(clean), 9)


def _counter() -> dict:
    return {
        "gainer_n": 0,
        "gainer_hit": 0,
        "base_n": 0,
        "base_hit": 0,
        "years": {year: {"gainer_n": 0, "gainer_hit": 0, "base_n": 0, "base_hit": 0} for year in range(2016, 2022)},
    }


def _rate(hits: int, total: int) -> float | None:
    if total <= 0:
        return None
    return hits / total


def _score(identity: str, flag: np.ndarray, features, sessions, cash, trials: int) -> dict:
    book = _book(identity, flag, features, sessions, cash, None)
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


def _book(identity: str, flag: np.ndarray, features, sessions, cash, schedule: CostSchedule | None = None, rank: np.ndarray | None = None) -> dict:
    schedule = schedule or CostSchedule()
    drag = execution_drag_rate(schedule)
    close = features["close"]
    prev = features["prev"]
    open_ = features["open"]
    high = features["high"]
    low = features["low"]
    symbols = features["symbols"]
    liquid = np.isfinite(features["median_turnover"]) & (features["median_turnover"] >= 500_000)
    val_days = [index for index, day in enumerate(sessions) if VALIDATION_START <= day <= VALIDATION_END]
    cash_amount = float(GATE_CAPITAL)
    trades: list[ClosedTrade] = []
    points = []
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    for index in val_days:
        rate = cash.get(sessions[index], np.nan) if len(cash) else np.nan
        if np.isfinite(rate):
            cash_amount *= 1.0 + float(rate)
        if index == 0:
            points.append((sessions[index], cash_amount))
            continue
        signal = index - 1
        span = (high[index] - low[index]) / prev[index]
        with np.errstate(divide="ignore", invalid="ignore"):
            jump = close[index] / prev[index] - 1.0
        clean = np.isfinite(jump) & (np.abs(jump) <= 0.20) & np.isfinite(span) & (span <= 0.10)
        candidates = (
            flag[signal]
            & liquid[signal]
            & features["base_ok"][signal]
            & clean
            & np.isfinite(open_[index])
            & (open_[index] > 0)
            & np.isfinite(close[index])
            & (close[index] > 0)
        )
        if rank is None:
            values = features["turnover"][signal]
            picked = np.where(candidates & np.isfinite(values) & (values > 0), values, -1.0)
            if float(picked.max()) <= 0:
                points.append((sessions[index], cash_amount))
                continue
        else:
            values = rank[signal]
            picked = np.where(candidates & np.isfinite(values), values, -1.0e300)
            if not bool(candidates.any()):
                points.append((sessions[index], cash_amount))
                continue
        column = int(np.argmax(picked))
        raw_open = float(open_[index, column])
        raw_close = float(close[index, column])
        buy_px = raw_open * (1.0 + drag)
        qty = int(cash_amount // buy_px) if buy_px > 0 else 0
        while qty >= 1:
            outlay = buy_px * qty + trade_costs("BUY", buy_px * qty, "NSE", schedule).total
            if outlay <= cash_amount:
                break
            qty -= 1
        if qty < 1:
            points.append((sessions[index], cash_amount))
            continue
        result = round_trip_pnl(raw_open, raw_close, qty, schedule)
        cash_amount += result["pnl"]
        total_costs += result["costs"]
        total_slippage += result["slippage"]
        total_notional += result["buy_px"] * qty
        trades.append(
            ClosedTrade(
                symbol=symbols[column],
                qty=qty,
                entry_date=sessions[index],
                exit_date=sessions[index],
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
        points.append((sessions[index], cash_amount))
    equity = pd.Series({day: value for day, value in points}, dtype="float64")
    bench = pd.Series(features["nifty_close"], index=pd.Index(sessions)).reindex(equity.index)
    metrics = summarise(equity, bench, trades, total_notional, total_costs, total_slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    folded = walk_forward(equity, bench, trades) if len(equity) else []
    return {"equity": equity, "metrics": metrics, "walk": folded}


def _enrich_plain(name, gainer_rate, baseline_rate, lift, stable) -> str:
    state = "stable" if stable else "not stable"
    return (
        f"{name}: gainer rate {_fmt(gainer_rate)}, baseline {_fmt(baseline_rate)}, lift {_fmt(lift)}. {state}."
    )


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
    if not np.isfinite(number):
        return "—"
    if number != 0 and abs(number) < 1e-4:
        return f"{number:.2e}"
    return f"{number:.3f}"


def _write(payload: dict) -> None:
    root = artifact_dir()
    (root / "strategy_gate_gainers.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_gainers.md").write_text(_markdown(payload), encoding="utf-8")


def _markdown(payload: dict) -> str:
    lines = [
        "# Gainer forensics",
        "",
        "Paper only. Window through 2021-12-31. Nothing from 2022 was loaded.",
        "",
        f"Rules tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}.",
        "",
        payload["note"],
        "",
        "Blocked for lack of data:",
        "",
    ]
    for row in payload["blocked"]:
        lines.append(f"- {row['id']}: {row['plain']}")
    lines.extend(["", "Enrichment versus the same-day turnover-matched baseline:", ""])
    for row in payload["enrichment"]:
        lines.append(f"- {row['plain']}")
    lines.extend(["", "Gate:", ""])
    for row in payload["variants"]:
        lines.append(f"- {row['plain']}")
    members = ", ".join(payload["conjunction"]) if payload["conjunction"] else "none"
    lines.extend(["", f"Stable features: {', '.join(payload['stable']) if payload['stable'] else 'none'}.", f"Conjunction: {members}.", ""])
    lines.append(f"Enabled: {', '.join(payload['enabled']) if payload['enabled'] else 'none'}.")
    lines.append("")
    return "\n".join(lines)


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, (np.integer,)):
        return int(value)
    raise TypeError(type(value).__name__)


def load_gainer_shadow(root=None) -> dict:
    path = (root or artifact_dir()) / "strategy_gate_gainers.json"
    if not path.exists():
        return {"status": "not_attached", "enabled": [], "passed": None}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable", "enabled": [], "passed": None}
    return {
        "status": "attached",
        "enabled": list(payload.get("enabled") or []),
        "passed": payload.get("passed"),
        "tried": payload.get("tried"),
        "trials": payload.get("trials"),
        "stable": list(payload.get("stable") or []),
    }
