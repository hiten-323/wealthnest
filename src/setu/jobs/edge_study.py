"""Run the seven pre-registered candidates and enable only those that clear the gate.

The untouched test is measured after enablement, and only for a candidate that already passed.
Failed candidates do not get a test-period result.
"""

from __future__ import annotations

import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from setu.backtest.book import run_signal_book
from setu.backtest.metrics import max_drawdown, period_metrics, walk_forward
from setu.data.financials import FinancialBook, QuarterFact
from setu.data.universe import load_nifty200
from setu.events.facts import interpret_filing
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_data import announcement_dir, dividend_path, facts_path, manifest_path
from setu.paths import artifact_dir
from setu.research.enablement import choose_idle_baseline, crop_through, evaluate_candidate
from setu.research.stats import bootstrap_trades
from setu.strategy.candidates import (
    CAPITAL_GRID,
    CANDIDATES,
    DATA_START,
    GATE_CAPITAL,
    TEST_START,
    VALIDATION_END,
    VALIDATION_START,
    trials,
)
from setu.strategy.signals import event_entries, price_entries
from setu.timeutil import IST, now_ist, parse_ist

_PRICE = "prices_n200_2006_20261021.pkl"
_SKIP = {"LIQUIDBEES.NS", "NIFTYBEES.NS"}


def run_edge_study(workers: int = 4) -> dict:
    prices = pd.read_pickle(cache_dir() / _PRICE)
    frames = prices["frames"]
    listings = load_nifty200()
    bars = _bars(frames)
    benchmark = frames["^NSEI"]
    liquid = frames["LIQUIDBEES.NS"]
    bees = frames.get("NIFTYBEES.NS")
    dividends = _dividends()
    cash_yield, yield_notes = build_liquid_returns(liquid, dividends.get("LIQUIDBEES.NS"))
    events, event_notes = load_cached_events(listings)
    financials, financial_notes = load_financial_book()
    coverage = _coverage(listings, frames, benchmark, liquid, bees, yield_notes, event_notes, financial_notes, prices.get("errors"))

    entry_map = {}
    for candidate in CANDIDATES:
        if candidate.needs_events:
            entry_map[candidate.id] = event_entries(
                candidate.id, events, bars, benchmark, financials, VALIDATION_START, VALIDATION_END
            )
        else:
            entry_map[candidate.id] = price_entries(
                candidate.id, bars, benchmark, financials, VALIDATION_START, VALIDATION_END
            )

    specs = []
    for candidate in CANDIDATES:
        entries = {symbol: sorted(days) for symbol, days in entry_map[candidate.id].items() if days}
        specs.append(
            {
                "candidate_id": candidate.id,
                "entries": entries,
                "yield": cash_yield,
                "price_path": str(cache_dir() / _PRICE),
                "start": VALIDATION_START,
                "end": VALIDATION_END,
                "capitals": list(CAPITAL_GRID),
            }
        )
    simulated = _simulate_all(specs, workers)

    liquid_validation = _compound_return(cash_yield, VALIDATION_START, VALIDATION_END)
    nifty_validation = _price_return(benchmark, VALIDATION_START, VALIDATION_END)
    # The choice is fixed here, before any test-period number is computed.
    recommendation = choose_idle_baseline(
        liquid_validation["net_return"],
        liquid_validation["max_drawdown"],
        nifty_validation["net_return"],
        nifty_validation["max_drawdown"],
    )
    recommendation["validation"] = {"liquid_fund": liquid_validation, "nifty_price_index": nifty_validation}

    candidates_out = []
    enabled: list[str] = []
    for candidate in CANDIDATES:
        block = _judge(candidate, simulated.get(candidate.id), cash_yield, liquid_validation, nifty_validation)
        candidates_out.append(block)
        if block["gate"]["pass"]:
            enabled.append(candidate.id)

    last_session = _last_date(benchmark)
    test_runs = []
    for candidate_id in enabled:
        test_runs.append(_report_passer(candidate_id, bars, benchmark, financials, events, cash_yield, last_session))

    recommendation["untouched_test"] = {
        "used_for_selection": False,
        "liquid_fund": _compound_return(cash_yield, TEST_START, _yield_end(cash_yield, last_session)),
        "nifty_price_index": _price_return(benchmark, TEST_START, last_session),
        "note": "These test-window figures were computed after the validation choice. They did not select it.",
    }
    recommendation["context_not_used_for_selection"] = {
        "nifty_2008_2009": _price_return(benchmark, date(2008, 1, 1), date(2009, 12, 31)),
        "nifty_2020": _price_return(benchmark, date(2020, 1, 1), date(2020, 12, 31)),
        "liquid_2008_2009": "No LIQUIDBEES dividend is on the Yahoo tape before 2013-01-31, so no 2008-09 yield is reported.",
        "liquid_2020": _compound_return(cash_yield, date(2020, 1, 1), date(2020, 12, 31)),
    }

    payload = {
        "generated_at": now_ist().isoformat(),
        "trials": trials(),
        "configurations_tried": trials(),
        "capital_levels_are_not_extra_trials": True,
        "gate_capital_inr": GATE_CAPITAL,
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "test_start": TEST_START.isoformat(),
        "data_start_requested": DATA_START.isoformat(),
        "enabled": enabled,
        "default_state": "cash" if not enabled else "enabled_candidates_only",
        "candidates": candidates_out,
        "passers_including_test": test_runs,
        "recommendation": recommendation,
        "coverage": coverage,
        "guarantee": "None. A passing gate is a historical measurement on this sample, not a promise of future profit.",
    }
    _write(payload)
    return payload


