"""Score the downside setups on 2016–2021. The untouched test is not loaded.

A source that was not retrieved is not a trial. The current sector list is
undated, so sector rotation is not scored. The best stock on a down day is
reported as an upper bound and is not passed to the gate.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from setu.backtest.book import run_signal_book
from setu.backtest.metrics import walk_forward
from setu.data.bhav_history import cache_path, iter_weekdays, parse_bhav_zip
from setu.data.bulk_deals import load_deals
from setu.data.delivery import cache_path as mto_path
from setu.data.delivery import parse_mto
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_study import _public_metrics
from setu.paths import artifact_dir
from setu.research.enablement import crop_through, evaluate_candidate
from setu.risk.engine import small_account_limits
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.confluence import MIN_EDGE_MULTIPLE, PARTIAL_AT_R, REWARD_R
from setu.strategy.costs import CostSchedule
from setu.strategy.downside import (
    PRIOR_DSR_TRIALS,
    UPPER_BOUND_LABEL,
    accept_sector_membership,
    beta_catalyst_signals,
    choose_entries,
    downside_path,
    eligible,
    family_trials,
    high_while_weak_signals,
    plain_failure,
    relative_strength_signals,
    summarise_upper_bound,
)
from setu.strategy.lowprice import TURNOVER_LOOKBACK
from setu.timeutil import now_ist

_LOOKBACK_START = date(2014, 7, 1)
_INDEX_NAMES = ("Nifty 50", "CNX Nifty", "Nifty FMCG", "Nifty IT", "Nifty Pharma", "Nifty50 USD")
_REPORT_CAPITALS = (500.0, 1_000.0, GATE_CAPITAL)


def run_downside() -> dict:
    """Write artifacts/strategy_gate_downside.json. Does not touch the other gate files."""
    frames, nifty, coverage = _market()
    sessions = [day for day in nifty.index if day < TEST_START]
    nifty_return = nifty["close"].astype(float).pct_change()
    deals, deal_coverage = _buys()
    sector = accept_sector_membership(_current_sector_rows(), None)
    ran: list[str] = []
    setups: list[dict] = []
    if _delivery_ready(frames):
        print("downside relative strength", flush=True)
        entries = _entries(frames, lambda frame: relative_strength_signals(frame, nifty_return), sessions)
        setups.append(_judge("relative_strength_down_days", _RS_TEXT, entries, frames, nifty, sessions, True))
        ran.append("relative_strength_down_days")
    else:
        setups.append(_blocked("relative_strength_down_days", "Delivery percentages were not on the tapes, so the rising-delivery rule was not scored."))
    if deals is None:
        setups.append(_blocked("low_beta_catalyst", "Bulk and block deals were not on disk, so the catalyst rule was not scored. Promoter filings and results beats are not on this machine and were not filled in."))
    else:
        print("downside beta", flush=True)
        entries = _entries(frames, None, sessions, symbol_deals=deals, nifty_return=nifty_return)
        setups.append(_judge("low_beta_catalyst", _BETA_TEXT, entries, frames, nifty, sessions, True))
        ran.append("low_beta_catalyst")
    if sector is None:
        setups.append(
            _blocked(
                "sector_rotation",
                "No point-in-time membership file for FMCG, pharma, or IT. The current Nifty constituent lists are undated and were not used. Nifty FMCG, Pharma, IT, and Nifty50 USD closes were read and were not turned into a stock list.",
            )
        )
    print("downside 52-week high", flush=True)
    entries = _entries(frames, lambda frame: high_while_weak_signals(frame, nifty["close"]), sessions)
    setups.append(_judge("high_while_index_weak", _HIGH_TEXT, entries, frames, nifty, sessions, True))
    ran.append("high_while_index_weak")
    print("downside upper bound", flush=True)
    upper = _upper(frames, nifty_return, sessions)
    enabled = [row["id"] for row in setups if row.get("ran") and (row.get("gate") or {}).get("pass")]
    payload = {
        "generated_at": now_ist().isoformat(),
        "trials": family_trials(len(ran)),
        "prior_dsr_trials": PRIOR_DSR_TRIALS,
        "new_trials": len(ran),
        "cumulative_search_stated_not_pooled": "7 + 9 + 3 + 18 + 4 + new_trials. Deflated Sharpe uses 22 + the setups actually run.",
        "ran": ran,
        "enabled": enabled,
        "test_window_used": False,
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "setups": setups,
        "upper_bound": upper,
        "coverage": coverage,
        "deals": deal_coverage,
        "sector_membership_used": sector is not None,
        "note": (
            "Signals use only the close already printed. The fill is the next session's open. "
            "The best stock on a down day is labelled unachievable and was not gated. "
            "A setup that failed is not a paper order."
        ),
    }
    _write(payload)
    print(f"enabled={enabled} trials={payload['trials']}", flush=True)
    return payload


_RS_TEXT = (
    "At the close, the last 5 sessions on which the Nifty fell each had this stock green or ahead of the Nifty, "
    "and delivery percentage rose versus the prior one of those sessions. Buy the next open. "
    "One name per day, the largest excess return on the latest down session."
)
_BETA_TEXT = (
    "60-session beta at or below zero, and an NSE bulk or block buy in the last 5 sessions including the signal day. "
    "The deal has no clock, so the fill is the next open, never the deal session. "
    "Promoter buys and results beats were not on this machine and were not added. "
    "One name per day, the most negative beta."
)
_HIGH_TEXT = (
    "Close at least 95% of its own prior 252-session high, on a session whose Nifty close is below the Nifty 200-session average. "
    "Buy the next open. One name per day, the closest to the high."
)


def _entries(frames, signal_fn, sessions, symbol_deals: dict[str, set[date]] | None = None, nifty_return: pd.Series | None = None) -> dict[str, set[date]]:
    signals: dict[str, list[tuple[date, float]]] = {}
    for symbol, frame in frames.items():
        if symbol_deals is not None:
            rows = beta_catalyst_signals(frame, nifty_return.reindex(frame.index), symbol_deals.get(symbol, set()), sessions)
        else:
            rows = signal_fn(frame)
        if rows:
            signals[symbol] = [(day, score) for day, score in rows if day < TEST_START]
    return choose_entries(signals, sessions)


def _judge(idea_id, description, entries, frames, nifty, sessions, ran: bool) -> dict:
    used = {}
    for symbol in entries:
        if symbol not in frames:
            continue
        frame = frames[symbol].copy()
        frame.attrs.clear()
        used[symbol] = frame
    bench = nifty.loc[nifty.index.isin(sessions)]
    cash = _cash_yield(sessions)
    runs = {}
    for capital in _REPORT_CAPITALS:
        print(f"downside book {idea_id} {int(capital)} names {len(used)}", flush=True)
        runs[capital] = run_signal_book(
            used,
            bench,
            entries,
            cash,
            VALIDATION_START,
            VALIDATION_END,
            float(capital),
            limits=small_account_limits(),
            costs=CostSchedule(),
            strategy_id=idea_id,
            reward_r=REWARD_R,
            min_edge_multiple=MIN_EDGE_MULTIPLE,
            partial_at_r=PARTIAL_AT_R,
            trail=True,
            ratchet=True,
        )
    gate_run = runs[GATE_CAPITAL]
    equity = crop_through(gate_run.equity, VALIDATION_END)
    trades = [trade for trade in gate_run.trades if trade.exit_date <= VALIDATION_END]
    folded = walk_forward(equity, gate_run.benchmark, trades)
    gate = evaluate_candidate(equity, gate_run.metrics, folded, cash, family_trials(_ran_count_placeholder()))
    # The trial count is filled again in run_downside after every ran setup is known.
    # evaluate_candidate is called here with a temporary count and replaced in _write via _retie.
    validation = _public_metrics(gate_run.metrics)
    return {
        "id": idea_id,
        "description": description,
        "status": "scored",
        "ran": ran,
        "entry_signals": sum(len(days) for days in entries.values()),
        "gate": gate,
        "validation": validation,
        "walk_forward": [
            {"start": row.get("start"), "end": row.get("end"), "net_return": row.get("net_return"), "trades": row.get("trades")}
            for row in folded
        ],
        "skips": gate_run.skips,
        "capital_500": _public_metrics(runs[500.0].metrics),
        "capital_1000": _public_metrics(runs[1_000.0].metrics),
        "capital_1000000": validation,
        "plain": "",
        "test_period_omitted": True,
        "_equity": equity,
        "_cash": cash,
        "_folded": folded,
        "_metrics": gate_run.metrics,
    }


def _ran_count_placeholder() -> int:
    return 3


def _blocked(idea_id: str, reason: str) -> dict:
    return {
        "id": idea_id,
        "status": "blocked",
        "ran": False,
        "description": reason,
        "plain": reason,
        "gate": None,
        "validation": None,
    }


def _retie(setups: list[dict], trials: int) -> None:
    for row in setups:
        if not row.get("ran"):
            continue
        gate = evaluate_candidate(row.pop("_equity"), row.pop("_metrics"), row.pop("_folded"), row.pop("_cash"), trials)
        row["gate"] = gate
        validation = row.get("validation") or {}
        row["plain"] = plain_failure(
            list(gate.get("reasons") or []),
            validation.get("trades"),
            validation.get("profit_factor"),
            validation.get("net_return"),
        )


def _upper(frames, nifty_return: pd.Series, sessions: list[date]) -> dict:
    down_days = []
    for day in sessions:
        if not (VALIDATION_START <= day <= VALIDATION_END):
            continue
        value = nifty_return.get(day, np.nan)
        if np.isfinite(value) and value < 0:
            down_days.append(day)
    down_set = set(down_days)
    best: dict[date, tuple[float, str]] = {}
    greens: dict[date, int] = defaultdict(int)
    for symbol, frame in frames.items():
        stock = frame["close"].astype(float) / frame["prev_close"].astype(float) - 1.0
        allowed = frame["eligible_flag"]
        for day, ret, ok in zip(frame.index, stock.to_numpy(dtype=float), allowed.to_numpy()):
            if day not in down_set or not bool(ok) or not np.isfinite(ret):
                continue
            if ret > 0:
                greens[day] += 1
            current = best.get(day)
            if current is None or ret > current[0] or (ret == current[0] and symbol < current[1]):
                best[day] = (float(ret), symbol)
    rows = [(day, best[day][0], best[day][1], greens.get(day, 0)) for day in down_days if day in best]
    summary = summarise_upper_bound(rows)
    summary["label"] = UPPER_BOUND_LABEL
    return summary


def _market() -> tuple[dict[str, pd.DataFrame], pd.DataFrame, dict]:
    cache = cache_dir() / "downside_market.pkl"
    if cache.exists():
        payload = pd.read_pickle(cache)
        frames = payload["frames"]
        nifty = payload["nifty"]
        _attach(frames, nifty)
        return frames, nifty, payload["coverage"]
    nifty, index_days = _load_index()
    frames, bhav_days, mto_days = _load_frames(nifty)
    sessions = [day for day in nifty.index if day < TEST_START]
    coverage = {
        "bhav_days": bhav_days,
        "mto_days": mto_days,
        "index_days": index_days,
        "sessions": len(sessions),
        "symbols": len(frames),
        "lookback_start": _LOOKBACK_START.isoformat(),
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "source": "NSE cash bhavcopy, NSE MTO delivery, NSE ind_close_all",
    }
    _attach(frames, nifty)
    pd.to_pickle({"frames": frames, "nifty": nifty, "coverage": coverage}, cache)
    return frames, nifty, coverage


def _attach(frames: dict[str, pd.DataFrame], nifty: pd.DataFrame) -> None:
    for frame in frames.values():
        frame.attrs.clear()
        frame["eligible_flag"] = eligible(frame)


def _load_index() -> tuple[pd.DataFrame, int]:
    rows = []
    root = cache_dir() / "nse_index"
    for day in iter_weekdays(_LOOKBACK_START, VALIDATION_END):
        path = root / f"{day.year}" / f"ind_close_all_{day.strftime('%d%m%Y')}.csv"
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        wanted = {}
        for line in text.splitlines()[1:]:
            parts = line.split(",")
            if len(parts) < 6 or parts[0] not in _INDEX_NAMES:
                continue
            try:
                close = float(parts[5])
                opened = float(parts[2])
                high = float(parts[3])
                low = float(parts[4])
            except ValueError:
                continue
            volume = 0.0
            if len(parts) > 8:
                try:
                    volume = float(parts[8])
                except ValueError:
                    volume = 0.0
            wanted[parts[0]] = (opened, high, low, close, volume)
        chosen = wanted.get("Nifty 50") or wanted.get("CNX Nifty")
        if chosen is None:
            continue
        opened, high, low, close, volume = chosen
        rows.append(
            {
                "date": day,
                "open": opened,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
                "fmcg": wanted.get("Nifty FMCG", (None,) * 5)[3],
                "pharma": wanted.get("Nifty Pharma", (None,) * 5)[3],
                "it": wanted.get("Nifty IT", (None,) * 5)[3],
                "nifty_usd": wanted.get("Nifty50 USD", (None,) * 5)[3],
            }
        )
    frame = pd.DataFrame(rows).drop_duplicates("date").set_index("date").sort_index()
    return frame, int(len(frame))


def _load_frames(nifty: pd.DataFrame) -> tuple[dict[str, pd.DataFrame], int, int]:
    buckets: dict[str, dict[str, list]] = defaultdict(lambda: {key: [] for key in ("date", "open", "high", "low", "close", "prev_close", "turnover", "volume")})
    bhav_days = 0
    root = cache_dir() / "nse_bhav_cm"
    for day in iter_weekdays(_LOOKBACK_START, VALIDATION_END):
        path = cache_path(root, day)
        if not path.exists():
            continue
        try:
            parsed = parse_bhav_zip(path)
        except (OSError, ValueError):
            continue
        if parsed.empty:
            continue
        eq = parsed[parsed["series"] == "EQ"]
        if eq.empty:
            continue
        bhav_days += 1
        for symbol, _series, opened, high, low, close, prev, quantity, turnover, _isin in eq.itertuples(index=False, name=None):
            bucket = buckets[symbol]
            bucket["date"].append(day)
            bucket["open"].append(opened)
            bucket["high"].append(high)
            bucket["low"].append(low)
            bucket["close"].append(close)
            bucket["prev_close"].append(prev)
            bucket["turnover"].append(turnover)
            bucket["volume"].append(quantity)
        if bhav_days % 200 == 0:
            print(f"downside bhav days {bhav_days} symbols {len(buckets)}", flush=True)
    delivery: dict[str, dict[date, float]] = defaultdict(dict)
    mto_days = 0
    mto_root = cache_dir() / "nse_mto"
    for day in iter_weekdays(_LOOKBACK_START, VALIDATION_END):
        path = mto_path(mto_root, day)
        if not path.exists():
            continue
        parsed = parse_mto(path, day)
        if parsed.empty:
            continue
        mto_days += 1
        eq = parsed[parsed["series"] == "EQ"]
        for _day, symbol, _series, _traded, _deliverable, percent in eq.itertuples(index=False, name=None):
            delivery[symbol][day] = float(percent)
    frames = {}
    for symbol, columns in buckets.items():
        frame = pd.DataFrame(columns).drop_duplicates("date").set_index("date").sort_index()
        if len(frame) < TURNOVER_LOOKBACK:
            continue
        frame["delivery_pct"] = [delivery[symbol].get(day, np.nan) for day in frame.index]
        frames[symbol] = frame
    print(f"downside frames {len(frames)} bhav_days {bhav_days} mto_days {mto_days}", flush=True)
    return frames, bhav_days, mto_days


def _delivery_ready(frames: dict[str, pd.DataFrame]) -> bool:
    checked = 0
    for frame in frames.values():
        if frame["delivery_pct"].notna().any():
            return True
        checked += 1
        if checked > 50:
            break
    return False


def _buys() -> tuple[dict[str, set[date]] | None, dict]:
    cache = cache_dir()
    _rows, coverage = load_deals(cache, _LOOKBACK_START, VALIDATION_END)
    months = sum(item.get("months_requested", 0) for item in coverage.values())
    missing = sum(item.get("months_missing", 0) for item in coverage.values())
    if months == 0 or missing == months:
        return None, coverage
    buys: dict[str, set[date]] = defaultdict(set)
    for row in _rows:
        if str(row.get("side")) != "buy":
            continue
        symbol = str(row.get("symbol") or "").upper()
        stamp = row.get("date")
        if symbol and isinstance(stamp, date) and stamp < TEST_START:
            buys[symbol].add(stamp)
    coverage["buy_symbols"] = len(buys)
    coverage["buy_rows"] = sum(len(days) for days in buys.values())
    return buys, coverage


def _current_sector_rows() -> list[dict]:
    """The file on disk has no as-of date. It is refused by accept_sector_membership."""
    path = Path(__file__).resolve().parents[3] / "data" / "universe" / "ind_nifty50list.csv"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) >= 3:
            rows.append({"symbol": parts[2], "industry": parts[1]})
    return rows


def _cash_yield(sessions: list[date]) -> pd.Series:
    path = artifact_dir() / "cash_sweep.json"
    if not path.exists():
        return pd.Series(dtype="float64")
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = (payload.get("navs") or {}).get("103734") or []
    nav = pd.Series({date.fromisoformat(row["day"]): float(row["nav"]) for row in rows}).sort_index()
    nav = nav[nav.index < TEST_START]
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


def _write(payload: dict) -> None:
    trials = family_trials(len(payload["ran"]))
    _retie(payload["setups"], trials)
    payload["trials"] = trials
    payload["enabled"] = [row["id"] for row in payload["setups"] if row.get("ran") and (row.get("gate") or {}).get("pass")]
    root = artifact_dir()
    downside_path(root).write_text(json.dumps(payload, indent=2, default=_plain) + "\n", encoding="utf-8")
    (root / "strategy_gate_downside.md").write_text(_markdown(payload), encoding="utf-8")


def _markdown(payload: dict) -> str:
    lines = [
        "# Market-independent setups",
        "",
        "Paper only. No live order was sent. The window is 2016-01-01 through 2021-12-31. Nothing from 2022 was loaded.",
        "",
        payload["note"],
        "",
        f"Deflated Sharpe trials: {payload['trials']} ({payload['cumulative_search_stated_not_pooled']}).",
        "",
        "Pass or fail, in plain terms:",
        "",
    ]
    for row in payload["setups"]:
        if row.get("ran"):
            state = "PASS" if (row.get("gate") or {}).get("pass") else "FAIL"
            lines.append(f"- {row['id']}: {state}. {row.get('plain')}")
            validation = row.get("validation") or {}
            gate = row.get("gate") or {}
            lines.append(
                "  "
                f"Average trade ₹{_num(validation.get('avg_trade_pnl'))}. "
                f"Account net {_num(validation.get('net_return'))} includes idle cash credited with Quantum Liquid Direct, so a positive account net is not a winning stock trade. "
                f"Drawdown {_num(validation.get('max_drawdown'))}. "
                f"Walk-forward windows {gate.get('walk_forward_windows')}, "
                f"positive {_num(gate.get('walk_forward_positive_fraction'))}. "
                f"Deflated Sharpe probability {_num(gate.get('deflated_sharpe_probability'), 6)}."
            )
            capital_500 = row.get("capital_500") or {}
            trades_500 = capital_500.get("trades")
            if not trades_500:
                lines.append(
                    f"  At ₹500 the rule placed no stock trade. The net {_num(capital_500.get('net_return'))} is the liquid-fund credit on idle cash, not a stock profit."
                )
            else:
                lines.append(
                    f"  At ₹500 the same rule recorded {trades_500} trades and net {capital_500.get('net_return')}."
                )
        else:
            lines.append(f"- {row['id']}: not scored. {row.get('plain')}")
    upper = payload["upper_bound"]
    lines.extend(
        [
            "",
            f"## Upper bound ({upper['label']})",
            "",
            upper["description"],
            "",
            f"Down days with a liquid name: {upper['down_days']}.",
            f"Days on which at least one liquid name closed green: {upper['days_with_a_green_liquid_name']}.",
            f"Average number of liquid names that closed green: {_num(upper.get('mean_green_names'), 1)}.",
            f"Best same-day gross return, mean {_num(upper.get('mean_best_gross_return'), 3)}, median {_num(upper.get('median_best_gross_return'), 3)}.",
            "A close that moved more than 20% from the previous close was left out as a corporate-action print. The names that remain are often large up-moves, visible only after the close.",
            "Mean rupees if the whole book had been that stock, after costs: "
            + ", ".join(
                f"₹{label} → ₹{_num(value, 2)}"
                for label, value in (upper.get("mean_net_rupees_if_the_whole_book_had_been_that_stock") or {}).items()
            )
            + ".",
            "This name is chosen from the close that already happened. It was not passed through the gate and it is not enabled.",
            "",
            f"Enabled for the daily pilot: {payload['enabled'] or 'none'}.",
            "",
        ]
    )
    return "\n".join(lines)


def _num(value, digits: int = 3) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number != 0 and abs(number) < 10 ** (-digits):
        return f"{number:.2e}"
    return f"{number:.{digits}f}"


def _plain(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    raise TypeError(type(value).__name__)


