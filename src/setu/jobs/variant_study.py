"""Run the registered variant grid. 2022 is not loaded.

Every scored id in `variant_specs` is one trial. Blocked families are listed
and omitted from the deflated-Sharpe count. The count is the same for every
row: the earlier scored searches plus this whole grid.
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
from setu.research.enablement import evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.costs import CostSchedule, execution_drag_rate, trade_costs
from setu.strategy.variants import (
    TRUE_PRIOR_TRIALS,
    Variant,
    beta_bucket_mask,
    blocked_specs,
    gap_volume_signal,
    is_near_miss,
    mean_reversion_signal,
    round_trip_pnl,
    rs_signal,
    tight_breakout_signal,
    trial_count,
    variant_specs,
)
from setu.timeutil import now_ist

_LIQUIDITY_BASE = 500_000.0


def run_variants() -> dict:
    specs = variant_specs()
    trials = trial_count(len(specs))
    dates, symbols, features = _features()
    if dates[-1] >= TEST_START:
        raise RuntimeError("variant panel includes the untouched test")
    sessions = list(dates)
    cash = _cash_yield(sessions)
    bench = pd.Series(features["nifty_close"], index=sessions)
    val_start = next(index for index, day in enumerate(sessions) if day >= VALIDATION_START)
    print(f"variants {len(specs)} trials {trials} sessions {len(sessions)}", flush=True)
    rows = []
    for index, spec in enumerate(specs, start=1):
        signal, score = _mask(spec, features)
        chosen = _choose(signal, score)
        simulated = _book(spec, sessions, chosen, features, cash, val_start, GATE_CAPITAL)
        small = _book(spec, sessions, chosen, features, cash, val_start, 500.0)
        gate = evaluate_candidate(simulated["equity"], simulated["metrics"], simulated["walk"], cash, trials)
        validation = simulated["metrics"]
        rows.append(
            {
                "id": spec.id,
                "family": spec.family,
                "description": spec.description,
                "hold": spec.hold,
                "pass": bool(gate["pass"]),
                "near_miss": is_near_miss(
                    int(validation.get("trades") or 0),
                    validation.get("profit_factor"),
                    validation.get("avg_trade_pnl"),
                    bool(gate["pass"]),
                ),
                "reasons": list(gate.get("reasons") or []),
                "deflated_sharpe_probability": gate.get("deflated_sharpe_probability"),
                "walk_forward_windows": gate.get("walk_forward_windows"),
                "walk_forward_positive_fraction": gate.get("walk_forward_positive_fraction"),
                "trades": validation.get("trades"),
                "win_rate": validation.get("win_rate"),
                "profit_factor": validation.get("profit_factor"),
                "avg_trade_pnl": validation.get("avg_trade_pnl"),
                "net_return": validation.get("net_return"),
                "max_drawdown": validation.get("max_drawdown"),
                "trades_at_500": small["metrics"].get("trades"),
                "net_at_500": small["metrics"].get("net_return"),
                "plain": _plain_row(spec.id, gate, validation, small["metrics"]),
            }
        )
        if index % 10 == 0 or index == len(specs):
            print(f"variant {index}/{len(specs)} {spec.id} pass {gate['pass']} trades {validation.get('trades')}", flush=True)
    ranked = sorted(rows, key=lambda row: (-(row["deflated_sharpe_probability"] or -1), -(row["profit_factor"] or -1), row["id"]))
    enabled = [row["id"] for row in rows if row["pass"]]
    payload = {
        "generated_at": now_ist().isoformat(),
        "tried": len(specs),
        "passed": len(enabled),
        "blocked": list(blocked_specs()),
        "blocked_count": len(blocked_specs()),
        "prior_trials": TRUE_PRIOR_TRIALS,
        "trials": trials,
        "trial_note": "7 + 9 + 3 + 18 + 4 + 3 scored searches, plus every variant in this grid. Blocked families are not in the count.",
        "enabled": enabled,
        "near_misses": [row["id"] for row in rows if row["near_miss"]],
        "top10": ranked[:10],
        "variants": rows,
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "test_window_used": False,
        "symbols": len(symbols),
        "sessions": len(sessions),
        "note": (
            "One name per session, the highest score that day. "
            "Hold 0 sells that session's close. A longer hold sells the open that many sessions later unless a stop or target is hit first. "
            "If both the stop and the target are inside one daily bar, the stop is used. "
            "Nothing here is a tick-level intraday test."
        ),
    }
    _write(payload)
    print(f"passed {len(enabled)} tried {len(specs)}", flush=True)
    return payload


def _mask(spec: Variant, features: dict) -> tuple[np.ndarray, np.ndarray]:
    allowed = features["base_ok"] & (features["median_turnover"] >= spec.liquidity)
    if spec.family == "relative_strength" or spec.combo:
        signal, score = rs_signal(
            features["stock_return"],
            features["nifty_return"],
            features["delivery"],
            allowed,
            spec.lookback,
            spec.rs_mode,
            spec.excess_min,
            spec.delivery if spec.family == "relative_strength" or spec.combo == "rs_delivery_bulk" or spec.combo == "rs_beta_bulk_delivery" else "none",
            spec.delivery_min,
        )
    else:
        signal = np.zeros(features["close"].shape, dtype=bool)
        score = np.full(features["close"].shape, np.nan)
    if spec.family == "beta":
        bucket = beta_bucket_mask(features["beta"], spec.beta_low, spec.beta_high) & allowed
        if spec.beta_catalyst:
            bucket = bucket & features["buy_recent"]
        signal = bucket
        score = -features["beta"]
    elif spec.family == "high_while_weak":
        signal = allowed & features["nifty_weak"][:, None] & np.isfinite(features["high_ratio"]) & (features["high_ratio"] >= spec.high_fraction)
        score = features["high_ratio"]
    elif spec.family == "bulk_follow":
        signal = allowed & features["buy"]
        if spec.require_green:
            signal = signal & (features["stock_return"] > 0)
        score = features["stock_return"]
    elif spec.family == "gap_volume":
        signal = allowed & gap_volume_signal(features["open"], features["prev"], features["volume"], spec.gap, spec.volume_multiple)
        score = features["open"] / features["prev"] - 1.0
    elif spec.family == "breakout":
        signal = allowed & tight_breakout_signal(features["high"], features["low"], features["close"], spec.range_lookback, spec.range_width)
        score = features["close"] / features["prior_high"].get(spec.range_lookback)
    elif spec.family == "liquid_mean_reversion":
        signal = allowed & mean_reversion_signal(features["close"], spec.drop)
        score = -mean_reversion_change(features["close"])
    elif spec.combo == "rs_delivery_bulk":
        signal = signal & features["buy_recent"]
    elif spec.combo == "rs_beta":
        signal = signal & beta_bucket_mask(features["beta"], float("-inf"), 0.0)
    elif spec.combo == "rs_high":
        signal = signal & features["nifty_weak"][:, None] & np.isfinite(features["high_ratio"]) & (features["high_ratio"] >= 0.95)
    elif spec.combo == "beta_bulk_delivery50":
        signal = (
            allowed
            & beta_bucket_mask(features["beta"], float("-inf"), 0.0)
            & features["buy_recent"]
            & np.isfinite(features["delivery"])
            & (features["delivery"] >= 50)
        )
        score = -features["beta"]
    elif spec.combo == "rs_beta_bulk_delivery":
        signal = signal & beta_bucket_mask(features["beta"], float("-inf"), 0.0) & features["buy_recent"]
    return signal, score


def mean_reversion_change(close: np.ndarray) -> np.ndarray:
    frame = pd.DataFrame(close)
    return frame.pct_change(5).to_numpy()


def _choose(signal: np.ndarray, score: np.ndarray) -> np.ndarray:
    days, _names = signal.shape
    chosen = np.full(days, -1, dtype=int)
    for index in range(1, days):
        cols = np.flatnonzero(signal[index - 1])
        if len(cols) == 0:
            continue
        values = score[index - 1, cols]
        finite = np.isfinite(values)
        if not finite.any():
            continue
        cols = cols[finite]
        values = values[finite]
        chosen[index] = int(cols[int(np.argmax(values))])
    return chosen


def _book(spec: Variant, sessions: list[date], chosen: np.ndarray, features: dict, cash_yield: pd.Series, val_start: int, capital: float, schedule: CostSchedule | None = None) -> dict:
    schedule = schedule or CostSchedule()
    drag = execution_drag_rate(schedule)
    open_ = features["open"]
    high = features["high"]
    low = features["low"]
    close = features["close"]
    prev = features["prev"]
    atr = features["atr"]
    cash = float(capital)
    positions: list[dict] = []
    trades: list[ClosedTrade] = []
    equity_points: list[tuple[date, float]] = []
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    last = len(sessions) - 1
    for index in range(val_start, len(sessions)):
        day = sessions[index]
        rate = cash_yield.get(day, np.nan) if len(cash_yield) else np.nan
        if np.isfinite(rate):
            cash *= 1.0 + float(rate)
        still: list[dict] = []
        for pos in positions:
            exit_raw, reason = _exit_price(spec, pos, index, open_, high, low, close)
            if exit_raw is None:
                still.append(pos)
                continue
            pnl_row = round_trip_pnl(pos["raw_entry"], exit_raw, pos["qty"], schedule)
            # Entry costs were already paid. round_trip_pnl prices both legs from the raw prints,
            # which is the whole trade, so cash is adjusted from the stored entry outlay.
            cash += pos["qty"] * pnl_row["sell_px"] - (pnl_row["costs"] - pos["buy_costs"])
            total_costs += pnl_row["costs"]
            total_slippage += pnl_row["slippage"]
            total_notional += pos["qty"] * pnl_row["buy_px"]
            trades.append(
                ClosedTrade(
                    symbol=pos["symbol"],
                    qty=pos["qty"],
                    entry_date=pos["entry_date"],
                    exit_date=day,
                    entry_price=pnl_row["buy_px"],
                    exit_price=pnl_row["sell_px"],
                    pnl=pnl_row["pnl"],
                    costs=pnl_row["costs"],
                    slippage=pnl_row["slippage"],
                    event_type=reason,
                    regime="",
                    holding_sessions=index - pos["entry_index"],
                )
            )
        positions = still
        symbol_index = int(chosen[index])
        if symbol_index >= 0 and len(positions) < 2 and not any(pos["symbol_index"] == symbol_index for pos in positions):
            opened = _try_entry(spec, index, symbol_index, open_, prev, atr, close, cash, _mark(cash, positions, close, index), schedule, drag, features["symbols"], day)
            if opened is not None:
                cash = opened["cash"]
                pos = opened["position"]
                if spec.hold == 0:
                    exit_raw, reason = _stop_or_target(
                        pos,
                        open_[index, symbol_index],
                        high[index, symbol_index],
                        low[index, symbol_index],
                        close[index, symbol_index],
                        same_session=True,
                    )
                    if exit_raw is not None:
                        pnl_row = round_trip_pnl(pos["raw_entry"], float(exit_raw), pos["qty"], schedule)
                        cash += pos["qty"] * pnl_row["sell_px"] - (pnl_row["costs"] - pos["buy_costs"])
                        total_costs += pnl_row["costs"]
                        total_slippage += pnl_row["slippage"]
                        total_notional += pos["qty"] * pnl_row["buy_px"]
                        trades.append(
                            ClosedTrade(
                                symbol=pos["symbol"],
                                qty=pos["qty"],
                                entry_date=day,
                                exit_date=day,
                                entry_price=pnl_row["buy_px"],
                                exit_price=pnl_row["sell_px"],
                                pnl=pnl_row["pnl"],
                                costs=pnl_row["costs"],
                                slippage=pnl_row["slippage"],
                                event_type=reason or "same_session",
                                regime="",
                                holding_sessions=0,
                            )
                        )
                else:
                    positions.append(pos)
        equity_points.append((day, _mark(cash, positions, close, index)))
        if index == last and positions:
            for pos in positions:
                exit_raw = close[index, pos["symbol_index"]]
                if not np.isfinite(exit_raw):
                    continue
                pnl_row = round_trip_pnl(pos["raw_entry"], float(exit_raw), pos["qty"], schedule)
                cash += pos["qty"] * pnl_row["sell_px"] - (pnl_row["costs"] - pos["buy_costs"])
                trades.append(
                    ClosedTrade(
                        symbol=pos["symbol"],
                        qty=pos["qty"],
                        entry_date=pos["entry_date"],
                        exit_date=day,
                        entry_price=pnl_row["buy_px"],
                        exit_price=pnl_row["sell_px"],
                        pnl=pnl_row["pnl"],
                        costs=pnl_row["costs"],
                        slippage=pnl_row["slippage"],
                        event_type="window_end",
                        regime="",
                        holding_sessions=index - pos["entry_index"],
                    )
                )
            positions = []
            equity_points[-1] = (day, cash)
    equity = pd.Series({day: value for day, value in equity_points}, dtype="float64")
    bench = pd.Series(features["nifty_close"], index=sessions).reindex(equity.index)
    metrics = summarise(equity, bench, trades, total_notional, total_costs, total_slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    metrics["starting_equity"] = capital
    folded = walk_forward(equity, bench, trades) if len(equity) else []
    return {"equity": equity, "metrics": metrics, "walk": folded}


def _exit_price(spec: Variant, pos: dict, index: int, open_, high, low, close):
    symbol = pos["symbol_index"]
    held = index - pos["entry_index"]
    bar_open = open_[index, symbol]
    bar_high = high[index, symbol]
    bar_low = low[index, symbol]
    bar_close = close[index, symbol]
    if not np.isfinite(bar_open):
        return None, ""
    if spec.hold == 0:
        if held > 0:
            return float(bar_open), "time"
        return _stop_or_target(pos, bar_open, bar_high, bar_low, bar_close, same_session=True)
    if held >= spec.hold:
        return float(bar_open), "time"
    if held == 0 or held < spec.hold:
        hit = _stop_or_target(pos, bar_open, bar_high, bar_low, bar_close, same_session=False)
        if hit[0] is not None:
            return hit
    return None, ""


def _stop_or_target(pos, bar_open, bar_high, bar_low, bar_close, same_session: bool):
    stop = pos["stop"]
    target = pos["target"]
    if np.isfinite(bar_open) and bar_open <= stop:
        return float(bar_open), "stop_gap"
    if np.isfinite(bar_low) and bar_low <= stop:
        return float(stop), "stop"
    if np.isfinite(bar_high) and bar_high >= target:
        return float(target), "target"
    if same_session and np.isfinite(bar_close):
        return float(bar_close), "same_session"
    return None, ""


def _try_entry(spec, index, symbol_index, open_, prev, atr, close, cash, equity, schedule, drag, symbols, day):
    raw_open = open_[index, symbol_index]
    previous = prev[index, symbol_index]
    if not np.isfinite(raw_open) or raw_open <= 0 or not np.isfinite(previous) or previous <= 0:
        return None
    if abs(raw_open / previous - 1.0) > 0.20:
        return None
    buy_px = float(raw_open) * (1.0 + drag)
    if spec.stop_pct:
        stop = buy_px * (1.0 - spec.stop_pct)
    else:
        width = atr[index - 1, symbol_index] if index else np.nan
        if not np.isfinite(width) or width <= 0:
            return None
        stop = buy_px - spec.stop_atr * float(width)
    risk = buy_px - stop
    if risk <= 0 or stop <= 0:
        return None
    target = buy_px + spec.target_r * risk
    room = equity * 0.0025
    cap = equity * 0.15
    qty = int(min(room // risk, cap // buy_px))
    if qty < 1 or buy_px * qty > cash:
        return None
    buy_costs = trade_costs("BUY", buy_px * qty, "NSE", schedule).total
    if buy_px * qty + buy_costs > cash:
        return None
    return {
        "cash": cash - buy_px * qty - buy_costs,
        "position": {
            "symbol": symbols[symbol_index],
            "symbol_index": symbol_index,
            "qty": qty,
            "raw_entry": float(raw_open),
            "stop": stop,
            "target": target,
            "entry_date": day,
            "entry_index": index,
            "buy_costs": buy_costs,
        },
    }


def _mark(cash: float, positions: list[dict], close: np.ndarray, index: int) -> float:
    marked = cash
    for pos in positions:
        price = close[index, pos["symbol_index"]]
        if np.isfinite(price):
            marked += pos["qty"] * float(price)
    return marked


def _features() -> tuple[list[date], list[str], dict]:
    payload = pd.read_pickle(cache_dir() / "downside_market.pkl")
    frames: dict = payload["frames"]
    nifty: pd.DataFrame = payload["nifty"]
    nifty = nifty[nifty.index < TEST_START].sort_index()
    dates = list(nifty.index)
    symbols = sorted(symbol for symbol, frame in frames.items() if len(frame) >= 20)
    print(f"variant panel dates {len(dates)} symbols {len(symbols)}", flush=True)
    shape = (len(dates), len(symbols))
    columns = {name: np.full(shape, np.nan) for name in ("open", "high", "low", "close", "prev", "turnover", "volume", "delivery")}
    date_pos = {day: index for index, day in enumerate(dates)}
    for symbol_index, symbol in enumerate(symbols):
        aligned = frames[symbol].reindex(dates)
        columns["open"][:, symbol_index] = aligned["open"].to_numpy(dtype=float)
        columns["high"][:, symbol_index] = aligned["high"].to_numpy(dtype=float)
        columns["low"][:, symbol_index] = aligned["low"].to_numpy(dtype=float)
        columns["close"][:, symbol_index] = aligned["close"].to_numpy(dtype=float)
        columns["prev"][:, symbol_index] = aligned["prev_close"].to_numpy(dtype=float)
        columns["turnover"][:, symbol_index] = aligned["turnover"].to_numpy(dtype=float)
        columns["volume"][:, symbol_index] = aligned["volume"].to_numpy(dtype=float)
        columns["delivery"][:, symbol_index] = aligned["delivery_pct"].to_numpy(dtype=float)
        if symbol_index % 500 == 0:
            print(f"variant aligned {symbol_index}", flush=True)
    close = columns["close"]
    prev = columns["prev"]
    high = columns["high"]
    low = columns["low"]
    with np.errstate(divide="ignore", invalid="ignore"):
        stock_return = close / prev - 1.0
    nifty_close = nifty["close"].astype(float).to_numpy()
    nifty_return = pd.Series(nifty_close).pct_change().to_numpy()
    true_range = np.maximum(high - low, np.maximum(np.abs(high - prev), np.abs(low - prev)))
    atr = pd.DataFrame(true_range).ewm(alpha=1 / 14, adjust=False).mean().to_numpy()
    median_turnover = pd.DataFrame(columns["turnover"]).rolling(20).median().to_numpy()
    span = (high - low) / prev
    base_ok = np.isfinite(prev) & (prev > 0) & np.isfinite(stock_return) & (np.abs(stock_return) <= 0.20) & np.isfinite(span) & (span <= 0.10)
    beta = _beta(stock_return, nifty_return, 60)
    high_ratio = close / pd.DataFrame(close).rolling(252).max().to_numpy()
    nifty_weak = nifty_close < pd.Series(nifty_close).rolling(200).mean().to_numpy()
    buy = np.zeros(shape, dtype=bool)
    _paint_buys(buy, symbols, date_pos)
    recent = np.cumsum(buy.astype(np.float64), axis=0)
    buy_recent = np.zeros(shape, dtype=bool)
    buy_recent[4] = recent[4] > 0
    if len(dates) > 5:
        buy_recent[5:] = (recent[5:] - recent[:-5]) > 0
    prior_high = {lookback: pd.DataFrame(high).rolling(lookback).max().shift(1).to_numpy() for lookback in (10, 20)}
    features = {
        **columns,
        "stock_return": stock_return,
        "nifty_return": nifty_return,
        "nifty_close": nifty_close,
        "atr": atr,
        "median_turnover": median_turnover,
        "base_ok": base_ok,
        "beta": beta,
        "high_ratio": high_ratio,
        "nifty_weak": nifty_weak,
        "buy": buy,
        "buy_recent": buy_recent,
        "prior_high": prior_high,
        "symbols": symbols,
    }
    return dates, symbols, features


def _beta(stock: np.ndarray, market: np.ndarray, window: int) -> np.ndarray:
    frame = pd.DataFrame(stock)
    series = pd.Series(market)
    cov = frame.rolling(window).cov(series)
    var = series.rolling(window).var()
    beta = cov.div(var, axis=0)
    return beta.to_numpy()


def _paint_buys(buy: np.ndarray, symbols: list[str], date_pos: dict[date, int]) -> None:
    from setu.data.bulk_deals import load_deals

    rows, _coverage = load_deals(cache_dir(), date(2014, 7, 1), VALIDATION_END)
    places = {symbol: index for index, symbol in enumerate(symbols)}
    for row in rows:
        if str(row.get("side")) != "buy":
            continue
        symbol = places.get(str(row.get("symbol") or "").upper())
        stamp = row.get("date")
        if symbol is None or not isinstance(stamp, date):
            continue
        index = date_pos.get(stamp)
        if index is not None and stamp < TEST_START:
            buy[index, symbol] = True


def _plain_row(identity: str, gate: dict, validation: dict, small: dict) -> str:
    state = "PASS" if gate.get("pass") else "FAIL"
    trades = validation.get("trades")
    factor = validation.get("profit_factor")
    average = validation.get("avg_trade_pnl")
    net = validation.get("net_return")
    return (
        f"{identity}: {state}. Trades {trades}. "
        f"Profit factor {_fmt(factor)}. Average trade ₹{_fmt(average)}. "
        f"Account net {_fmt(net)}. At ₹500, trades {small.get('trades')}."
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
    (root / "strategy_gate_variants.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_variants.md").write_text(_markdown(payload), encoding="utf-8")


def _markdown(payload: dict) -> str:
    lines = [
        "# Variant search",
        "",
        "Paper only. The window is 2016-01-01 through 2021-12-31. Nothing from 2022 was loaded.",
        "",
        f"Tried {payload['tried']} variants. Passed {payload['passed']}.",
        f"Deflated Sharpe uses {payload['trials']} trials. {payload['trial_note']}",
        "",
        "Blocked, and not counted as trials:",
        "",
    ]
    for row in payload["blocked"]:
        lines.append(f"- {row['id']}: {row['plain']}")
    lines.extend(["", "Top 10 by deflated Sharpe probability, whether or not they passed:", ""])
    for rank, row in enumerate(payload["top10"], start=1):
        lines.append(
            f"{rank}. {row['plain']} Deflated Sharpe {_fmt(row['deflated_sharpe_probability'])}. "
            f"Walk-forward {row['walk_forward_windows']} windows, positive {_fmt(row['walk_forward_positive_fraction'])}. "
            f"Drawdown {_fmt(row['max_drawdown'])}."
        )
    misses = payload.get("near_misses") or []
    lines.extend(["", f"Near misses (30 or more trades, profit factor at least 1, average trade positive, and still a fail): {', '.join(misses) if misses else 'none'}.", ""])
    lines.append(f"Enabled for the daily pilot: {', '.join(payload['enabled']) if payload['enabled'] else 'none'}.")
    lines.append("")
    return "\n".join(lines)


def _json(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    raise TypeError(type(value).__name__)


def load_variant_shadow(root=None) -> dict:
    path = (root or artifact_dir()) / "strategy_gate_variants.json"
    if not path.exists():
        return {"status": "not_attached", "enabled": [], "tried": None, "passed": None, "top10": [], "near_misses": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable", "enabled": [], "tried": None, "passed": None, "top10": [], "near_misses": []}
    enabled = [item for item in payload.get("enabled") or []]
    return {
        "status": "attached",
        "enabled": enabled,
        "tried": payload.get("tried"),
        "passed": payload.get("passed"),
        "trials": payload.get("trials"),
        "top10": payload.get("top10") or [],
        "near_misses": payload.get("near_misses") or [],
        "blocked": payload.get("blocked") or [],
        "note": payload.get("note"),
    }


def render_variant_shadow(shadow: dict) -> list[str]:
    lines = ["## Variant search", ""]
    if shadow.get("status") != "attached":
        lines.append("No variant search is attached.")
        lines.append("")
        return lines
    lines.append(f"Tried {shadow.get('tried')}. Passed {shadow.get('passed')}. Deflated Sharpe trials {shadow.get('trials')}.")
    lines.append(f"Enabled: {', '.join(shadow.get('enabled') or []) or 'none'}.")
    misses = shadow.get("near_misses") or []
    lines.append(f"Near misses: {', '.join(misses) if misses else 'none'}.")
    lines.append("")
    for rank, row in enumerate(shadow.get("top10") or [], start=1):
        lines.append(f"{rank}. {row.get('plain')}")
    lines.append("")
    return lines
