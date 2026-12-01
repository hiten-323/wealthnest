"""Score institutional-buying rules. The untouched test is not an input.

Thresholds live in `strategy.institutional` and are not chosen after a return.
A source that was not retrieved is omitted. It is not scored as a zero-trade trial.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.book import run_signal_book
from setu.backtest.metrics import walk_forward
from setu.data.amc_portfolios import aggregate_schemes, parse_workbook, portfolio_dir
from setu.data.bhav_history import cache_path, iter_weekdays, parse_bhav_zip
from setu.data.bulk_deals import load_deals
from setu.data.insider import pit_dir
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_confluence import _promoter_events
from setu.jobs.edge_study import _dividends, _public_metrics, build_liquid_returns
from setu.jobs.fetch_institutional import coverage_path
from setu.paths import artifact_dir
from setu.research.enablement import crop_through, evaluate_candidate
from setu.risk.engine import small_account_limits
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.confluence import REWARD_R, MIN_EDGE_MULTIPLE, PARTIAL_AT_R
from setu.strategy.costs import CostSchedule
from setu.strategy.institutional import (
    INSTITUTIONAL_IDEAS,
    entry_allowed,
    family_trials,
    holding_rose,
    is_institution_buy,
    last_session_on_or_before,
    next_session_after,
    previous_month,
    signal_date,
)
from setu.strategy.lowprice import MAX_BAR_RANGE, MIN_MEDIAN_TURNOVER, TURNOVER_LOOKBACK
from setu.timeutil import now_ist

_PANEL = "bhav_panel_2015_2021.pkl"
_BHAV_START = date(2015, 1, 1)
_DEAL_START = date(2010, 1, 1)
_REPORT_CAPITALS = (1_000, GATE_CAPITAL)


def run_institutional() -> dict:
    print("institutional panel", flush=True)
    panel = _panel()
    keep = ["symbol", "series", "open", "high", "low", "close", "turnover", "isin", "date"]
    panel = panel.loc[:, [column for column in keep if column in panel.columns]].copy()
    print(f"institutional rows {len(panel)} symbols {panel['symbol'].nunique() if not panel.empty else 0}", flush=True)
    benchmark, cash_yield, market_notes = _market()
    sessions = _sessions(panel, benchmark)
    bhav_rows = int(len(panel))
    bhav_symbols = int(panel["symbol"].nunique()) if bhav_rows else 0
    session_set = set(sessions)
    nxt = {sessions[index]: sessions[index + 1] for index in range(len(sessions) - 1)}
    previous = {sessions[index]: sessions[index - 1] for index in range(1, len(sessions))}
    bars, liquid, tapes = _bars(panel)
    isin_map = _isin_history(panel)
    del panel
    import gc
    gc.collect()
    deals, deal_coverage = load_deals(cache_dir(), _DEAL_START, VALIDATION_END)
    bulk_entries, bulk_notes = _bulk_entries(deals, liquid, sessions)
    portfolios = _portfolios(isin_map)
    pit_ready = any(pit_dir(cache_dir()).glob("*.json"))
    promoter_entries: dict[str, set[date]] = {}
    promoter_notes: dict = {"ran": False}
    needs_promoter = (bulk_entries is not None and pit_ready) or (portfolios["ready"] and pit_ready)
    if needs_promoter and sessions:
        print("institutional promoter", flush=True)
        signals, promoter_notes = _promoter_events(bars, {}, sessions, session_set, nxt, previous)
        promoter_notes["ran"] = True
        promoter_entries = _promote_entries(signals, nxt)
    ran: list[str] = []
    entry_map: dict[str, dict[str, set[date]]] = {}
    if bulk_entries is not None:
        ran.append("institution_bulk_buy")
        entry_map["institution_bulk_buy"] = bulk_entries
        if promoter_notes.get("ran"):
            ran.append("institution_bulk_and_promoter")
            entry_map["institution_bulk_and_promoter"] = _overlap(bulk_entries, promoter_entries)
    if portfolios["ready"]:
        mf_entries = _mf_entries(portfolios["aggregate"], portfolios["months"], portfolios["isin_map"], liquid, sessions)
        ran.append("mf_holding_rise")
        entry_map["mf_holding_rise"] = mf_entries
        if promoter_notes.get("ran"):
            ran.append("mf_holding_rise_and_promoter")
            entry_map["mf_holding_rise_and_promoter"] = _overlap(mf_entries, promoter_entries)
    ideas = []
    for idea in INSTITUTIONAL_IDEAS:
        if idea.id not in entry_map:
            continue
        print(f"institutional book {idea.id}", flush=True)
        ideas.append(_judge(idea, entry_map[idea.id], tapes, benchmark, cash_yield, sessions, family_trials(len(ran))))
    enabled = [row["id"] for row in ideas if row["gate"].get("pass")]
    payload = {
        "generated_at": now_ist().isoformat(),
        "trials": family_trials(len(ran)),
        "prior_evidence_trials": 18,
        "new_trials": len(ran),
        "cumulative_search_stated_not_pooled": "7 + 9 + 3 + 18 + new_trials. Deflated Sharpe uses 18 + new_trials only.",
        "ran": ran,
        "enabled": enabled,
        "test_window_used": False,
        "test_window_note": (
            f"Prices and deals stop at {VALIDATION_END.isoformat()}. "
            f"The window from {TEST_START.isoformat()} was not loaded."
        ),
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "ideas": ideas,
        "deals": {**deal_coverage, "signals": bulk_notes},
        "promoter": promoter_notes,
        "portfolios": portfolios["notes"],
        "market": market_notes,
        "bhav_rows": bhav_rows,
        "bhav_symbols": bhav_symbols,
        "sessions": len(sessions),
        "fetch_notes": _fetch_notes(),
        "rule": (
            "Scheme-count rise is the only holdings rule: at least one more scheme than the "
            "previous calendar month. A 0.50 percentage-point test was not run."
        ),
    }
    _write(payload)
    print(f"enabled={enabled} trials={payload['trials']}", flush=True)
    return payload


def _judge(idea, entries, tapes, benchmark, cash_yield, sessions, trials: int) -> dict:
    bench = benchmark.loc[benchmark.index.isin(sessions)] if sessions else benchmark.iloc[0:0]
    used = {symbol: _frame(tapes[symbol]) for symbol in entries if symbol in tapes and entries[symbol]}
    runs = {}
    for capital in _REPORT_CAPITALS:
        runs[capital] = run_signal_book(
            used,
            bench,
            entries,
            cash_yield,
            VALIDATION_START,
            VALIDATION_END,
            float(capital),
            limits=small_account_limits(),
            costs=CostSchedule(),
            strategy_id=idea.id,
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
    gate = evaluate_candidate(equity, gate_run.metrics, folded, cash_yield if cash_yield is not None else pd.Series(dtype="float64"), trials)
    small = runs[1_000]
    return {
        "id": idea.id,
        "description": idea.description,
        "entry_signals": sum(len(days) for days in entries.values()),
        "gate": gate,
        "validation": {
            **_public_metrics(gate_run.metrics),
            "avg_win": gate_run.metrics.get("avg_win"),
            "avg_loss": gate_run.metrics.get("avg_loss"),
        },
        "walk_forward": [
            {"start": row.get("start"), "end": row.get("end"), "net_return": row.get("net_return"), "trades": row.get("trades")}
            for row in folded
        ],
        "skips": gate_run.skips,
        "capital_1000": _public_metrics(small.metrics),
        "capital_1000000": _public_metrics(gate_run.metrics),
        "test_period_omitted": True,
    }


def _bulk_entries(deals, liquid, sessions):
    files = sum(1 for kind in ("bulk_deals", "block_deals") for path in (cache_dir() / "nse_bulk_block" / kind).glob("*.csv")) if (cache_dir() / "nse_bulk_block").exists() else 0
    notes = {
        "files": files,
        "rows": len(deals),
        "institution_buys": 0,
        "illiquid_or_not_eq": 0,
        "signals": 0,
    }
    if files == 0:
        return None, notes
    entries: dict[str, set[date]] = {}
    for row in deals:
        if not is_institution_buy(row["side"], row["client_name"]):
            continue
        notes["institution_buys"] += 1
        if row["date"] not in liquid.get(row["symbol"], ()):
            notes["illiquid_or_not_eq"] += 1
            continue
        entry = next_session_after(sessions, row["date"])
        if not entry_allowed(entry):
            continue
        entries.setdefault(row["symbol"], set()).add(entry)
    notes["signals"] = sum(len(days) for days in entries.values())
    return entries, notes


def _promote_entries(signals: dict, nxt: dict) -> dict[str, set[date]]:
    entries: dict[str, set[date]] = {}
    for symbol, days in signals.items():
        for day in days:
            entry = nxt.get(day)
            if entry_allowed(entry):
                entries.setdefault(symbol, set()).add(entry)
    return entries


def _overlap(left: dict, right: dict) -> dict[str, set[date]]:
    out = {}
    for symbol, days in left.items():
        shared = days & right.get(symbol, set())
        if shared:
            out[symbol] = set(shared)
    return out


def _mf_entries(aggregate, months, isin_map, liquid, sessions) -> dict[str, set[date]]:
    entries: dict[str, set[date]] = {}
    for (month, isin), current in aggregate.items():
        if month >= date(2022, 1, 1):
            continue
        prior_month = previous_month(month)
        if prior_month not in months:
            previous = None
        else:
            previous = aggregate.get((prior_month, isin), {"schemes": 0})["schemes"]
        if not holding_rose(previous, current["schemes"]):
            continue
        usable = signal_date(month, None)
        known = last_session_on_or_before(sessions, usable)
        entry = next_session_after(sessions, usable)
        if known is None or not entry_allowed(entry):
            continue
        symbol = _symbol_asof(isin_map, isin, known)
        if symbol is None or known not in liquid.get(symbol, ()):
            continue
        entries.setdefault(symbol, set()).add(entry)
    return entries


def _portfolios(isin_map: dict) -> dict:
    root = portfolio_dir(cache_dir())
    rows = []
    per_amc = {}
    folders = sorted(path for path in root.iterdir() if path.is_dir()) if root.exists() else []
    for folder in folders:
        parsed = 0
        failed = 0
        months = set()
        paths = [path for path in sorted(folder.glob("*")) if path.suffix.lower() in {".xls", ".xlsx", ".xlsb"}]
        for index, path in enumerate(paths, start=1):
            found, notes = parse_workbook(path, folder.name)
            if notes.get("error"):
                failed += 1
                continue
            kept = []
            for row in found:
                day = row["portfolio_day"]
                if isinstance(day, date) and day < TEST_START:
                    kept.append(row)
                    months.add(date(day.year, day.month, 1))
            parsed += len(kept)
            rows.extend(kept)
            if index % 40 == 0:
                print(f"portfolios {folder.name} {index}/{len(paths)} rows {len(rows)}", flush=True)
        per_amc[folder.name] = {"parsed_rows": parsed, "failed_files": failed, "months": sorted(day.isoformat() for day in months)}
    aggregate, months = aggregate_schemes(rows)
    return {
        "ready": bool(rows),
        "aggregate": aggregate,
        "months": months,
        "isin_map": isin_map,
        "notes": {
            "amcs_with_rows": sorted(name for name, row in per_amc.items() if row["parsed_rows"]),
            "parsed_rows": len(rows),
            "months": sorted(day.isoformat() for day in months),
            "per_amc": per_amc,
            "disclosure_dates": "No workbook stated a disclosure clock separate from the portfolio date. Signal dates are the 10th of the following month.",
        },
    }


def _isin_history(panel: pd.DataFrame) -> dict[str, list[tuple[date, str]]]:
    if panel.empty or "isin" not in panel.columns:
        return {}
    history: dict[str, list[tuple[date, str]]] = {}
    eq = panel[panel["series"].astype(str).str.upper() == "EQ"]
    for isin, symbol, day in zip(eq["isin"], eq["symbol"], eq["date"]):
        code = str(isin or "").strip().upper()
        if not code.startswith("INE"):
            continue
        history.setdefault(code, []).append((day, str(symbol).upper()))
    for code, pairs in history.items():
        pairs.sort()
        collapsed = []
        for day, symbol in pairs:
            if collapsed and collapsed[-1][0] == day:
                collapsed[-1] = (day, symbol)
            else:
                collapsed.append((day, symbol))
        history[code] = collapsed
    return history


def _symbol_asof(history: dict, isin: str, day: date) -> str | None:
    rows = history.get(isin)
    if not rows:
        return None
    lo = 0
    hi = len(rows)
    while lo < hi:
        mid = (lo + hi) // 2
        if rows[mid][0] <= day:
            lo = mid + 1
        else:
            hi = mid
    if lo == 0:
        return None
    return rows[lo - 1][1]


def _sessions(panel: pd.DataFrame, benchmark: pd.DataFrame) -> list[date]:
    if panel.empty or benchmark.empty:
        return []
    have = set(benchmark.index)
    days = sorted({day for day in panel["date"].tolist() if day in have and day <= VALIDATION_END})
    return days


def _frame(tape) -> pd.DataFrame:
    dates, opened, high, low, close, volume = tape
    return pd.DataFrame(
        {"open": opened, "high": high, "low": low, "close": close, "volume": volume},
        index=pd.Index(dates, name="date"),
    )


def _bars(panel: pd.DataFrame) -> tuple[dict, dict, dict]:
    """Close series for the promoter scan, plus compact tapes for the few names that are bought."""
    bars = {}
    liquid = {}
    tapes = {}
    if panel.empty:
        return bars, liquid, tapes
    for symbol, group in panel.groupby("symbol", sort=False):
        group = group.copy()
        group["_pref"] = np.where(group["series"].astype(str).str.upper().eq("EQ"), 1, 0)
        group = group.sort_values(["date", "_pref"]).drop_duplicates("date", keep="last")
        dates = group["date"].tolist()
        close = group["close"].to_numpy(float)
        high = group["high"].to_numpy(float)
        low = group["low"].to_numpy(float)
        opened = group["open"].to_numpy(float)
        turnover = group["turnover"].to_numpy(float)
        series = group["series"].astype(str).str.upper().to_numpy()
        median = np.full(len(turnover), np.nan)
        if len(turnover) >= TURNOVER_LOOKBACK:
            view = np.lib.stride_tricks.sliding_window_view(turnover, TURNOVER_LOOKBACK)
            median[TURNOVER_LOOKBACK - 1 :] = np.partition(view, TURNOVER_LOOKBACK // 2, axis=1)[:, TURNOVER_LOOKBACK // 2]
        span = np.where(close > 0, (high - low) / close, np.inf)
        flags = (median >= MIN_MEDIAN_TURNOVER) & (span <= MAX_BAR_RANGE) & (series == "EQ") & np.isfinite(median)
        liquid[symbol] = {day for day, flag in zip(dates, flags) if bool(flag)}
        volume = np.where(close > 0, turnover / close, 0.0)
        tapes[symbol] = (dates, opened, high, low, close, volume)
        bars[symbol] = pd.DataFrame({"close": close}, index=pd.Index(dates, name="date"))
    return bars, liquid, tapes


def _panel() -> pd.DataFrame:
    target = cache_dir() / _PANEL
    if target.exists():
        return pd.read_pickle(target)
    frames = []
    days = list(iter_weekdays(_BHAV_START, VALIDATION_END))
    for index, day in enumerate(days, start=1):
        path = cache_path(cache_dir() / "nse_bhav_cm", day)
        if not path.exists() or path.stat().st_size < 200:
            continue
        try:
            frame = parse_bhav_zip(path)
        except (OSError, ValueError, KeyError):
            continue
        if frame.empty:
            continue
        frame = frame.copy()
        frame["date"] = day
        frames.append(frame)
        if index % 250 == 0:
            print(f"panel {index}/{len(days)}", flush=True)
    if not frames:
        return pd.DataFrame(columns=["symbol", "series", "open", "high", "low", "close", "prev_close", "quantity", "turnover", "isin", "date"])
    panel = pd.concat(frames, ignore_index=True)
    panel.to_pickle(target)
    return panel


def _market() -> tuple[pd.DataFrame, pd.Series, dict]:
    nifty_path = cache_dir() / "nifty_2014_2021.pkl"
    liquid_path = cache_dir() / "liquidbees_2014_2021.pkl"
    notes = {"nifty": nifty_path.exists(), "liquid": liquid_path.exists()}
    if not nifty_path.exists():
        return pd.DataFrame(), pd.Series(dtype="float64"), notes
    benchmark = pd.read_pickle(nifty_path)
    benchmark.index = [_as_date(value) for value in benchmark.index]
    benchmark = benchmark[benchmark.index <= VALIDATION_END]
    benchmark = benchmark[~pd.Index(benchmark.index).duplicated(keep="last")].sort_index()
    dividends = _dividends().get("LIQUIDBEES.NS")
    liquid_frame = pd.read_pickle(liquid_path) if liquid_path.exists() else pd.DataFrame()
    cash_yield, yield_notes = build_liquid_returns(liquid_frame, dividends)
    cash_yield = cash_yield[cash_yield.index <= VALIDATION_END] if len(cash_yield) else cash_yield
    notes["yield"] = yield_notes
    return benchmark, cash_yield, notes


def _as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return value.date()


def _fetch_notes() -> dict:
    path = coverage_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _write(payload: dict) -> None:
    folder = artifact_dir()
    (folder / "strategy_gate_institutional.json").write_text(json.dumps(_jsonable(payload), indent=2), encoding="utf-8")
    (folder / "strategy_gate_institutional.md").write_text(render_institutional(payload), encoding="utf-8")
    enabled = {
        "generated_at": payload["generated_at"],
        "enabled": payload["enabled"],
        "trials": payload["trials"],
        "new_trials": payload["new_trials"],
        "test_window_used": False,
    }
    (folder / "strategy_gate_institutional_enabled.json").write_text(json.dumps(enabled, indent=2), encoding="utf-8")


def render_institutional(payload: dict) -> str:
    lines = [
        "# Institutional buying",
        "",
        f"Generated {payload['generated_at']}.",
        "",
        f"New variants scored: {payload['new_trials']}. Deflated Sharpe trials: {payload['trials']} "
        f"({payload['prior_evidence_trials']} already-run evidence trials plus the variants scored here). "
        f"Cumulative search, not pooled into that probability: {payload['cumulative_search_stated_not_pooled']}",
        f"Enabled for paper: {payload['enabled'] or '[]'}.",
        f"Test window used: {payload['test_window_used']}. {payload['test_window_note']}",
        "",
        payload["rule"],
        "",
        "The gate is unchanged: 2016–2021, ₹10,00,000, ₹15.93 DP, the same hurdles. "
        "₹1,000 is the same book, not another trial.",
        "",
    ]
    if not payload["ideas"]:
        lines.append("No new variant was scored. No deflated Sharpe was recomputed.")
        lines.append("")
    for row in payload["ideas"]:
        gate = row["gate"]
        validation = row["validation"] or {}
        small = row.get("capital_1000") or {}
        lines.append(
            f"- `{row['id']}`: {'PASS' if gate.get('pass') else 'FAIL'} {', '.join(gate.get('reasons') or [])}. "
            f"Signals {row['entry_signals']}. Trades {validation.get('trades')}. "
            f"Hit rate {_fmt(validation.get('win_rate'))}. "
            f"Avg win {_fmt(validation.get('avg_win'))}. Avg loss {_fmt(validation.get('avg_loss'))}. "
            f"Net {_fmt(validation.get('net_return'))}. PF {_fmt(validation.get('profit_factor'))}. "
            f"Max DD {_fmt(validation.get('max_drawdown'))}. "
            f"Expectancy {_fmt(validation.get('avg_trade_pnl'))}. "
            f"DSR p {_fmt(gate.get('deflated_sharpe_probability'))}. "
            f"Walk-forward {gate.get('walk_forward_windows')} windows, positive {_fmt(gate.get('walk_forward_positive_fraction'))}. "
            f"₹10,00,000 ending {_fmt(validation.get('ending_equity'))}, costs {_fmt(validation.get('costs'))}. "
            f"₹1,000 trades {small.get('trades')}, net {_fmt(small.get('net_return'))}, ending {_fmt(small.get('ending_equity'))}, costs {_fmt(small.get('costs'))}."
        )
    lines.extend(["", "## Coverage", ""])
    lines.append(f"Bhavcopy rows {payload['bhav_rows']}, symbols {payload['bhav_symbols']}, shared sessions {payload['sessions']}.")
    lines.append(f"Deals: {json.dumps(payload['deals'], default=str)}.")
    lines.append(f"Promoter refill: {json.dumps(payload['promoter'], default=str)}.")
    lines.append(f"Portfolios: {json.dumps(payload['portfolios'], default=str)}.")
    lines.append(f"Market: {json.dumps(payload['market'], default=str)}.")
    fetch = payload.get("fetch_notes") or {}
    if fetch.get("bse"):
        lines.append(f"BSE probe: {json.dumps(fetch['bse'], default=str)}.")
    if fetch.get("amc"):
        lines.append("AMC pages:")
        for name, row in fetch["amc"].items():
            pages = ", ".join(
                f"{item.get('url')} status {item.get('status', item.get('error'))}"
                for item in row.get("pages") or []
            )
            lines.append(
                f"- {name}: links {row.get('links')}, downloaded {row.get('downloaded')}, failed {row.get('failed')}. {pages}"
            )
    if fetch.get("disclosures"):
        lines.append(f"Disclosure download: {json.dumps(fetch['disclosures'], default=str)}.")
    lines.append("")
    return "\n".join(lines)


def _fmt(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    if isinstance(value, float) and value != value:
        return None
    return value


def load_institutional_enabled() -> list[str]:
    """Paper ids from this search. A missing file enables nothing."""
    path = artifact_dir() / "strategy_gate_institutional_enabled.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    allowed = {idea.id for idea in INSTITUTIONAL_IDEAS}
    return [item for item in payload.get("enabled") or [] if item in allowed]