def simulate_candidate(spec: dict) -> dict:
    """Validation window only. The worker does not see a test date."""
    prices = pd.read_pickle(spec["price_path"])
    frames = prices["frames"]
    bars = _bars(frames)
    benchmark = frames["^NSEI"]
    entries = {symbol: set(days) for symbol, days in spec["entries"].items()}
    entry_count = sum(len(days) for days in entries.values())
    runs = {}
    capitals = [float(value) for value in spec["capitals"]]
    for capital in capitals:
        if entry_count == 0 and capital != GATE_CAPITAL:
            continue
        runs[capital] = run_signal_book(
            bars,
            benchmark,
            entries,
            spec["yield"],
            spec["start"],
            spec["end"],
            capital,
            strategy_id=spec["candidate_id"],
        )
    return {"id": spec["candidate_id"], "entry_signals": entry_count, "runs": runs, "error": None}


def build_liquid_returns(closes: pd.DataFrame, dividends: pd.Series | None) -> tuple[pd.Series, dict]:
    """Ex-date dividend divided by the previous close. Other sessions inside the tape are zero.

    Sessions before the first dividend and after the last one are absent, not filled with a rate.
    """
    close = _close_series(closes)
    if dividends is None or len(dividends) == 0 or close.empty:
        return pd.Series(dtype="float64"), {"dividend_rows": 0, "credited_ex_dates": 0}
    amounts = dividends.copy()
    amounts.index = [_as_date(value) for value in amounts.index]
    amounts = amounts.groupby(level=0).sum().sort_index()
    first = amounts.index.min()
    last = amounts.index.max()
    sessions = [day for day in close.index if first <= day <= last]
    out = pd.Series(0.0, index=sessions, dtype="float64")
    credited = 0
    skipped = 0
    for ex_date, amount in amounts.items():
        if ex_date not in out.index:
            skipped += 1
            continue
        loc = close.index.get_loc(ex_date)
        if not isinstance(loc, int) or loc == 0:
            skipped += 1
            continue
        previous = float(close.iloc[loc - 1])
        if previous <= 0:
            skipped += 1
            continue
        out.loc[ex_date] = float(amount) / previous
        credited += 1
    return out, {
        "first_dividend": str(first),
        "last_dividend": str(last),
        "dividend_rows": int(len(amounts)),
        "dividend_sum_inr": float(amounts.sum()),
        "credited_ex_dates": credited,
        "ex_dates_not_on_a_cached_session": skipped,
        "coverage_sessions": int(len(out)),
    }


