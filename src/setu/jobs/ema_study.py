"""Gate the daily EMA 7/21 cross. The 5-minute cross is not a trial.

BSE-only history for 2016–2021 is not on this machine. A 2016 BSE file
request returned an HTML page, so that universe is not scored.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise, walk_forward
from setu.data.bhav_history import cache_path, iter_weekdays, parse_bhav_zip
from setu.jobs.acquire import cache_dir
from setu.jobs.downside_study import _cash_yield
from setu.jobs.intraday_rescore import intraday_trial_count
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.costs import CostSchedule, execution_drag_rate, intraday_schedule, trade_costs
from setu.strategy.ema_cross import ema_cross_signals
from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER
from setu.strategy.variants import round_trip_pnl
from setu.timeutil import now_ist

BLOCKED = (
    {
        "id": "ema_7_21_bse_only",
        "plain": "Not scored. A 2016 BSE bhavcopy request returned an HTML page, not prices. No point-in-time BSE-only panel for 2016–2021 is on this machine.",
    },
    {
        "id": "ema_7_21_5min",
        "plain": "Not scored. No free 5-minute bars. Kite Connect historical candles are ₹500 a month and were not subscribed.",
    },
)
RULES = (
    ("ema_7_21_nse_delivery", "delivery"),
    ("ema_7_21_nse_intraday_costs", "intraday"),
)


def ema_trial_count() -> int:
    prior = intraday_trial_count()
    if prior != 717:
        raise RuntimeError(f"ema prior trial count drifted: {prior}")
    return prior + len(RULES)


def run_ema() -> dict:
    sessions, symbols, features, nifty_close = _panel()
    features["nifty_close"] = nifty_close
    if sessions[-1] >= TEST_START:
        raise RuntimeError("ema panel includes the untouched test")
    up, down = ema_cross_signals(features["close"])
    cash = _cash_yield(sessions)
    trials = ema_trial_count()
    rows = []
    for identity, kind in RULES:
        schedule = CostSchedule() if kind == "delivery" else intraday_schedule()
        book = _book(identity, up, down, features, sessions, cash, schedule)
        metrics = book["metrics"]
        gate = evaluate_candidate(book["equity"], metrics, book["walk"], cash, trials)
        trades = int(metrics.get("trades") or 0)
        rows.append(
            {
                "id": identity,
                "cost": schedule.name,
                "universe": "NSE_EQ",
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
        )
        print(f"ema {identity} trades {trades} pass {rows[-1]['pass']}", flush=True)
    enabled = [row["id"] for row in rows if row["pass"]]
    payload = {
        "generated_at": now_ist().isoformat(),
        "symbols": len(symbols),
        "sessions": len(sessions),
        "nifty_sessions": int(np.isfinite(nifty_close).sum()),
        "tried": len(rows),
        "passed": len(enabled),
        "enabled": enabled,
        "trials": trials,
        "prior_trials": trials - len(rows),
        "new_trials": len(rows),
        "min_trades": MIN_TRADES,
        "gate_relaxed": False,
        "max_open_positions": 2,
        "blocked": list(BLOCKED),
        "variants": rows,
        "test_window_used": False,
        "note": (
            "EMA 7 crossing above EMA 21 is known at that close. The buy is the next open. "
            "The sell is the next open after EMA 7 crosses back below EMA 21. "
            "At most two positions are open, and at most two new buys happen in a session. "
            "The name with the higher prior-close turnover is taken first. Size stays inside cash. "
            "The intraday-cost row uses the square-off schedule on this daily hold. It is not a 5-minute test."
        ),
    }
    root = artifact_dir()
    (root / "strategy_gate_ema.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_ema.md").write_text(_markdown(payload), encoding="utf-8")
    print(f"ema passed {len(enabled)} tried {len(rows)} trials {trials}", flush=True)
    return payload


def _panel():
    bhav_root = cache_dir() / "nse_bhav_cm"
    index_root = cache_dir() / "nse_index"
    dates = []
    nifty_rows = []
    for day in iter_weekdays(date(2014, 7, 1), date(2021, 12, 31)):
        index_path = index_root / f"{day.year}" / f"ind_close_all_{day.strftime('%d%m%Y')}.csv"
        bhav = cache_path(bhav_root, day)
        if not index_path.exists() or not bhav.exists():
            continue
        close = _nifty_close(index_path)
        if close is None:
            continue
        dates.append(day)
        nifty_rows.append(close)
    if len(dates) < 400:
        raise RuntimeError("ema history is not on disk")
    symbols = _symbols(bhav_root, dates)
    shape = (len(dates), len(symbols))
    columns = {name: np.full(shape, np.nan) for name in ("open", "high", "low", "close", "prev", "turnover")}
    places = {symbol: index for index, symbol in enumerate(symbols)}
    date_pos = {day: index for index, day in enumerate(dates)}
    for day in dates:
        frame = parse_bhav_zip(cache_path(bhav_root, day))
        if frame.empty:
            continue
        row = date_pos[day]
        for record in frame.itertuples(index=False):
            if record.series != "EQ":
                continue
            column = places.get(record.symbol)
            if column is None:
                continue
            columns["open"][row, column] = record.open
            columns["high"][row, column] = record.high
            columns["low"][row, column] = record.low
            columns["close"][row, column] = record.close
            columns["prev"][row, column] = record.prev_close
            columns["turnover"][row, column] = record.turnover
    print(f"ema panel dates {len(dates)} symbols {len(symbols)}", flush=True)
    features = {**columns, "symbols": symbols}
    return dates, symbols, features, np.array(nifty_rows, dtype=float)


def _symbols(root, dates) -> list[str]:
    counts: dict[str, int] = {}
    for day in dates:
        frame = parse_bhav_zip(cache_path(root, day))
        if frame.empty:
            continue
        for symbol in frame.loc[frame["series"] == "EQ", "symbol"]:
            counts[symbol] = counts.get(symbol, 0) + 1
    return sorted(symbol for symbol, count in counts.items() if count >= 30)


def _nifty_close(path) -> float | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 6 or parts[0] not in {"Nifty 50", "CNX Nifty"}:
            continue
        try:
            return float(parts[5])
        except ValueError:
            return None
    return None


def _book(identity, up, down, features, sessions, cash, schedule) -> dict:
    drag = execution_drag_rate(schedule)
    close = features["close"]
    open_ = features["open"]
    high = features["high"]
    low = features["low"]
    prev = features["prev"]
    turnover = features["turnover"]
    median = pd.DataFrame(turnover).rolling(20).median().to_numpy()
    symbols = features["symbols"]
    cash_amount = float(GATE_CAPITAL)
    positions: list[dict] = []
    trades: list[ClosedTrade] = []
    points = []
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    for index, day in enumerate(sessions):
        if day < VALIDATION_START or day > VALIDATION_END:
            continue
        rate = cash.get(day, np.nan) if len(cash) else np.nan
        if np.isfinite(rate):
            cash_amount *= 1.0 + float(rate)
        if index > 0:
            still = []
            for position in positions:
                if not down[index - 1, position["column"]]:
                    still.append(position)
                    continue
                raw_exit = float(open_[index, position["column"]])
                if not np.isfinite(raw_exit) or raw_exit <= 0:
                    still.append(position)
                    continue
                result = round_trip_pnl(position["raw_entry"], raw_exit, position["qty"], schedule)
                cash_amount += position["qty"] * result["sell_px"] - (result["costs"] - position["buy_costs"])
                total_costs += result["costs"]
                total_slippage += result["slippage"]
                total_notional += position["qty"] * result["buy_px"]
                trades.append(
                    ClosedTrade(
                        symbol=position["symbol"],
                        qty=position["qty"],
                        entry_date=position["entry"],
                        exit_date=day,
                        entry_price=result["buy_px"],
                        exit_price=result["sell_px"],
                        pnl=result["pnl"],
                        costs=result["costs"],
                        slippage=result["slippage"],
                        event_type=identity,
                        regime="",
                        holding_sessions=index - position["entry_index"],
                    )
                )
            positions = still
            held = {position["column"] for position in positions}
            room = 2 - len(positions)
            if room > 0:
                fresh = _candidates(index - 1, up, median, close, high, low, prev, turnover, held)
                for column in fresh[:room]:
                    raw_open = float(open_[index, column])
                    if not np.isfinite(raw_open) or raw_open <= 0:
                        continue
                    buy_px = raw_open * (1.0 + drag)
                    slot = cash_amount / max(room, 1)
                    qty = int(slot // buy_px) if buy_px > 0 else 0
                    while qty >= 1:
                        outlay = buy_px * qty + trade_costs("BUY", buy_px * qty, "NSE", schedule).total
                        if outlay <= cash_amount:
                            break
                        qty -= 1
                    if qty < 1:
                        continue
                    buy_costs = trade_costs("BUY", buy_px * qty, "NSE", schedule).total
                    outlay = buy_px * qty + buy_costs
                    if outlay > cash_amount:
                        continue
                    cash_amount -= outlay
                    positions.append(
                        {
                            "column": column,
                            "symbol": symbols[column],
                            "qty": qty,
                            "raw_entry": raw_open,
                            "entry": day,
                            "entry_index": index,
                            "buy_costs": buy_costs,
                        }
                    )
                    room -= 1
                    if room == 0:
                        break
        marked = cash_amount
        for position in positions:
            price = close[index, position["column"]]
            if np.isfinite(price) and price > 0:
                marked += position["qty"] * float(price)
        points.append((day, marked))
    if positions:
        last = len(sessions) - 1
        while last >= 0 and not (VALIDATION_START <= sessions[last] <= VALIDATION_END):
            last -= 1
        for position in positions:
            raw_exit = float(close[last, position["column"]])
            if not np.isfinite(raw_exit) or raw_exit <= 0:
                continue
            result = round_trip_pnl(position["raw_entry"], raw_exit, position["qty"], schedule)
            cash_amount += position["qty"] * result["sell_px"] - (result["costs"] - position["buy_costs"])
            total_costs += result["costs"]
            total_slippage += result["slippage"]
            total_notional += position["qty"] * result["buy_px"]
            trades.append(
                ClosedTrade(
                    symbol=position["symbol"],
                    qty=position["qty"],
                    entry_date=position["entry"],
                    exit_date=sessions[last],
                    entry_price=result["buy_px"],
                    exit_price=result["sell_px"],
                    pnl=result["pnl"],
                    costs=result["costs"],
                    slippage=result["slippage"],
                    event_type=identity,
                    regime="",
                    holding_sessions=last - position["entry_index"],
                )
            )
        if points:
            points[-1] = (points[-1][0], cash_amount)
    equity = pd.Series({day: value for day, value in points}, dtype="float64")
    bench = pd.Series(features["nifty_close"], index=pd.Index(sessions)).reindex(equity.index)
    metrics = summarise(equity, bench, trades, total_notional, total_costs, total_slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    folded = walk_forward(equity, bench, trades) if len(equity) else []
    return {"equity": equity, "metrics": metrics, "walk": folded}


def _candidates(signal, up, median, close, high, low, prev, turnover, held) -> list[int]:
    with np.errstate(divide="ignore", invalid="ignore"):
        jump = close[signal] / prev[signal] - 1.0
        span = (high[signal] - low[signal]) / prev[signal]
    clean = np.isfinite(jump) & (np.abs(jump) <= 0.20) & np.isfinite(span) & (span <= 0.10) & (prev[signal] > 0)
    liquid = np.isfinite(median[signal]) & (median[signal] >= MIN_MEDIAN_TURNOVER)
    mask = up[signal] & clean & liquid
    cols = np.flatnonzero(mask)
    cols = [int(col) for col in cols if int(col) not in held and np.isfinite(turnover[signal, col])]
    cols.sort(key=lambda col: (-turnover[signal, col], col))
    return cols


def _plain(identity, passed, trades, metrics) -> str:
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
    return f"{number:.3f}"


def _markdown(payload: dict) -> str:
    lines = [
        "# EMA 7/21",
        "",
        "Paper only. Daily bars through 2021-12-31. Nothing from 2022 was loaded.",
        "",
        f"Tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}.",
        "",
        payload["note"],
        "",
        "Not scored:",
        "",
    ]
    for row in payload["blocked"]:
        lines.append(f"- {row['id']}: {row['plain']}")
    lines.extend(["", "Gate:", ""])
    for row in payload["variants"]:
        lines.append(f"- {row['plain']}")
    lines.extend(["", f"Enabled: {', '.join(payload['enabled']) if payload['enabled'] else 'none'}.", ""])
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
