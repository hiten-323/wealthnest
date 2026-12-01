"""Re-run the original seven on the checked price tape, then the nine new ideas.

The original hurdles are not changed. The nine ideas have their own trial count.
The fallback allocator is not a trial. Failed ideas do not get a test-window number.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from setu.backtest.allocator import run_allocation_book
from setu.backtest.metrics import period_metrics
from setu.data.bhavcopy import fetch_equity_closes
from setu.data.etf_repair import repair_etf_frames
from setu.data.corporate_actions import load_nse_actions
from setu.data.financials import FinancialBook, QuarterFact
from setu.data.universe import load_nifty200
from setu.events.facts import interpret_filing
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_data import announcement_dir, facts_path
from setu.jobs.edge_study import (
    _bars,
    _capital_grid,
    _compound_return,
    _dividends,
    _judge,
    _last_date,
    _price_return,
    _public_metrics,
    build_liquid_returns,
    load_cached_events,
    load_financial_book,
    simulate_candidate,
)
from setu.jobs.edge_study import _simulate_all
from setu.jobs.legacy_financials import legacy_facts_path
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
from setu.strategy.fallback import (
    RULE,
    fresh_account,
    index_timing_path,
    level_return,
    load_membership_archives,
    load_nifty_tri,
    targets_for_range,
)
from setu.strategy.new_ideas import NEW_IDEAS, allocation_targets, idea_trials, stock_entries
from setu.strategy.signals import event_entries, price_entries
from setu.timeutil import IST, now_ist, parse_ist

_PRICE = "prices_n200_2006_20261021.pkl"
_CHECK_DAYS = (
    date(2006, 1, 2),
    date(2008, 10, 10),
    date(2012, 7, 2),
    date(2016, 1, 4),
    date(2017, 9, 6),
    date(2018, 9, 3),
    date(2020, 3, 23),
)


def refresh_allocation() -> dict:
    """Replace allocation and fallback numbers after the holding fix.

    The original seven and the five stock ideas are left as measured. Their
    books do not use the allocator.
    """
    path = artifact_dir() / "strategy_gate_round2.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    prices = pd.read_pickle(cache_dir() / _PRICE)
    frames = prices["frames"]
    benchmark = frames["^NSEI"]
    liquid = frames["LIQUIDBEES.NS"]
    dividends = _dividends()
    cash_yield, _yield_notes = build_liquid_returns(liquid, dividends.get("LIQUIDBEES.NS"))
    etf, etf_repairs = _etf_frames(frames)
    tri = load_nifty_tri(cache_dir() / "nifty_tri")
    liquid_validation = _compound_return(cash_yield, VALIDATION_START, VALIDATION_END)
    nifty_validation = _price_return(benchmark, VALIDATION_START, VALIDATION_END)
    count = idea_trials()
    by_id = {row["id"]: row for row in payload["new_ideas"]["candidates"]}
    enabled = []
    for idea in NEW_IDEAS:
        if idea.kind != "allocation":
            if (by_id[idea.id].get("gate") or {}).get("pass"):
                enabled.append(idea.id)
            continue
        print("refresh", idea.id, flush=True)
        targets = allocation_targets(idea.id, etf, benchmark, cash_yield, VALIDATION_START, VALIDATION_END)
        block = _judge(
            idea,
            _allocation_spec(idea.id, targets, etf, benchmark, cash_yield, dividends),
            cash_yield,
            liquid_validation,
            nifty_validation,
            count,
        )
        by_id[idea.id] = block
        if block["gate"]["pass"]:
            enabled.append(idea.id)
    payload["new_ideas"]["candidates"] = [by_id[idea.id] for idea in NEW_IDEAS]
    payload["new_ideas"]["enabled"] = enabled
    test_runs = [row for row in payload["new_ideas"].get("passers_including_test") or [] if row["id"] not in {idea.id for idea in NEW_IDEAS if idea.kind == "allocation"}]
    if enabled:
        last = _last_date(benchmark)
        for idea in NEW_IDEAS:
            if idea.id not in enabled or idea.kind != "allocation":
                continue
            test_runs.append(_allocation_test(idea, etf, benchmark, cash_yield, dividends, last, count))
    payload["new_ideas"]["passers_including_test"] = test_runs
    print("refresh fallback", flush=True)
    payload["fallback"] = _fallback(benchmark, etf, cash_yield, dividends, tri, payload["original_seven"]["enabled"], enabled)
    payload["generated_at"] = now_ist().isoformat()
    payload["etf_bar_repairs"] = etf_repairs
    payload["allocation_book"] = _allocation_note()
    _write(payload)
    return payload


def _allocation_note() -> str:
    return (
        "The allocation book keeps a holding when that instrument is still the first listed target with a bar. "
        "Residual cash below the price of one more unit does not close it, and a session with no bar for the listed targets does not force a sale. "
        "A held ETF with no print that session is marked at its previous close. "
        "CONSUMBEES has no Yahoo bar on 149 Nifty sessions inside its own span. "
        "NIFTYBEES has no Yahoo bar on 2025-10-24. That day's NSE UDiFF bhavcopy close was 291.04 and was not substituted. "
        "An earlier pass sold and rebought the same ETF whenever residual cash could not buy another unit. Those figures were discarded. "
        "The original seven and the five stock ideas were not rerun."
    )


def run_round2(workers: int = 4) -> dict:
    prices = pd.read_pickle(cache_dir() / _PRICE)
    frames = prices["frames"]
    listings = load_nifty200()
    bars = _bars(frames)
    benchmark = frames["^NSEI"]
    liquid = frames["LIQUIDBEES.NS"]
    bees = frames["NIFTYBEES.NS"]
    dividends = _dividends()
    cash_yield, yield_notes = build_liquid_returns(liquid, dividends.get("LIQUIDBEES.NS"))
    events, event_notes = load_cached_events(listings)
    events_with_body = _events_with_body(listings)
    financials, financial_notes = _merged_financials()
    etf, etf_repairs = _etf_frames(frames)
    verification = _factor_check(frames)
    membership = _membership_notes()
    tri = load_nifty_tri(cache_dir() / "nifty_tri")

    before = _before()
    print("round2 original seven", flush=True)
    original = _original_seven(bars, benchmark, financials, events, cash_yield, workers, before)
    print("round2 new ideas", flush=True)
    ideas = _new_ideas(bars, benchmark, financials, events_with_body, etf, cash_yield, dividends, workers)
    print("round2 fallback", flush=True)
    fallback = _fallback(benchmark, etf, cash_yield, dividends, tri, original["enabled"], ideas["enabled"])

    payload = {
        "generated_at": now_ist().isoformat(),
        "original_trials": trials(),
        "new_idea_trials": idea_trials(),
        "new_idea_ids": [idea.id for idea in NEW_IDEAS],
        "fallback_is_not_a_trial": True,
        "gate_capital_inr": GATE_CAPITAL,
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "test_start": TEST_START.isoformat(),
        "price_source": _PRICE,
        "prices_were_not_adjusted_a_second_time": True,
        "etf_bar_repairs": etf_repairs,
        "adjustment_check": verification,
        "membership": membership,
        "financials": financial_notes,
        "announcements": event_notes,
        "yield": yield_notes,
        "nifty_tri": _tri_block(tri),
        "original_seven": original,
        "new_ideas": ideas,
        "fallback": fallback,
        "paid_data_still_required": _paid_gaps(verification, membership, financial_notes),
        "guarantee": "None. A passing gate is a historical measurement on this sample, not a promise of future profit.",
    }
    _write(payload)
    return payload


def _original_seven(bars, benchmark, financials, events, cash_yield, workers, before) -> dict:
    entry_map = {}
    for candidate in CANDIDATES:
        if candidate.needs_events:
            entry_map[candidate.id] = event_entries(candidate.id, events, bars, benchmark, financials, VALIDATION_START, VALIDATION_END)
        else:
            entry_map[candidate.id] = price_entries(candidate.id, bars, benchmark, financials, VALIDATION_START, VALIDATION_END)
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
    enabled = []
    rows = []
    for candidate in CANDIDATES:
        block = _judge(candidate, simulated.get(candidate.id), cash_yield, liquid_validation, nifty_validation, trials())
        block["before"] = _before_row(before, candidate.id)
        block["entry_signals_before"] = None if before is None else (before.get(candidate.id) or {}).get("entry_signals")
        rows.append(block)
        if block["gate"]["pass"]:
            enabled.append(candidate.id)
    test_runs = []
    if enabled:
        last = _last_date(benchmark)
        for candidate_id in enabled:
            test_runs.append(_stock_test(candidate_id, CANDIDATES, bars, benchmark, financials, events, cash_yield, last, trials()))
    return {
        "trials": trials(),
        "enabled": enabled,
        "candidates": rows,
        "passers_including_test": test_runs,
        "validation_liquid_fund": liquid_validation,
        "validation_nifty_price_index": nifty_validation,
    }


def _new_ideas(bars, benchmark, financials, events, etf, cash_yield, dividends, workers) -> dict:
    count = idea_trials()
    specs = []
    entry_map = {}
    for idea in NEW_IDEAS:
        if idea.kind != "stock":
            continue
        entries = stock_entries(idea.id, bars, benchmark, financials, events, VALIDATION_START, VALIDATION_END)
        entry_map[idea.id] = entries
        specs.append(
            {
                "candidate_id": idea.id,
                "entries": {symbol: sorted(days) for symbol, days in entries.items() if days},
                "yield": cash_yield,
                "price_path": str(cache_dir() / _PRICE),
                "start": VALIDATION_START,
                "end": VALIDATION_END,
                "capitals": list(CAPITAL_GRID),
            }
        )
    simulated = _simulate_all(specs, workers) if specs else {}
    liquid_validation = _compound_return(cash_yield, VALIDATION_START, VALIDATION_END)
    nifty_validation = _price_return(benchmark, VALIDATION_START, VALIDATION_END)
    rows = []
    enabled = []
    for idea in NEW_IDEAS:
        if idea.kind == "stock":
            block = _judge(idea, simulated.get(idea.id), cash_yield, liquid_validation, nifty_validation, count)
        else:
            targets = allocation_targets(idea.id, etf, benchmark, cash_yield, VALIDATION_START, VALIDATION_END)
            block = _judge(idea, _allocation_spec(idea.id, targets, etf, benchmark, cash_yield, dividends), cash_yield, liquid_validation, nifty_validation, count)
        rows.append(block)
        if block["gate"]["pass"]:
            enabled.append(idea.id)
    test_runs = []
    if enabled:
        last = _last_date(benchmark)
        for idea in NEW_IDEAS:
            if idea.id not in enabled:
                continue
            if idea.kind == "stock":
                test_runs.append(_stock_test(idea.id, NEW_IDEAS, bars, benchmark, financials, events, cash_yield, last, count))
            else:
                test_runs.append(_allocation_test(idea, etf, benchmark, cash_yield, dividends, last, count))
    return {"trials": count, "enabled": enabled, "candidates": rows, "passers_including_test": test_runs}


def _fallback(benchmark, etf, cash_yield, dividends, tri, original_enabled, idea_enabled) -> dict:
    targets = targets_for_range(benchmark, VALIDATION_START, VALIDATION_END)
    validation_runs = {
        float(capital): run_allocation_book(
            etf, benchmark, targets, cash_yield, _dividend_map(dividends), VALIDATION_START, VALIDATION_END, capital, strategy_id="fallback_nifty_liquid"
        )
        for capital in CAPITAL_GRID
    }
    gate_run = validation_runs[float(GATE_CAPITAL)]
    equity = crop_through(gate_run.equity, VALIDATION_END)
    trades = [trade for trade in gate_run.trades if trade.exit_date <= VALIDATION_END]
    from setu.backtest.metrics import walk_forward

    folded = walk_forward(equity, gate_run.benchmark, trades)
    # One pre-registered rule, not one of the nine and not one of the seven.
    gate = evaluate_candidate(equity, gate_run.metrics, folded, cash_yield, 1)
    first_etf = _first_date(etf.get("NIFTYBEES.NS"))
    long_start = first_etf or date(2009, 1, 2)
    last = _last_date(benchmark)
    long_targets = targets_for_range(benchmark, long_start, last)
    long_runs = {
        float(capital): run_allocation_book(
            etf, benchmark, long_targets, cash_yield, _dividend_map(dividends), long_start, last, capital, strategy_id="fallback_nifty_liquid"
        )
        for capital in (500.0, 1000.0, GATE_CAPITAL)
    }
    tri_series = pd.Series(dtype="float64") if tri.empty else tri["tri"]
    ntr_series = pd.Series(dtype="float64") if tri.empty else tri["ntr"]
    fresh = {
        str(int(capital)): fresh_account(benchmark, etf, capital)
        for capital in (500.0, 1000.0)
    }
    return {
        "rule": RULE,
        "selected_because": "Owner instruction. It is the default allocator when the stock gate enables nothing. It was not chosen by comparing it with the candidates.",
        "stock_gate_enabled": original_enabled,
        "new_ideas_enabled": idea_enabled,
        "default_because_stock_gate_empty": not original_enabled,
        "would_pass_the_same_hurdles_at_one_trial": gate,
        "validation_at_gate_capital": _public_metrics(gate_run.metrics),
        "validation_open_position": _position(gate_run),
        "validation_by_capital": [_capital_row(capital, validation_runs[float(capital)]) for capital in CAPITAL_GRID],
        "tradeable_etf_path": {
            "start": long_start.isoformat(),
            "end": last.isoformat(),
            "note": "NIFTYBEES and LIQUIDBEES history in this cache starts in 2009. The 2007 Nifty path below has no ETF and no costs. The post-2021 portion is the pre-registered rule's path, not a selection input.",
            "by_capital": [_capital_row(capital, long_runs[float(capital)]) for capital in (500.0, 1000.0, GATE_CAPITAL)],
            "position_at_last_session": {str(int(capital)): _position(long_runs[float(capital)]) for capital in (500.0, 1000.0, GATE_CAPITAL)},
        },
        "index_point_path_from_2007": index_timing_path(benchmark, cash_yield, date(2007, 9, 17), last, GATE_CAPITAL),
        "nifty_price_index": {
            "from_2007_09_17": _price_return(benchmark, date(2007, 9, 17), last),
            "validation": _price_return(benchmark, VALIDATION_START, VALIDATION_END),
            "from_2022": _price_return(benchmark, TEST_START, last),
        },
        "nifty_tri": {
            "validation": level_return(tri_series, VALIDATION_START, VALIDATION_END),
            "from_2007_09_17": level_return(tri_series, date(2007, 9, 17), last),
            "from_2022": level_return(tri_series, TEST_START, last),
            "ntr_validation": level_return(ntr_series, VALIDATION_START, VALIDATION_END),
        },
        "fresh_account_at_last_close": fresh,
        "cost_schedule": "india_equity_delivery_2026_04",
        "cost_note": "ETF trades were charged the equity-delivery schedule, including 0.1% STT on each side and ₹15.93 DP on each sell. That is harsher than an ETF-specific STT.",
    }


def _allocation_spec(idea_id, targets, etf, benchmark, cash_yield, dividends) -> dict:
    runs = {}
    for capital in CAPITAL_GRID:
        runs[float(capital)] = run_allocation_book(
            etf, benchmark, targets, cash_yield, _dividend_map(dividends), VALIDATION_START, VALIDATION_END, capital, strategy_id=idea_id
        )
    return {"id": idea_id, "entry_signals": _switches(targets), "runs": runs, "error": None}


def _allocation_test(idea, etf, benchmark, cash_yield, dividends, last, count) -> dict:
    targets = allocation_targets(idea.id, etf, benchmark, cash_yield, TEST_START, last)
    run = run_allocation_book(
        etf, benchmark, targets, cash_yield, _dividend_map(dividends), TEST_START, last, GATE_CAPITAL, strategy_id=idea.id
    )
    test = period_metrics(run.equity, run.benchmark, run.trades, TEST_START, last)
    if run.trades:
        test["avg_trade_pnl"] = float(sum(trade.pnl for trade in run.trades) / len(run.trades))
    return {"id": idea.id, "trials": count, "test": _public_metrics(test), "used_to_enable": False}


def _stock_test(candidate_id, catalog, bars, benchmark, financials, events, cash_yield, last, count) -> dict:
    candidate = next(item for item in catalog if item.id == candidate_id)
    new_stock_ids = {idea.id for idea in NEW_IDEAS if idea.kind == "stock"}
    if candidate_id in new_stock_ids:
        entries = stock_entries(candidate_id, bars, benchmark, financials, events, TEST_START, last)
    elif getattr(candidate, "needs_events", False):
        entries = event_entries(candidate_id, events, bars, benchmark, financials, TEST_START, last)
    else:
        entries = price_entries(candidate_id, bars, benchmark, financials, TEST_START, last)
    from setu.backtest.book import run_signal_book

    run = run_signal_book(bars, benchmark, entries, cash_yield, TEST_START, last, GATE_CAPITAL, strategy_id=candidate_id)
    test = period_metrics(run.equity, run.benchmark, run.trades, TEST_START, last)
    return {
        "id": candidate_id,
        "trials": count,
        "test": _public_metrics(test),
        "event_filings_after_2021_12_31": "not downloaded",
        "used_to_enable": False,
    }


def _merged_financials() -> tuple[FinancialBook, dict]:
    book, notes = load_financial_book()
    legacy_rows = []
    if legacy_facts_path().exists():
        legacy_rows = list(pd.read_pickle(legacy_facts_path()))
    covered = {(row.symbol, row.period_end) for row in book.rows}
    extra = []
    for item in legacy_rows:
        period_end = date.fromisoformat(item["period_end"])
        if (item["symbol"], period_end) in covered:
            continue
        published = datetime.fromisoformat(item["published_at"])
        if published.tzinfo is None:
            published = published.replace(tzinfo=IST)
        extra.append(
            QuarterFact(
                symbol=item["symbol"],
                published_at=published,
                period_start=date.fromisoformat(item["period_start"]),
                period_end=period_end,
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
    merged = FinancialBook(list(book.rows) + extra)
    coverage = merged.coverage()
    coverage["xbrl_statements_kept"] = len(book.rows)
    coverage["legacy_html_statements_added"] = len(extra)
    coverage["legacy_rows_on_disk"] = len(legacy_rows)
    coverage["legacy_loaded"] = legacy_facts_path().exists()
    notes = dict(notes)
    notes["merged"] = coverage
    return merged, notes


def _events_with_body(listings) -> list[dict]:
    names = {row.symbol: row.name for row in listings}
    events = []
    folder = announcement_dir()
    for path in sorted(folder.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        symbol = path.stem
        for row in payload if isinstance(payload, list) else []:
            published = parse_ist(str(row.get("an_dt") or row.get("sort_date") or ""))
            if published is None:
                continue
            title = str(row.get("desc") or "")
            body = str(row.get("attchmntText") or "")
            classification, facts = interpret_filing(title, body, title, names.get(symbol, ""))
            events.append(
                {
                    "symbol": str(row.get("symbol") or symbol),
                    "event_type": classification.event_type,
                    "published_at": published,
                    "subject_scope": facts.subject_scope,
                    "order_value_inr": facts.order_value_inr,
                    "title": title,
                    "body": body,
                }
            )
    return events


def _etf_frames(frames: dict) -> tuple[dict[str, pd.DataFrame], dict]:
    payload = pd.read_pickle(cache_dir() / "etf_prices_2006_20261021.pkl")
    etf = dict(payload["frames"])
    for symbol in ("NIFTYBEES.NS", "LIQUIDBEES.NS"):
        if symbol in frames:
            etf[symbol] = frames[symbol]
    return repair_etf_frames(etf)


def _dividend_map(dividends: dict) -> dict[str, pd.Series]:
    out = {}
    for symbol, series in dividends.items():
        if series is not None and len(series):
            out[symbol] = series
    return out


def _factor_check(frames: dict) -> dict:
    actions, counts = load_nse_actions(cache_dir() / "nse_corporate_actions")
    by = {}
    for action in actions:
        by.setdefault(action.symbol, []).append(action)
    days = []
    worst = []
    for day in _CHECK_DAYS:
        closes, url = fetch_equity_closes(day)
        gaps = []
        if not closes:
            days.append({"day": day.isoformat(), "bhavcopy_rows": 0, "url": url})
            continue
        for key, frame in frames.items():
            if not str(key).endswith(".NS") or key in {"LIQUIDBEES.NS", "NIFTYBEES.NS"}:
                continue
            symbol = str(key)[:-3]
            if day not in frame.index or symbol not in closes or closes[symbol] <= 0:
                continue
            yahoo = float(frame.loc[day, "close"])
            if yahoo <= 0:
                continue
            factor = 1.0
            for action in by.get(symbol, []):
                if action.ex_date > day:
                    factor *= action.factor
            implied = closes[symbol] / factor
            gap = abs(implied - yahoo) / yahoo
            gaps.append(gap)
            if gap > 0.05:
                worst.append({"day": day.isoformat(), "symbol": symbol, "gap": gap, "factor": factor})
        series = pd.Series(gaps)
        days.append(
            {
                "day": day.isoformat(),
                "bhavcopy_rows": len(closes),
                "symbols_compared": int(len(series)),
                "median_abs_gap": None if series.empty else float(series.median()),
                "share_above_1pct": None if series.empty else float((series > 0.01).mean()),
                "share_above_5pct": None if series.empty else float((series > 0.05).mean()),
            }
        )
    worst.sort(key=lambda row: row["gap"], reverse=True)
    return {
        "corporate_action_rows": counts,
        "method": "Official EQ bhavcopy close divided by NSE split and bonus factors with an ex-date after that session, compared with the Yahoo close. A median gap near zero means the Yahoo close is already that split- and bonus-adjusted series. Those factors were not applied a second time.",
        "days": days,
        "largest_gaps": worst[:25],
        "renames_not_mapped": "The corporate-action symbol is the symbol on that day. A later rename does not inherit the factor. No rename map was invented.",
    }


def _membership_notes() -> dict:
    rows = load_membership_archives(cache_dir() / "membership_archive")
    public = []
    for row in rows:
        public.append({"index": row["index"], "captured": row["captured"], "symbols": row["symbols"]})
    nifty200 = [row for row in rows if row["index"] == "nifty200"]
    current = {row.symbol for row in load_nifty200()}
    earliest = nifty200[0] if nifty200 else None
    overlap = None
    if earliest:
        overlap = len(current & set(earliest["names"]))
    return {
        "archives": public,
        "earliest_nifty200_capture": None if earliest is None else earliest["captured"],
        "earliest_nifty200_names": None if earliest is None else earliest["symbols"],
        "overlap_with_current_nifty200": overlap,
        "used_for_the_rerun": False,
        "reason": "The earliest archived Nifty 200 constituent file captured here is after the validation window opens, and there is no continuous file back to 2006. The seven-candidate rerun still uses the current Nifty 200 list. Survivorship remains.",
    }


def _tri_block(tri: pd.DataFrame) -> dict:
    if tri.empty:
        return {"rows": 0}
    return {
        "rows": int(len(tri)),
        "first": str(tri.index.min()),
        "last": str(tri.index.max()),
        "first_tri": float(tri["tri"].iloc[0]),
        "last_tri": float(tri["tri"].iloc[-1]),
        "source": "https://www.niftyindices.com/BackPage/getTotalReturnIndexString",
        "field": "TotalReturnsIndex",
        "ntr_field": "NTR_Value",
        "note": "This is the Nifty 50 total-return index from Nifty Indices. It is not the tradeable NIFTYBEES price. Yahoo reported no NIFTYBEES dividends in the saved dividend file.",
    }


def _paid_gaps(verification, membership, financials) -> list[dict]:
    merged = financials.get("merged") or {}
    return [
        {
            "gap": "Point-in-time Nifty 200 and Nifty 500 membership from 2006 through the first archived constituent file.",
            "free_source_tried": "Wayback Machine copies of niftyindices.com IndexConstituent files, and the current nsearchives lists.",
            "what_remains": membership["reason"],
            "vendor": "NSE Indices historical constituent service, CMIE Prowess, Capitaline, or Bloomberg.",
            "cost": "A public price was not retrieved in this run.",
        },
        {
            "gap": "Security renames, so a corporate action under an old symbol adjusts the current symbol.",
            "free_source_tried": "NSE yearly corporate-action CSV. The symbol column is the symbol on the ex-date.",
            "what_remains": verification["renames_not_mapped"],
            "vendor": "CMIE Prowess, Capitaline, or Bloomberg security master.",
            "cost": "A public price was not retrieved in this run.",
        },
        {
            "gap": "Balance-sheet debt and cash-flow history. Legacy HTML pages parsed here have revenue, net profit, and EPS only.",
            "free_source_tried": "NSE XBRL from 2018-05-25 and the older NSE results HTML archive.",
            "what_remains": f"Merged statements {merged.get('statements')}. Debt figures {merged.get('with_debt')}. Cash-flow figures {merged.get('with_cash_flow')}.",
            "vendor": "CMIE Prowess, Capitaline, or Bloomberg.",
            "cost": "A public price was not retrieved in this run.",
        },
        {
            "gap": "NIFTYBEES cash distributions. The index TRI was retrieved; the ETF dividend file has no rows.",
            "free_source_tried": "Yahoo dividends for NIFTYBEES, saved earlier, and the Nifty Indices TRI endpoint.",
            "what_remains": "The tradeable ETF backtest does not credit a NIFTYBEES dividend.",
            "vendor": "The AMC distribution history, or CMIE Prowess / Bloomberg.",
            "cost": "A public price was not retrieved in this run.",
        },
        {
            "gap": "BSE corporate announcements.",
            "free_source_tried": "BSE AnnSubCategoryGetData returned HTTP 403 on the earlier run. It was not retried into this tape.",
            "what_remains": "No BSE rows were added.",
            "vendor": "BSE, if the public endpoint accepts the caller, or a paid filing vendor.",
            "cost": "A public price was not retrieved in this run.",
        },
    ]


def _before() -> dict | None:
    path = artifact_dir() / "strategy_gate.json"
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {row["id"]: row for row in payload.get("candidates") or []}


def _before_row(before, candidate_id) -> dict | None:
    if not before or candidate_id not in before:
        return None
    row = before[candidate_id]
    return {
        "entry_signals": row.get("entry_signals"),
        "gate_pass": (row.get("gate") or {}).get("pass"),
        "gate_reasons": (row.get("gate") or {}).get("reasons"),
        "validation": row.get("validation"),
        "deflated_sharpe_probability": (row.get("gate") or {}).get("deflated_sharpe_probability"),
        "walk_forward_positive_fraction": (row.get("gate") or {}).get("walk_forward_positive_fraction"),
    }


def _switches(targets: dict) -> int:
    last = object()
    changes = 0
    for day in sorted(targets):
        current = tuple(targets[day])
        if current != last:
            changes += 1
            last = current
    return changes


def _position(run) -> dict:
    metrics = run.metrics
    return {
        "open_symbol": metrics.get("open_symbol"),
        "open_qty": metrics.get("open_qty"),
        "residual_cash": metrics.get("residual_cash"),
        "ending_equity": metrics.get("ending_equity"),
    }


def _capital_row(capital, run) -> dict:
    metrics = run.metrics
    return {
        "starting_equity": capital,
        "ending_equity": metrics.get("ending_equity"),
        "net_return": metrics.get("net_return"),
        "trades": metrics.get("trades"),
        "costs": metrics.get("costs"),
        "max_drawdown": metrics.get("max_drawdown"),
        "profit_factor": metrics.get("profit_factor"),
        "open_symbol": metrics.get("open_symbol"),
        "open_qty": metrics.get("open_qty"),
        "residual_cash": metrics.get("residual_cash"),
    }


def _first_date(frame) -> date | None:
    if frame is None or frame.empty:
        return None
    index = frame.index
    value = index.min()
    return value if isinstance(value, date) and not hasattr(value, "hour") else value.date()


def _write(payload: dict) -> None:
    folder = artifact_dir()
    text = json.dumps(_jsonable(payload), indent=2)
    (folder / "strategy_gate_round2.json").write_text(text, encoding="utf-8")
    (folder / "strategy_gate_round2.md").write_text(render_round2(payload), encoding="utf-8")


def render_round2(payload: dict) -> str:
    lines = [
        "# Round 2",
        "",
        f"Generated {payload['generated_at']}.",
        "",
        "The original seven were scored again with the same hurdles and the same trial count. The nine new ideas have a separate trial count, declared before the run. The fallback is not part of either count.",
        "",
    ]
    if payload.get("allocation_book"):
        lines.extend([payload["allocation_book"], ""])
    lines.extend([
        "## What was fixed",
        "",
        payload["adjustment_check"]["method"],
        "",
        f"Corporate-action files produced {payload['adjustment_check']['corporate_action_rows'].get('actions')} split or bonus factors.",
        "",
    ])
    for day in payload["adjustment_check"]["days"]:
        lines.append(
            f"- {day['day']}: compared {day.get('symbols_compared', 0)}, median absolute gap {_fmt(day.get('median_abs_gap'))}, share above 1% {_fmt(day.get('share_above_1pct'))}, share above 5% {_fmt(day.get('share_above_5pct'))}."
        )
    replaced = [row for row in (payload.get("etf_bar_repairs") or {}).get("bars") or [] if row.get("replaced")]
    if replaced:
        lines.extend(["", "ETF sessions whose Yahoo OHLC was off the surrounding scale were replaced with that day's NSE bhavcopy OHLC. The bhavcopy close was on the same scale as the surrounding bars. No other ETF bar was changed.", ""])
        for row in replaced:
            lines.append(
                f"- {row['symbol']} {row['day']}: Yahoo close {_fmt(row.get('vendor_close'))}, bhavcopy close {_fmt(row.get('bhavcopy_close'))}."
            )
    lines.extend(
        [
            "",
            payload["membership"]["reason"],
            f"Earliest archived Nifty 200 capture: {payload['membership']['earliest_nifty200_capture']}, names {payload['membership']['earliest_nifty200_names']}, overlap with the current list {payload['membership']['overlap_with_current_nifty200']}.",
            "",
            f"Nifty 50 TRI rows {payload['nifty_tri'].get('rows')}, {payload['nifty_tri'].get('first')} to {payload['nifty_tri'].get('last')}, field {payload['nifty_tri'].get('field')}.",
            "",
            f"Financial statements after the merge: {(payload['financials'].get('merged') or {}).get('statements')}. XBRL kept {(payload['financials'].get('merged') or {}).get('xbrl_statements_kept')}. Legacy HTML added {(payload['financials'].get('merged') or {}).get('legacy_html_statements_added')}. First published {(payload['financials'].get('merged') or {}).get('first_published')}.",
            "",
            "## Original seven, before and after",
            "",
            "Before is the saved gate from the prior run. After uses the same rules. Prices were not adjusted a second time, because the bhavcopy check shows the Yahoo close already matches the NSE factor for the median name. A change in an event or quality candidate comes from the added statements.",
            "",
        ]
    )
    enabled = payload["original_seven"]["enabled"]
    lines.append("Passed this time: " + (", ".join(enabled) if enabled else "none") + ".")
    lines.append("")
    for row in payload["original_seven"]["candidates"]:
        lines.extend(_candidate_lines(row, include_before=True))
    lines.extend(["", "## New ideas", "", f"Trials: {payload['new_ideas']['trials']}. Ids: {', '.join(payload['new_idea_ids'])}.", ""])
    idea_enabled = payload["new_ideas"]["enabled"]
    lines.append("Passed: " + (", ".join(idea_enabled) if idea_enabled else "none") + ".")
    lines.append("")
    for row in payload["new_ideas"]["candidates"]:
        lines.extend(_candidate_lines(row, include_before=False))
    if payload["new_ideas"]["passers_including_test"]:
        lines.extend(["", "### Untouched test, passers only", ""])
        for row in payload["new_ideas"]["passers_including_test"]:
            lines.append(f"- {row['id']}: {_fmt((row.get('test') or {}).get('net_return'))}, trades {(row.get('test') or {}).get('trades')}. Not used to enable.")
    fallback = payload["fallback"]
    lines.extend(
        [
            "",
            "## Fallback",
            "",
            fallback["rule"],
            "",
            fallback["selected_because"],
            "",
            f"Same hurdles, counted as one pre-registered rule rather than as a searched trial: {'PASS' if fallback['would_pass_the_same_hurdles_at_one_trial']['pass'] else 'FAIL'}. Reasons: {', '.join(fallback['would_pass_the_same_hurdles_at_one_trial']['reasons']) or 'none'}.",
            "",
            "Validation at ₹10,00,000: "
            f"net {_fmt(fallback['validation_at_gate_capital'].get('net_return'))}, "
            f"trades {fallback['validation_at_gate_capital'].get('trades')}, "
            f"profit factor {_fmt(fallback['validation_at_gate_capital'].get('profit_factor'))}, "
            f"max drawdown {_fmt(fallback['validation_at_gate_capital'].get('max_drawdown'))}, "
            f"ending equity {_fmt(fallback['validation_at_gate_capital'].get('ending_equity'))}, "
            f"costs {_fmt(fallback['validation_at_gate_capital'].get('costs'))}.",
            "",
            fallback["cost_note"],
            "",
            "### Tradeable ETF path",
            "",
            fallback["tradeable_etf_path"]["note"],
            "",
        ]
    )
    for row in fallback["tradeable_etf_path"]["by_capital"]:
        lines.append(
            f"- ₹{row['starting_equity']:.0f}: ending {_fmt(row.get('ending_equity'))}, net {_fmt(row.get('net_return'))}, "
            f"max drawdown {_fmt(row.get('max_drawdown'))}, trades {row.get('trades')}, costs {_fmt(row.get('costs'))}, "
            f"open {row.get('open_symbol')} qty {row.get('open_qty')}, residual cash {_fmt(row.get('residual_cash'))}."
        )
    index_path = fallback["index_point_path_from_2007"]
    lines.extend(
        [
            "",
            "### Index-point path from 2007-09-17, no costs",
            "",
            index_path.get("note") or "",
            "",
            f"Sessions {index_path.get('sessions')}, net {_fmt(index_path.get('net_return'))}, max drawdown {_fmt(index_path.get('max_drawdown'))}, ending {_fmt(index_path.get('ending_equity'))}.",
            "",
            "### Nifty 50 TRI",
            "",
            f"Validation net {_fmt(fallback['nifty_tri']['validation'].get('net_return'))}, max drawdown {_fmt(fallback['nifty_tri']['validation'].get('max_drawdown'))}, from {fallback['nifty_tri']['validation'].get('start')} to {fallback['nifty_tri']['validation'].get('end')}.",
            f"From 2007-09-17 net {_fmt(fallback['nifty_tri']['from_2007_09_17'].get('net_return'))}, max drawdown {_fmt(fallback['nifty_tri']['from_2007_09_17'].get('max_drawdown'))}.",
            "",
            "### Fresh ₹500 and ₹1,000 at the last close",
            "",
            "This is a new account, not the compounded backtest. The price is the last close, not a fill.",
            "",
        ]
    )
    for capital, row in fallback["fresh_account_at_last_close"].items():
        lines.append(
            f"- ₹{capital}: target {row.get('target')} at last close {_fmt(row.get('target_last_close'))}, "
            f"quantity {row.get('quantity')}, residual cash {_fmt(row.get('residual_cash'))}. "
            f"Nifty close {_fmt(row.get('nifty_close'))}, 200-day average {_fmt(row.get('dma200'))}, above it {row.get('above_dma200')}. "
            f"LIQUIDBEES last close {_fmt(row.get('liquidbees_last_close'))}, units this account could buy {row.get('liquidbees_units_this_equity_could_buy')}."
        )
    lines.extend(["", "## What paid data would still have to cover", ""])
    for gap in payload["paid_data_still_required"]:
        lines.append(f"- {gap['gap']} Vendor: {gap['vendor']} Cost: {gap['cost']}")
    lines.extend(["", "Nothing in this report is a guarantee of future profit.", ""])
    return "\n".join(lines)


def _candidate_lines(row: dict, include_before: bool) -> list[str]:
    gate = row["gate"]
    lines = [f"### {row['id']}", "", row["description"], ""]
    if include_before and row.get("before"):
        before = row["before"]
        validation = before.get("validation") or {}
        lines.append(
            f"Before: signals {before.get('entry_signals')}, net {_fmt(validation.get('net_return'))}, "
            f"trades {validation.get('trades')}, profit factor {_fmt(validation.get('profit_factor'))}, "
            f"expectancy {_fmt(validation.get('avg_trade_pnl'))}, max drawdown {_fmt(validation.get('max_drawdown'))}, "
            f"deflated Sharpe probability {_fmt(before.get('deflated_sharpe_probability'))}, "
            f"walk-forward positive fraction {_fmt(before.get('walk_forward_positive_fraction'))}."
        )
    validation = row.get("validation") or {}
    lines.append(
        f"After: signals {row.get('entry_signals')}, gate {'PASS' if gate.get('pass') else 'FAIL'} ({', '.join(gate.get('reasons') or []) or 'none'}). "
        f"Net {_fmt(validation.get('net_return'))}, trades {validation.get('trades')}, "
        f"profit factor {_fmt(validation.get('profit_factor'))}, expectancy {_fmt(validation.get('avg_trade_pnl'))}, "
        f"max drawdown {_fmt(validation.get('max_drawdown'))}, ending {_fmt(validation.get('ending_equity'))}, "
        f"costs {_fmt(validation.get('costs'))}, deflated Sharpe probability {_fmt(gate.get('deflated_sharpe_probability'))}, "
        f"walk-forward positive fraction {_fmt(gate.get('walk_forward_positive_fraction'))}."
    )
    lines.append("")
    for capital in row.get("capital_grid") or []:
        lines.append(
            f"- ₹{capital.get('starting_equity')}: ending {_fmt(capital.get('ending_equity'))}, trades {capital.get('trades')}, costs {_fmt(capital.get('costs'))}, max drawdown {_fmt(capital.get('max_drawdown'))}."
        )
    lines.append("")
    return lines


def _fmt(value) -> str:
    if value is None:
        return "n/a"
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
    if isinstance(value, float) and value != value:
        return None
    if hasattr(value, "item"):
        return _jsonable(value.item())
    return value