def load_cached_events(listings) -> tuple[list[dict], dict]:
    names = {row.symbol: row.name for row in listings}
    events = []
    rows = 0
    files = 0
    unparsed = 0
    by_type: dict[str, int] = {}
    folder = announcement_dir()
    if not folder.exists():
        return [], {"files": 0, "rows": 0, "by_type": {}}
    for path in sorted(folder.glob("*.json")):
        files += 1
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, list):
            continue
        symbol = path.stem
        for row in payload:
            if not isinstance(row, dict):
                continue
            rows += 1
            published = parse_ist(str(row.get("an_dt") or row.get("sort_date") or ""))
            if published is None:
                unparsed += 1
                continue
            title = str(row.get("desc") or "")
            body = str(row.get("attchmntText") or "")
            classification, facts = interpret_filing(title, body, title, names.get(symbol, ""))
            by_type[classification.event_type] = by_type.get(classification.event_type, 0) + 1
            events.append(
                {
                    "symbol": str(row.get("symbol") or symbol),
                    "event_type": classification.event_type,
                    "published_at": published,
                    "subject_scope": facts.subject_scope,
                    "order_value_inr": facts.order_value_inr,
                    "title": title,
                }
            )
    return events, {"files": files, "rows": rows, "unparsed_timestamps": unparsed, "by_type": by_type}


def load_financial_book() -> tuple[FinancialBook, dict]:
    path = facts_path()
    if not path.exists():
        return FinancialBook([]), {"statements": 0, "loaded": False}
    raw = pd.read_pickle(path)
    rows = []
    for item in raw:
        published = datetime.fromisoformat(item["published_at"])
        if published.tzinfo is None:
            published = published.replace(tzinfo=IST)
        rows.append(
            QuarterFact(
                symbol=item["symbol"],
                published_at=published,
                period_start=date.fromisoformat(item["period_start"]),
                period_end=date.fromisoformat(item["period_end"]),
                consolidated=bool(item["consolidated"]),
                revenue=item.get("revenue"),
                operating_profit=item.get("operating_profit"),
                operating_profit_line=item.get("operating_profit_line") or "",
                net_profit=item.get("net_profit"),
                eps=item.get("eps"),
                debt=item.get("debt"),
                operating_cash_flow=item.get("operating_cash_flow"),
                source_url=item.get("source_url") or "",
            )
        )
    book = FinancialBook(rows)
    notes = book.coverage()
    notes["loaded"] = True
    return book, notes


def _judge(candidate, simulated, cash_yield, liquid_validation, nifty_validation, trial_count: int | None = None) -> dict:
    description = candidate.description
    if simulated is None or simulated.get("error"):
        return {
            "id": candidate.id,
            "family": candidate.family,
            "description": description,
            "entry_signals": 0,
            "gate": {"pass": False, "reasons": ["simulation_failed"], "trials": trials() if trial_count is None else trial_count},
            "validation": None,
            "capital_grid": [],
            "minimum_capital_ending_above_start": None,
        }
    runs = simulated["runs"]
    gate_run = runs.get(GATE_CAPITAL) or runs.get(float(list(runs)[0]))
    equity = crop_through(gate_run.equity, VALIDATION_END)
    trades = [trade for trade in gate_run.trades if trade.exit_date <= VALIDATION_END]
    folded = walk_forward(equity, gate_run.benchmark, trades)
    gate = evaluate_candidate(equity, gate_run.metrics, folded, cash_yield, trials() if trial_count is None else trial_count)
    y2020 = period_metrics(equity, gate_run.benchmark, trades, date(2020, 1, 1), date(2020, 12, 31))
    grid = _capital_grid(simulated["entry_signals"], runs, gate_run)
    positive = [row for row in grid if row["ending_equity"] is not None and row["ending_equity"] > row["starting_equity"]]
    minimum = min(positive, key=lambda row: row["starting_equity"]) if positive else None
    bootstrap = bootstrap_trades([trade.pnl for trade in trades], GATE_CAPITAL)
    return {
        "id": candidate.id,
        "family": candidate.family,
        "description": description,
        "needs_events": getattr(candidate, "needs_events", False),
        "needs_financials": getattr(candidate, "needs_financials", False),
        "entry_signals": simulated["entry_signals"],
        "gate": gate,
        "validation": _public_metrics(gate_run.metrics),
        "validation_2020_inside_validation": _public_metrics(y2020) if y2020 else {"sessions": 0},
        "walk_forward": [
            {"start": row.get("start"), "end": row.get("end"), "net_return": row.get("net_return"), "trades": row.get("trades")}
            for row in folded
        ],
        "bootstrap_validation_trades": bootstrap,
        "skips": gate_run.skips,
        "capital_grid": grid,
        "minimum_capital_ending_above_start": None if minimum is None else minimum["starting_equity"],
        "minimum_capital_note": (
            None
            if minimum is None
            else "Smallest tested capital whose validation ending equity is above the start. This is not a gate pass."
        ),
        "validation_liquid_fund": liquid_validation,
        "validation_nifty_price_index": nifty_validation,
        "test_period_omitted": not gate["pass"],
    }


def _capital_grid(entry_signals: int, runs: dict, gate_run) -> list[dict]:
    rows = []
    gate_end = gate_run.metrics.get("ending_equity")
    ratio = None if not gate_end else float(gate_end) / GATE_CAPITAL
    for capital in CAPITAL_GRID:
        run = runs.get(float(capital))
        if run is None and entry_signals == 0 and ratio is not None:
            rows.append(
                {
                    "starting_equity": capital,
                    "ending_equity": capital * ratio,
                    "net_return": ratio - 1.0,
                    "trades": 0,
                    "costs": 0.0,
                    "max_drawdown": gate_run.metrics.get("max_drawdown"),
                    "copied_from_gate_capital_because_there_were_no_entries": True,
                }
            )
            continue
        if run is None:
            rows.append({"starting_equity": capital, "ending_equity": None, "trades": None})
            continue
        metrics = run.metrics
        rows.append(
            {
                "starting_equity": capital,
                "ending_equity": metrics.get("ending_equity"),
                "net_return": metrics.get("net_return"),
                "trades": metrics.get("trades"),
                "costs": metrics.get("costs"),
                "max_drawdown": metrics.get("max_drawdown"),
                "profit_factor": metrics.get("profit_factor"),
                "copied_from_gate_capital_because_there_were_no_entries": False,
            }
        )
    return rows


def _report_passer(candidate_id, bars, benchmark, financials, events, cash_yield, last_session) -> dict:
    """Called only after the gate has already accepted this id."""
    candidate = next(item for item in CANDIDATES if item.id == candidate_id)
    if candidate.needs_events:
        entries = event_entries(candidate.id, events, bars, benchmark, financials, DATA_START, last_session)
    else:
        entries = price_entries(candidate.id, bars, benchmark, financials, DATA_START, last_session)
    run = run_signal_book(
        bars, benchmark, entries, cash_yield, DATA_START, last_session, GATE_CAPITAL, strategy_id=candidate.id
    )
    test = period_metrics(run.equity, run.benchmark, run.trades, TEST_START, last_session)
    crisis = period_metrics(run.equity, run.benchmark, run.trades, date(2008, 1, 1), date(2009, 12, 31))
    year_2020 = period_metrics(run.equity, run.benchmark, run.trades, date(2020, 1, 1), date(2020, 12, 31))
    return {
        "id": candidate.id,
        "gate_capital_inr": GATE_CAPITAL,
        "full_sample_note": "This rerun happened after enablement. Event filings on disk still end in 2021, so an event candidate's test window can only trade filings that were already in the validation tape and filled on or before 2021-12-31.",
        "test": _public_metrics(test) if test else {"sessions": 0},
        "calendar_2008_2009": _public_metrics(crisis) if crisis else {"sessions": 0},
        "calendar_2020": _public_metrics(year_2020) if year_2020 else {"sessions": 0},
    }


def _simulate_all(specs: list[dict], workers: int) -> dict[str, dict]:
    if workers <= 1:
        return {spec["candidate_id"]: simulate_candidate(spec) for spec in specs}
    found: dict[str, dict] = {}
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        futures = {pool.submit(simulate_candidate, spec): spec["candidate_id"] for spec in specs}
        for future in as_completed(futures):
            candidate_id = futures[future]
            try:
                found[candidate_id] = future.result()
            except Exception as exc:
                found[candidate_id] = {"id": candidate_id, "error": f"{exc.__class__.__name__}: {exc}", "runs": {}, "entry_signals": 0}
    return found


def _compound_return(yields: pd.Series, start: date, end: date) -> dict:
    if yields is None or yields.empty:
        return {"net_return": None, "max_drawdown": None, "sessions": 0, "start": str(start), "end": str(end)}
    window = yields.loc[(yields.index >= start) & (yields.index <= end)]
    if window.empty:
        return {"net_return": None, "max_drawdown": None, "sessions": 0, "start": str(start), "end": str(end)}
    wealth = (1.0 + window.astype(float)).cumprod()
    return {
        "net_return": float(wealth.iloc[-1] - 1.0),
        "max_drawdown": max_drawdown(wealth),
        "sessions": int(len(window)),
        "start": str(window.index[0]),
        "end": str(window.index[-1]),
    }


def _price_return(frame: pd.DataFrame, start: date, end: date) -> dict:
    close = _close_series(frame)
    window = close.loc[(close.index >= start) & (close.index <= end)]
    if len(window) < 2 or float(window.iloc[0]) <= 0:
        return {"net_return": None, "max_drawdown": None, "sessions": int(len(window)), "start": str(start), "end": str(end)}
    wealth = window / float(window.iloc[0])
    return {
        "net_return": float(window.iloc[-1] / window.iloc[0] - 1.0),
        "max_drawdown": max_drawdown(wealth),
        "sessions": int(len(window)),
        "start": str(window.index[0]),
        "end": str(window.index[-1]),
        "start_close": float(window.iloc[0]),
        "end_close": float(window.iloc[-1]),
    }


def _coverage(listings, frames, benchmark, liquid, bees, yield_notes, event_notes, financial_notes, price_errors) -> dict:
    missing = [row.symbol for row in listings if f"{row.symbol}.NS" not in frames]
    bench = _close_series(benchmark)
    liquid_close = _close_series(liquid)
    bees_close = _close_series(bees) if bees is not None else pd.Series(dtype="float64")
    manifest = {}
    if manifest_path().exists():
        try:
            manifest = json.loads(manifest_path().read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {"unreadable": True}
    mismatched = 0
    for symbol in (row.symbol for row in listings):
        frame = frames.get(f"{symbol}.NS")
        if frame is None or frame.empty or "adj_close" not in frame.columns:
            continue
        close = frame["close"].astype(float)
        adjusted = frame["adj_close"].astype(float)
        base = close.replace(0, pd.NA)
        gap = (close - adjusted).abs() / base
        if gap.notna().any() and float(gap.max()) > 0.01:
            mismatched += 1
    return {
        "universe": "Current Nifty 200 constituents from data/universe/ind_nifty200list.csv. Not a point-in-time membership history. Survivorship remains.",
        "constituents": len(listings),
        "price_frames_missing": missing,
        "price_download_errors": price_errors or [],
        "prices": "Yahoo Finance daily bars, auto_adjust False. Split jumps remain in the open/high/low/close used for signals.",
        "symbols_whose_last_close_differs_from_adj_close_by_more_than_1pct": mismatched,
        "benchmark": {
            "symbol": "^NSEI",
            "first": None if bench.empty else str(bench.index[0]),
            "last": None if bench.empty else str(bench.index[-1]),
            "sessions": int(len(bench)),
            "last_close": None if bench.empty else float(bench.iloc[-1]),
            "note": "Price index. Yahoo reports no dividend adjustment on this series.",
        },
        "liquidbees": {
            "first": None if liquid_close.empty else str(liquid_close.index[0]),
            "last": None if liquid_close.empty else str(liquid_close.index[-1]),
            "last_close": None if liquid_close.empty else float(liquid_close.iloc[-1]),
            "yield": yield_notes,
            "note": "The yield is the cash dividend divided by the previous close. A ₹500 account cannot buy one unit while the unit price is near ₹1,000. The study credits a fractional yield, which is not the same as holding a whole unit.",
        },
        "niftybees": {
            "first": None if bees_close.empty else str(bees_close.index[0]),
            "last": None if bees_close.empty else str(bees_close.index[-1]),
            "last_close": None if bees_close.empty else float(bees_close.iloc[-1]),
            "yahoo_dividend_rows": _dividend_rows("NIFTYBEES.NS"),
        },
        "announcements": event_notes,
        "announcement_text": "Exchange description and attachment blurb. PDFs were not parsed for this search. A buyback or dividend that is only inside a PDF is absent.",
        "financials": financial_notes,
        "manifest": {key: manifest.get(key) for key in ("complete", "announcement_errors", "financial_list_errors", "xbrl_jobs", "xbrl_parsed", "xbrl_failed", "statements") if manifest},
        "bse": "Not used. The earlier BSE announcement call returned HTTP 403. No BSE rows were added.",
    }


def _dividend_rows(symbol: str) -> int | None:
    if not dividend_path().exists():
        return None
    payload = pd.read_pickle(dividend_path())
    series = payload.get(symbol) if isinstance(payload, dict) else None
    if series is None:
        return None
    return int(len(series))


def _dividends() -> dict:
    if not dividend_path().exists():
        return {}
    payload = pd.read_pickle(dividend_path())
    return payload if isinstance(payload, dict) else {}


def _public_metrics(metrics: dict) -> dict:
    keep = (
        "net_return", "cagr", "max_drawdown", "sharpe_rf0", "profit_factor", "trades", "win_rate",
        "avg_trade_pnl", "costs", "ending_equity", "benchmark_return", "benchmark_relative_return",
        "worst_trade", "worst_day", "worst_month", "longest_losing_streak", "loss_probability",
        "start", "end", "sessions", "starting_equity",
    )
    return {key: _plain(metrics.get(key)) for key in keep if key in metrics}


def _plain(value):
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return value
    return value


def _bars(frames: dict) -> dict[str, pd.DataFrame]:
    bars = {}
    for key, frame in frames.items():
        if not str(key).endswith(".NS") or key in _SKIP:
            continue
        bars[str(key)[:-3]] = frame
    return bars


def _close_series(frame: pd.DataFrame) -> pd.Series:
    if frame is None or frame.empty or "close" not in frame.columns:
        return pd.Series(dtype="float64")
    close = frame["close"].astype(float).copy()
    close.index = [_as_date(value) for value in close.index]
    close = close[~pd.Index(close.index).duplicated(keep="last")].sort_index()
    return close


def _as_date(value):
    if isinstance(value, date) and not hasattr(value, "hour"):
        return value
    if hasattr(value, "date"):
        return value.date()
    return value


def _last_date(frame: pd.DataFrame) -> date:
    return _close_series(frame).index.max()


def _yield_end(yields: pd.Series, last_session: date) -> date:
    if yields is None or yields.empty:
        return last_session
    capped = [day for day in yields.index if day <= last_session]
    return max(capped) if capped else last_session


def _write(payload: dict) -> None:
    folder = artifact_dir()
    text = json.dumps(_jsonable(payload), indent=2)
    target = folder / "strategy_gate.json"
    temporary = folder / "strategy_gate.json.tmp"
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(target)
    (folder / "strategy_gate.md").write_text(render_report(payload), encoding="utf-8")


def render_report(payload: dict) -> str:
    lines = [
        "# Strategy gate",
        "",
        f"Generated {payload['generated_at']}.",
        "",
        "A candidate may place a paper order only if it cleared the pre-registered gate on the validation window and on the walk-forward slices of that same window. The gate was judged at ₹10,00,000 so the result is about edge after costs, not about the ₹75 order cap on a ₹500 account. Capital levels are a cost check. They are not extra trials.",
        "",
        f"Configurations tried: {payload['configurations_tried']}. The deflated Sharpe uses that trial count for every candidate.",
        "",
        "Validation is 2016-01-01 through 2021-12-31. Development, including 2008-09, was not an input to the gate. The untouched test starts 2022-01-01 and is printed only for a candidate that already passed. Nothing here is a guarantee of future profit.",
        "",
        "## What passed",
        "",
    ]
    enabled = payload["enabled"]
    if not enabled:
        lines.append("No candidate passed. Every tested strategy is disabled. The default state is cash: the paper desk does not force a trade.")
    else:
        lines.append("Passed: " + ", ".join(enabled) + ".")
    lines.extend(["", "## Candidates", ""])
    for row in payload["candidates"]:
        gate = row["gate"]
        lines.append(f"### {row['id']}")
        lines.append("")
        lines.append(row["description"])
        lines.append("")
        lines.append(f"Entry signals in the validation window: {row['entry_signals']}.")
        status = "PASS" if gate.get("pass") else "FAIL"
        reasons = ", ".join(gate.get("reasons") or []) or "none"
        lines.append(f"Gate: {status}. Reasons: {reasons}.")
        validation = row.get("validation") or {}
        if validation:
            lines.append(
                "Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: "
                f"net { _fmt(validation.get('net_return')) }, trades {validation.get('trades')}, "
                f"profit factor { _fmt(validation.get('profit_factor')) }, expectancy per trade { _fmt(validation.get('avg_trade_pnl')) }, "
                f"max drawdown { _fmt(validation.get('max_drawdown')) }, ending equity { _fmt(validation.get('ending_equity')) }, "
                f"costs { _fmt(validation.get('costs')) }."
            )
            lines.append(
                f"Same window, Nifty price index { _fmt((row.get('validation_nifty_price_index') or {}).get('net_return')) }, "
                f"liquid-fund yield { _fmt((row.get('validation_liquid_fund') or {}).get('net_return')) }. "
                "The strategy figure is the combined book. Pure cash, with no yield, would be zero."
            )
        probability = gate.get("deflated_sharpe_probability")
        lines.append(
            f"Deflated Sharpe probability { _fmt(probability) } over {gate.get('trials')} trials. "
            f"Walk-forward windows {gate.get('walk_forward_windows')}, "
            f"positive fraction { _fmt(gate.get('walk_forward_positive_fraction')) }."
        )
        y2020 = row.get("validation_2020_inside_validation") or {}
        if y2020.get("sessions"):
            lines.append(
                f"Calendar 2020 is inside validation, not a separate trial: net { _fmt(y2020.get('net_return')) }, "
                f"trades {y2020.get('trades')}, max drawdown { _fmt(y2020.get('max_drawdown')) }."
            )
        minimum = row.get("minimum_capital_ending_above_start")
        if minimum is None:
            lines.append("No tested capital from ₹500 to ₹10,00,000 finished the validation window above its start.")
        else:
            lines.append(
                f"Smallest tested capital with validation ending equity above the start: ₹{minimum:.0f}. "
                "That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield."
            )
        lines.append("")
        lines.append("| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |")
        lines.append("|---:|---:|---:|---:|---:|---:|")
        for grid in row.get("capital_grid") or []:
            lines.append(
                f"| {grid.get('starting_equity')} | {_fmt(grid.get('ending_equity'))} | {_fmt(grid.get('net_return'))} | "
                f"{grid.get('trades')} | {_fmt(grid.get('costs'))} | {_fmt(grid.get('max_drawdown'))} |"
            )
        lines.append("")
    if payload["passers_including_test"]:
        lines.extend(["## Untouched test, passers only", ""])
        for row in payload["passers_including_test"]:
            lines.append(f"### {row['id']}")
            lines.append("")
            lines.append(row["full_sample_note"])
            for label, key in (("Test from 2022-01-01", "test"), ("2008-09", "calendar_2008_2009"), ("2020", "calendar_2020")):
                block = row.get(key) or {}
                lines.append(
                    f"{label}: net { _fmt(block.get('net_return')) }, trades {block.get('trades')}, "
                    f"max drawdown { _fmt(block.get('max_drawdown')) }, sessions {block.get('sessions')}."
                )
            lines.append("")
    else:
        lines.extend(["## Untouched test", "", "No candidate passed, so no strategy test-period result is published.", ""])
    rec = payload["recommendation"]
    lines.extend(["## Idle cash and the index", ""])
    lines.append(rec["reason"])
    lines.append("")
    liquid = rec["validation"]["liquid_fund"]
    nifty = rec["validation"]["nifty_price_index"]
    lines.append(
        f"Validation liquid-fund yield { _fmt(liquid.get('net_return')) } from {liquid.get('start')} to {liquid.get('end')}, "
        f"max drawdown { _fmt(liquid.get('max_drawdown')) }, sessions {liquid.get('sessions')}."
    )
    lines.append(
        f"Validation Nifty price index { _fmt(nifty.get('net_return')) } from {nifty.get('start')} to {nifty.get('end')}, "
        f"max drawdown { _fmt(nifty.get('max_drawdown')) }, close { _fmt(nifty.get('start_close')) } to { _fmt(nifty.get('end_close')) }."
    )
    lines.append(f"Choice, from validation only: {rec['choice']}.")
    untouched = rec.get("untouched_test") or {}
    lines.append(untouched.get("note") or "")
    for name in ("liquid_fund", "nifty_price_index"):
        block = untouched.get(name) or {}
        lines.append(
            f"Test-window {name}: net { _fmt(block.get('net_return')) }, "
            f"{block.get('start')} to {block.get('end')}, sessions {block.get('sessions')}, "
            f"max drawdown { _fmt(block.get('max_drawdown')) }."
        )
    context = rec.get("context_not_used_for_selection") or {}
    nifty_crisis = context.get("nifty_2008_2009") or {}
    nifty_2020 = context.get("nifty_2020") or {}
    liquid_2020 = context.get("liquid_2020") or {}
    lines.append(
        f"Nifty price index 2008-01-01 to 2009-12-31: net { _fmt(nifty_crisis.get('net_return')) }, "
        f"max drawdown { _fmt(nifty_crisis.get('max_drawdown')) }. This did not choose the baseline."
    )
    lines.append(
        f"Nifty price index 2020: net { _fmt(nifty_2020.get('net_return')) }, max drawdown { _fmt(nifty_2020.get('max_drawdown')) }. "
        f"Liquid-fund yield 2020: net { _fmt(liquid_2020.get('net_return')) }, max drawdown { _fmt(liquid_2020.get('max_drawdown')) }."
    )
    lines.append(str(context.get("liquid_2008_2009")))
    lines.extend(["", "## Coverage", ""])
    coverage = payload["coverage"]
    bench = coverage["benchmark"]
    fund = coverage["liquidbees"]
    lines.append(coverage["universe"])
    lines.append(coverage["prices"])
    lines.append(
        f"Constituents {coverage['constituents']}. Price frames missing: {coverage['price_frames_missing'] or 'none'}. "
        f"Symbols with at least one historical close more than 1% away from Yahoo's adjusted close: {coverage['symbols_whose_last_close_differs_from_adj_close_by_more_than_1pct']}."
    )
    lines.append(
        f"Nifty series {bench['first']} to {bench['last']}, {bench['sessions']} sessions, last close { _fmt(bench['last_close']) }. {bench['note']}"
    )
    lines.append(
        f"LIQUIDBEES {fund['first']} to {fund['last']}, last close { _fmt(fund['last_close']) }. {fund['note']} "
        f"Dividends {fund['yield'].get('dividend_rows')} rows, sum ₹{ _fmt(fund['yield'].get('dividend_sum_inr')) }, "
        f"{fund['yield'].get('first_dividend')} to {fund['yield'].get('last_dividend')}."
    )
    bees = coverage["niftybees"]
    lines.append(
        f"NIFTYBEES {bees.get('first')} to {bees.get('last')}, last close { _fmt(bees.get('last_close')) }, "
        f"Yahoo dividend rows {bees.get('yahoo_dividend_rows')}."
    )
    lines.append(coverage["announcement_text"])
    diagnostic = coverage.get("order_win_diagnostic")
    if diagnostic:
        lines.append(diagnostic)
    announcements = coverage["announcements"]
    lines.append(
        f"Announcement files {announcements.get('files')}, rows {announcements.get('rows')}, "
        f"unparsed timestamps {announcements.get('unparsed_timestamps')}. Counts by classified type: {announcements.get('by_type')}."
    )
    lines.append(f"Point-in-time statements loaded: {coverage['financials']}.")
    lines.append(coverage["bse"])
    lines.append(
        "Positive-quarter drift is a positive point-in-time profit and positive revenue growth. It is not a surprise versus an analyst consensus. No consensus feed is wired."
    )
    lines.extend(["", payload["guarantee"], ""])
    return "\n".join(lines)


def _fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return value
    if hasattr(value, "item"):
        return _jsonable(value.item())
    return value
