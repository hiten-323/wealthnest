"""Round 3. Three trials, declared in strategy.round3 before this run.

The untouched test is not read and not reported unless a trial passes the gate.
The mutual-fund account is the fallback implementation, not a trial.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime

import httpx
import pandas as pd

from setu.backtest.book import run_signal_book
from setu.backtest.funds import run_mutual_fund
from setu.backtest.metrics import period_metrics, walk_forward
from setu.backtest.sleeves import LIQUID, run_sleeve_book
from setu.data.insider import (
    broadcast_time,
    fetch_xbrl,
    load_table,
    parse_insider_xbrl,
    pdf_text_from_zip,
    pit_dir,
    sast_dir,
    share_count_in_text,
)
from setu.data.corporate_actions import actions_for_symbol, load_nse_actions
from setu.data.amfi import fetch_navs, fetch_range, series_for
from setu.data.universe import load_nifty200
from setu.events.insider_screen import market_cap, qualifies
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_round2 import _etf_frames
from setu.jobs.edge_study import (
    _bars,
    _capital_grid,
    _dividends,
    _judge,
    _public_metrics,
    build_liquid_returns,
)
from setu.paths import artifact_dir
from setu.research.enablement import crop_through, evaluate_candidate
from setu.strategy.candidates import (
    CAPITAL_GRID,
    GATE_CAPITAL,
    MIN_ADTV,
    TEST_START,
    UPTREND_REGIMES,
    VALIDATION_END,
    VALIDATION_START,
)
from setu.strategy.costs import CostSchedule
from setu.strategy.fallback import load_nifty_tri
from setu.strategy.new_ideas import _skipped_return, _span_return
from setu.strategy.round3 import (
    INDEX_SCHEME_CANDIDATES,
    INTERNATIONAL_ETFS,
    LIQUID_SCHEME_CANDIDATES,
    MATERIAL_MARKET_CAP_FRACTION,
    MOMENTUM_LOOKBACK,
    MOMENTUM_SKIP,
    ROUND3_IDEAS,
    SCHEME_LABELS,
    STAMP_DUTY_FROM,
    STAMP_DUTY_RATE,
    round3_trials,
)
from setu.strategy.signals import _evening, _num, _prepare, _previous_map, _regime
from setu.timeutil import now_ist

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://www.nseindia.com/",
}
_TRI = {
    "NIFTY_NEXT50_TRI": ("Nifty Next 50", "Nifty Next 50"),
    "NIFTY_MIDCAP150_TRI": ("NIFTY MIDCAP 150", "Nifty Midcap 150"),
}
_LONG_START = date(2007, 1, 1)


def run_round3() -> dict:
    prices = pd.read_pickle(cache_dir() / "prices_n200_2006_20261021.pkl")
    frames = prices["frames"]
    listings = load_nifty200()
    universe = {row.symbol for row in listings}
    bars = _bars(frames)
    benchmark = frames["^NSEI"]
    dividends = _dividends()
    cash_yield, yield_notes = build_liquid_returns(frames["LIQUIDBEES.NS"], dividends.get("LIQUIDBEES.NS"))
    actions, action_counts = load_nse_actions(cache_dir() / "nse_corporate_actions")
    by_symbol = {}
    for action in actions:
        by_symbol.setdefault(action.symbol, []).append(action)

    print("round3 insider", flush=True)
    insider = _insider_entries(universe, bars, benchmark, by_symbol)
    print("round3 promoter book", flush=True)
    promoter = _promoter(insider["entries"], bars, benchmark, cash_yield)
    print("round3 sleeves", flush=True)
    levels, level_notes = _levels(frames, dividends)
    sleeves = _sleeves(levels, cash_yield, benchmark)
    print("round3 funds", flush=True)
    funds = _funds(benchmark, cash_yield)
    payload = {
        "generated_at": now_ist().isoformat(),
        "trials": round3_trials(),
        "trial_ids": [idea.id for idea in ROUND3_IDEAS],
        "material_market_cap_fraction": MATERIAL_MARKET_CAP_FRACTION,
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "test_start": TEST_START.isoformat(),
        "test_window_used": bool(promoter["enabled"] or sleeves["enabled"]),
        "insider": insider["notes"],
        "corporate_actions": action_counts,
        "yield": yield_notes,
        "levels": level_notes,
        "promoter_open_market": promoter["row"],
        "sleeves": sleeves["rows"],
        "enabled": promoter["enabled"] + sleeves["enabled"],
        "funds": funds,
        "guarantee": "None. A passing gate is a historical measurement on this sample, not a promise of future profit.",
    }
    _write(payload)
    return payload


def _insider_entries(universe, bars, benchmark, actions_by_symbol) -> dict:
    bench = _prepare(benchmark)
    previous_of = _previous_map(bench.index)
    prepared = {symbol: _prepare(frame) for symbol, frame in bars.items()}
    closes = {}
    for symbol, frame in bars.items():
        close = frame["close"].astype(float).copy()
        close.index = [_day(value) for value in close.index]
        closes[symbol] = close[~pd.Index(close.index).duplicated(keep="last")].sort_index()
    notes = {
        "pit_rows": 0,
        "sast_rows": 0,
        "xbrl_read": 0,
        "xbrl_failed": 0,
        "json_only": 0,
        "qualified_before_price_filter": 0,
        "sast_pdf_read": 0,
        "sast_pdf_rejected": 0,
        "missing_market_cap": 0,
        "first_broadcast": None,
        "last_broadcast": None,
        "pit_feed_starts": None,
    }
    pit_rows = [row for row in load_table(pit_dir(cache_dir())) if row.get("symbol") in universe]
    notes["pit_rows"] = len(pit_rows)
    dates = sorted(broadcast_time(row.get("date")) for row in load_table(pit_dir(cache_dir())) if broadcast_time(row.get("date")))
    if dates:
        notes["pit_feed_starts"] = dates[0].isoformat()
    events = []
    xbrl_jobs = []
    for row in pit_rows:
        published = broadcast_time(row.get("date"))
        if published is None or published.date() > VALIDATION_END:
            continue
        # The table screen decides which rows are read. An XBRL link replaces that row's economics.
        if not _json_could_qualify(row):
            continue
        if row.get("xbrl"):
            xbrl_jobs.append(row)
        else:
            events.extend(_events_from_json(row, published, closes, actions_by_symbol, notes))
            notes["json_only"] += 1
    print(f"round3 xbrl files {len(xbrl_jobs)}", flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_read_xbrl, row.get("xbrl")): row for row in xbrl_jobs}
        for future in as_completed(futures):
            row = futures[future]
            published = broadcast_time(row.get("date"))
            parsed = future.result()
            if not parsed:
                notes["xbrl_failed"] += 1
                continue
            notes["xbrl_read"] += 1
            for facts in parsed:
                event = _event_from_facts(
                    row.get("symbol"),
                    published,
                    facts.get("CategoryOfPerson"),
                    facts.get("ModeOfAcquisitionOrDisposal"),
                    facts.get("SecuritiesAcquiredOrDisposedTransactionType"),
                    facts.get("TypeOfInstrument"),
                    _float(facts.get("SecuritiesAcquiredOrDisposedValueOfSecurity")),
                    _float(facts.get("SecuritiesHeldPostAcquistionOrDisposalNumberOfSecurity")),
                    _float(facts.get("SecuritiesHeldPostAcquistionOrDisposalPercentageOfShareholding")),
                    closes,
                    actions_by_symbol.get(row.get("symbol"), []),
                    "xbrl",
                )
                if event == "no_cap":
                    notes["missing_market_cap"] += 1
                elif event:
                    events.append(event)
    sast_rows = [row for row in load_table(sast_dir(cache_dir())) if row.get("symbol") in universe]
    notes["sast_rows"] = len(sast_rows)
    pending_pdfs = []
    for row in sast_rows:
        published = broadcast_time(row.get("timestamp") or row.get("time"))
        if published is None or published.date() > VALIDATION_END:
            continue
        if str(row.get("promoterType")) != "Y":
            continue
        event = _event_from_facts(
            row.get("symbol"),
            published,
            "promoters",
            row.get("acquisitionMode"),
            row.get("acqSaleType"),
            row.get("acqType"),
            _sast_value(row, closes, actions_by_symbol.get(row.get("symbol"), []), published),
            _float(row.get("noOfShareAft")),
            _float(row.get("totAftShare")),
            closes,
            actions_by_symbol.get(row.get("symbol"), []),
            "sast_json",
        )
        if event == "no_cap":
            notes["missing_market_cap"] += 1
            continue
        if not event:
            continue
        pending_pdfs.append((row, event))
    print(f"round3 sast pdfs {len(pending_pdfs)}", flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_pdf_ok, row, event): event for row, event in pending_pdfs}
        for future in as_completed(futures):
            event = futures[future]
            if not future.result():
                notes["sast_pdf_rejected"] += 1
                continue
            notes["sast_pdf_read"] += 1
            events.append(event)
    entries = {symbol: set() for symbol in prepared}
    kept = 0
    broadcasts = []
    for event in events:
        symbol = event["symbol"]
        frame = prepared.get(symbol)
        if frame is None:
            continue
        from setu.data.calendar import earliest_fill_date

        fill = earliest_fill_date(event["published"])
        if fill < VALIDATION_START or fill > VALIDATION_END or fill not in frame.index:
            continue
        previous = previous_of.get(fill)
        if previous is None or previous not in frame.index or previous not in bench.index:
            continue
        row = frame.loc[previous]
        close, dma200, adtv = _num(row, "close"), _num(row, "dma200"), _num(row, "adtv20")
        if None in (close, dma200, adtv) or close <= dma200 or adtv < MIN_ADTV:
            continue
        if _regime(bench, previous) not in UPTREND_REGIMES:
            continue
        entries[symbol].add(fill)
        kept += 1
        broadcasts.append(event["published"])
    notes["qualified_before_price_filter"] = len(events)
    notes["entries_after_price_filter"] = kept
    if broadcasts:
        notes["first_broadcast"] = min(broadcasts).isoformat()
        notes["last_broadcast"] = max(broadcasts).isoformat()
    return {"entries": entries, "notes": notes}


def _json_could_qualify(row) -> bool:
    category = str(row.get("personCategory") or "").strip().lower()
    mode = str(row.get("acqMode") or "").strip().lower()
    side = str(row.get("tdpTransactionType") or "").strip().lower()
    from setu.strategy.round3 import BUYER_CATEGORIES

    return category in BUYER_CATEGORIES and "market purchase" in mode and side in {"buy", "acquisition"}


def _events_from_json(row, published, closes, actions_by_symbol, notes) -> list[dict]:
    event = _event_from_facts(
        row.get("symbol"),
        published,
        row.get("personCategory"),
        row.get("acqMode"),
        row.get("tdpTransactionType"),
        row.get("secType"),
        _float(row.get("secVal")),
        _float(row.get("afterAcqSharesNo")),
        _float(row.get("afterAcqSharesPer")),
        closes,
        actions_by_symbol.get(row.get("symbol"), []),
        "pit_json",
    )
    if event == "no_cap":
        notes["missing_market_cap"] += 1
        return []
    return [event] if event else []


def _event_from_facts(symbol, published, category, mode, side, instrument, value, shares_after, percent_after, closes, actions, source):
    if published is None or symbol is None:
        return None
    session = _previous_session(closes.get(symbol), published.date())
    if session is None:
        return None
    raw = _raw_close(closes[symbol], session, actions)
    cap = market_cap(raw, shares_after, percent_after)
    if cap is None:
        mode_text = (mode or "").strip().lower()
        screened = "market purchase" in mode_text or mode_text == "open market"
        if value and value > 0 and (category or "") and screened:
            return "no_cap"
        return None
    if not qualifies(category, mode, side, instrument, value, cap):
        return None
    return {
        "symbol": symbol,
        "published": published,
        "value": value,
        "market_cap": cap,
        "fraction": value / cap,
        "source": source,
        "shares_after": shares_after,
    }


def _sast_value(row, closes, actions, published):
    shares = _float(row.get("noOfShareAcq"))
    session = _previous_session(closes.get(row.get("symbol")), published.date())
    if shares is None or shares <= 0 or session is None or row.get("symbol") not in closes:
        return None
    raw = _raw_close(closes[row.get("symbol")], session, actions)
    if raw is None:
        return None
    return shares * raw


def _pdf_ok(row, event) -> bool:
    url = row.get("attachement") or row.get("attachment")
    if not url:
        return False
    content = _pdf_bytes(url)
    if not content:
        return False
    text = pdf_text_from_zip(content)
    if not text:
        return False
    lowered = text.lower()
    if "open market" not in lowered and "market purchase" not in lowered:
        return False
    shares = _float(row.get("noOfShareAcq"))
    if shares is None:
        return False
    return share_count_in_text(text, shares)


def _pdf_bytes(url: str) -> bytes | None:
    name = str(url).rstrip("/").split("/")[-1] or "disclosure.bin"
    folder = cache_dir() / "nse_sast_pdf"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if target.exists() and target.stat().st_size > 50:
        return target.read_bytes()
    try:
        response = httpx.get(url, headers=_HEADERS, timeout=40, follow_redirects=True)
    except httpx.HTTPError:
        return None
    if response.status_code != 200 or len(response.content) < 50:
        return None
    target.write_bytes(response.content)
    return response.content


def _read_xbrl(url: str):
    text = fetch_xbrl(cache_dir(), url)
    if not text:
        return []
    return parse_insider_xbrl(text)


def _promoter(entries, bars, benchmark, cash_yield) -> dict:
    idea = next(item for item in ROUND3_IDEAS if item.id == "promoter_open_market")
    runs = {}
    signals = sum(len(days) for days in entries.values())
    for capital in CAPITAL_GRID:
        runs[float(capital)] = run_signal_book(
            bars, benchmark, entries, cash_yield, VALIDATION_START, VALIDATION_END, capital, strategy_id=idea.id
        )
    simulated = {"id": idea.id, "entry_signals": signals, "runs": runs, "error": None}
    liquid = _compound(cash_yield, VALIDATION_START, VALIDATION_END)
    nifty = _price(benchmark, VALIDATION_START, VALIDATION_END)
    row = _judge(idea, simulated, cash_yield, liquid, nifty, round3_trials())
    enabled = [idea.id] if row["gate"]["pass"] else []
    return {"row": row, "enabled": enabled}


def _levels(frames, dividends) -> tuple[dict, dict]:
    notes = {}
    levels = {}
    tri = load_nifty_tri(cache_dir() / "nifty_tri")
    if not tri.empty:
        levels["NIFTY50_TRI"] = tri["tri"]
        notes["NIFTY50_TRI"] = {"rows": int(len(tri)), "first": str(tri.index[0]), "last": str(tri.index[-1])}
    for key, (name, index_name) in _TRI.items():
        series = _fetch_tri(key, name, index_name)
        if len(series):
            levels[key] = series
            notes[key] = {"rows": int(len(series)), "first": str(series.index[0]), "last": str(series.index[-1])}
        else:
            notes[key] = {"rows": 0}
    etf, repairs = _etf_frames(frames)
    gold = etf.get("GOLDBEES.NS")
    if gold is not None and not gold.empty:
        close = gold["close"].astype(float).copy()
        close.index = [_day(value) for value in close.index]
        levels["GOLDBEES"] = close[~pd.Index(close.index).duplicated(keep="last")].sort_index()
        gold_div = dividends.get("GOLDBEES.NS") if isinstance(dividends, dict) else None
        notes["GOLDBEES"] = {
            "rows": int(len(levels["GOLDBEES"])),
            "first": str(levels["GOLDBEES"].index[0]),
            "last": str(levels["GOLDBEES"].index[-1]),
            "repairs": [row for row in repairs.get("bars", []) if row.get("symbol") == "GOLDBEES.NS" and row.get("replaced")],
            "price_return_only": True,
            "dividend_rows_in_cache": 0 if gold_div is None else int(len(gold_div)),
        }
    international = _international()
    notes["international"] = international["note"]
    if international["series"] is not None:
        levels["INTERNATIONAL"] = international["series"]
    return levels, notes


def _fetch_tri(key: str, name: str, index_name: str) -> pd.Series:
    folder = cache_dir() / key.lower()
    folder.mkdir(parents=True, exist_ok=True)
    headers = {
        "Content-Type": "application/json",
        "Referer": "https://www.niftyindices.com/reports/historical-data",
        "Origin": "https://www.niftyindices.com",
        "X-Requested-With": "XMLHttpRequest",
        "User-Agent": "Mozilla/5.0",
    }
    url = "https://www.niftyindices.com/BackPage/getTotalReturnIndexString"
    with httpx.Client(headers=headers, timeout=40) as client:
        for year in range(2007, 2022):
            target = folder / f"{year}.json"
            if target.exists() and target.stat().st_size > 50:
                continue
            payload = {"cinfo": "{'name':'%s','startDate':'01-Jan-%s','endDate':'31-Dec-%s','indexName':'%s'}" % (name, year, year, index_name)}
            try:
                response = client.post(url, json=payload)
            except httpx.HTTPError:
                continue
            if response.status_code == 200 and response.text.startswith("["):
                target.write_text(response.text, encoding="utf-8")
    return load_nifty_tri(folder)["tri"] if any(folder.glob("*.json")) else pd.Series(dtype="float64")


def _international() -> dict:
    import yfinance as yf

    cached = cache_dir() / "international_pre2022.pkl"
    if cached.exists():
        payload = pd.read_pickle(cached)
        if payload.get("series") is not None or payload.get("note"):
            return {"series": payload.get("series"), "note": payload.get("note")}
    best = None
    note = {"candidates": list(INTERNATIONAL_ETFS), "chosen": None, "reason": "earliest first bar; return was not consulted"}
    for ticker in INTERNATIONAL_ETFS:
        try:
            frame = yf.download(ticker, start="2006-01-01", end="2022-01-01", auto_adjust=False, progress=False)
        except Exception as exc:
            note[ticker] = exc.__class__.__name__
            continue
        if frame is None or frame.empty:
            note[ticker] = "empty"
            continue
        close = frame["Close"]
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0]
        close = close.dropna().astype(float)
        close.index = [_day(value) for value in close.index]
        close = close[close.index <= VALIDATION_END]
        close = close[~pd.Index(close.index).duplicated(keep="last")].sort_index()
        note[ticker] = {"rows": int(len(close)), "first": None if close.empty else str(close.index[0]), "last": None if close.empty else str(close.index[-1])}
        if close.empty:
            continue
        if best is None or close.index[0] < best[0]:
            best = (close.index[0], ticker, close)
    if best is None:
        note["reason"] = "No pre-registered international ETF returned a bar."
        result = {"series": None, "note": note}
    else:
        note["chosen"] = best[1]
        result = {"series": best[2], "note": note}
    pd.to_pickle(result, cached)
    return result


def _sleeves(levels, cash_yield, benchmark) -> dict:
    bench = _prepare(benchmark)
    sessions = [_day(value) for value in bench.index]
    liquid_validation = _compound(cash_yield, VALIDATION_START, VALIDATION_END)
    nifty_validation = _price(benchmark, VALIDATION_START, VALIDATION_END)
    rows = []
    enabled = []
    menus = {
        "dual_momentum_tri": [name for name in ("NIFTY50_TRI", "GOLDBEES") if name in levels],
        "dual_momentum_broad": [name for name in ("NIFTY50_TRI", "NIFTY_NEXT50_TRI", "NIFTY_MIDCAP150_TRI", "GOLDBEES", "INTERNATIONAL") if name in levels],
    }
    for idea in ROUND3_IDEAS:
        if idea.kind != "sleeve":
            continue
        menu = menus[idea.id]
        targets = _monthly_targets(bench, VALIDATION_START, VALIDATION_END, levels, cash_yield, menu)
        runs = {
            float(capital): run_sleeve_book(levels, cash_yield, targets, sessions, VALIDATION_START, VALIDATION_END, capital, strategy_id=idea.id)
            for capital in CAPITAL_GRID
        }
        simulated = {"id": idea.id, "entry_signals": _switches(targets), "runs": runs, "error": None}
        row = _judge(idea, simulated, cash_yield, liquid_validation, nifty_validation, round3_trials())
        row["menu"] = menu
        long_targets = _monthly_targets(bench, _LONG_START, VALIDATION_END, levels, cash_yield, menu)
        long_run = run_sleeve_book(levels, cash_yield, long_targets, sessions, _LONG_START, VALIDATION_END, GATE_CAPITAL, strategy_id=idea.id)
        row["path_2007_through_validation_end"] = _public_metrics(long_run.metrics)
        row["path_note"] = "Stops on 2021-12-31. The test window is not included. This path is not an enablement input."
        rows.append(row)
        if row["gate"]["pass"]:
            enabled.append(idea.id)
    return {"rows": rows, "enabled": enabled}


def _monthly_targets(bench, start, end, levels, cash_yield, menu) -> dict[date, str]:
    previous_of = _previous_map(bench.index)
    current = LIQUID
    seen = set()
    out = {}
    for today in bench.index:
        day = _day(today)
        if day < start or day > end:
            continue
        key = (day.year, day.month)
        if key not in seen:
            seen.add(key)
            previous = previous_of.get(today)
            current = LIQUID if previous is None else _choice(_day(previous), levels, bench, cash_yield, menu)
        out[day] = current
    return out


def _choice(previous: date, levels, bench, cash_yield, menu) -> str:
    liquid = _span_return(cash_yield, [_day(value) for value in bench.index], previous, MOMENTUM_LOOKBACK, MOMENTUM_SKIP)
    best = None
    best_score = 0.0 if liquid is None else max(liquid, 0.0)
    for name in menu:
        score = _level_score(levels[name], previous)
        if score is None or score <= best_score:
            continue
        best_score = score
        best = name
    return best or LIQUID


def _level_score(series: pd.Series, day: date) -> float | None:
    days = [value for value in series.index if value <= day]
    if len(days) <= MOMENTUM_LOOKBACK:
        return None
    end = float(series.loc[days[-1 - MOMENTUM_SKIP]])
    start = float(series.loc[days[-1 - MOMENTUM_LOOKBACK]])
    if start <= 0 or end != end or start != start:
        return None
    return end / start - 1.0


def _funds(benchmark, cash_yield) -> dict:
    frame = fetch_navs(
        cache_dir(),
        INDEX_SCHEME_CANDIDATES + LIQUID_SCHEME_CANDIDATES,
        date(2013, 1, 1),
        VALIDATION_END,
    )
    index_scheme, index_nav, index_rejected = _pick_scheme(frame, INDEX_SCHEME_CANDIDATES, kind="index")
    liquid_scheme, liquid_nav, liquid_rejected = _pick_scheme(frame, LIQUID_SCHEME_CANDIDATES, kind="liquid")
    bench = _prepare(benchmark)
    signals = {}
    previous_of = _previous_map(bench.index)
    for today in bench.index:
        day = _day(today)
        if day < date(2013, 1, 1) or day > VALIDATION_END:
            continue
        previous = previous_of.get(today)
        if previous is None:
            continue
        close = _num(bench.loc[previous], "close")
        dma = _num(bench.loc[previous], "dma200")
        if close is None or dma is None:
            continue
        signals[day] = "index" if close > dma else "liquid"
    stamp_from = date.fromisoformat(STAMP_DUTY_FROM)
    accounts = {}
    if index_nav.empty or liquid_nav.empty:
        return {
            "available": False,
            "index_scheme": index_scheme,
            "liquid_scheme": liquid_scheme,
            "rejected_schemes": index_rejected + liquid_rejected,
        }
    first = max(index_nav.index[0], liquid_nav.index[0])
    last = min(index_nav.index[-1], liquid_nav.index[-1], VALIDATION_END)
    window_signals = {day: value for day, value in signals.items() if first <= day <= last}
    for label, amount, mode in (
        ("lump_500", 500.0, "lump"),
        ("lump_1000", 1000.0, "lump"),
        ("monthly_sip_500", 500.0, "monthly"),
        ("monthly_sip_1000", 1000.0, "monthly"),
        ("daily_sip_500", 500.0, "daily"),
        ("daily_sip_1000", 1000.0, "daily"),
    ):
        contributions = _contributions(index_nav, first, last, amount, mode)
        result = run_mutual_fund(index_nav, liquid_nav, window_signals, contributions, stamp_from, STAMP_DUTY_RATE)
        result["starting_or_instalment"] = amount
        result["mode"] = mode
        accounts[label] = result
    fresh = _fresh_units(bench, index_scheme, liquid_scheme)
    return {
        "available": True,
        "rule": "Previous Nifty close above its 200-day average selects the direct index fund chosen below. Otherwise the direct liquid fund chosen below. A new contribution deals at the next published NAV. A switch sells at that NAV and buys the other fund at the following published NAV.",
        "not_a_trial": True,
        "path_stops_before_test": True,
        "index_scheme": index_scheme,
        "liquid_scheme": liquid_scheme,
        "rejected_schemes": index_rejected + liquid_rejected,
        "stamp_duty": {"from": STAMP_DUTY_FROM, "rate": STAMP_DUTY_RATE, "note": "Applied to purchases on or after 1 July 2020. No STT and no DP charge."},
        "exit_load": "No exit load was charged. The AMFI NAV file does not state one, and a scheme information document was not parsed.",
        "accounts": accounts,
        "fresh_holding_at_last_nav": fresh,
        "validation_liquid_yield": _compound(cash_yield, VALIDATION_START, VALIDATION_END),
    }


def _pick_scheme(frame, codes, kind: str):
    best = None
    rejected = []
    for code in codes:
        series = series_for(frame, code)
        series = series[series.index <= VALIDATION_END]
        if series.empty:
            rejected.append({"code": code, "label": SCHEME_LABELS.get(code), "reason": "no_nav_in_window"})
            continue
        growth = float(series.iloc[-1] / series.iloc[0])
        if kind == "liquid" and (growth < 1.2 or growth > 5):
            rejected.append(
                {
                    "code": code,
                    "label": SCHEME_LABELS.get(code),
                    "reason": "nav_growth_outside_1.2_to_5",
                    "growth": growth,
                    "start_nav": float(series.iloc[0]),
                    "end_nav": float(series.iloc[-1]),
                }
            )
            continue
        if best is None or series.index[0] < best[0] or (series.index[0] == best[0] and code < best[1]):
            best = (series.index[0], code, series, growth)
    if best is None:
        return None, pd.Series(dtype="float64"), rejected
    return {
        "code": best[1],
        "label": SCHEME_LABELS.get(best[1]),
        "first": str(best[0]),
        "last": str(best[2].index[-1]),
        "start_nav": float(best[2].iloc[0]),
        "end_nav": float(best[2].iloc[-1]),
        "growth_through_validation_end": best[3],
    }, best[2], rejected


def _contributions(nav, first, last, amount, mode) -> list[tuple[date, float]]:
    days = [day for day in nav.index if first <= day <= last]
    if mode == "lump":
        return [(first, amount)]
    if mode == "monthly":
        seen = set()
        out = []
        for day in days:
            key = (day.year, day.month)
            if key in seen:
                continue
            seen.add(key)
            out.append((day, amount))
        return out
    return [(day, amount) for day in days]


def _fresh_units(bench, index_scheme, liquid_scheme) -> dict:
    """Units a new deposit buys at the last NAV on or before the last Nifty session.

    This is a holding, not a backtest return. The NAV is not taken from the validation path.
    """
    if bench.empty or not index_scheme or not liquid_scheme:
        return {"available": False}
    last = _day(bench.index[-1])
    close = _num(bench.loc[bench.index[-1]], "close")
    dma = _num(bench.loc[bench.index[-1]], "dma200")
    target = "index" if close and dma and close > dma else "liquid"
    window_start = date(last.year, last.month, 1)
    recent = fetch_range(cache_dir(), (int(index_scheme["code"]), int(liquid_scheme["code"])), window_start, last)
    series = series_for(recent, int(index_scheme["code"] if target == "index" else liquid_scheme["code"]))
    series = series[series.index <= last]
    if series.empty:
        return {"available": False, "asof": str(last), "target": target, "reason": "no NAV on or before the last Nifty session in the recent AMFI window"}
    nav_day = series.index[-1]
    nav = float(series.loc[nav_day])
    duty = STAMP_DUTY_RATE if nav_day >= date.fromisoformat(STAMP_DUTY_FROM) else 0.0
    scheme = index_scheme if target == "index" else liquid_scheme
    out = {
        "available": True,
        "asof": str(last),
        "nav_day": str(nav_day),
        "target": target,
        "scheme_code": scheme["code"],
        "scheme_label": scheme.get("label"),
        "nav": nav,
        "nifty_close": close,
        "dma200": dma,
        "note": "Holding at the last published NAV on or before the last Nifty session. Not a test-window return.",
    }
    for amount in (500.0, 1000.0):
        units = amount * (1 - duty) / nav
        out[str(int(amount))] = {"units": units, "residual_cash": 0.0, "invested": amount}
    return out


def _previous_session(close: pd.Series | None, day: date):
    if close is None or close.empty:
        return None
    prior = [value for value in close.index if value < day]
    return prior[-1] if prior else None


def _raw_close(close: pd.Series, day: date, actions) -> float | None:
    if day not in close.index:
        return None
    value = float(close.loc[day])
    if value <= 0 or value != value:
        return None
    factor = 1.0
    for action in actions:
        if action.ex_date > day:
            factor *= action.factor
    return value * factor


def _float(value):
    if value is None:
        return None
    text = str(value).replace(",", "").replace("%", "").strip()
    if text in {"", "-", "NA", "NIL", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _switches(targets: dict) -> int:
    last = object()
    changes = 0
    for day in sorted(targets):
        current = targets[day]
        if current != last:
            changes += 1
            last = current
    return changes


def _compound(yields, start, end) -> dict:
    from setu.jobs.edge_study import _compound_return

    return _compound_return(yields, start, end)


def _price(frame, start, end) -> dict:
    from setu.jobs.edge_study import _price_return

    return _price_return(frame, start, end)


def _day(value) -> date:
    return value if isinstance(value, date) and not hasattr(value, "hour") else value.date()


def _write(payload: dict) -> None:
    folder = artifact_dir()
    (folder / "strategy_gate_round3.json").write_text(json.dumps(_jsonable(payload), indent=2), encoding="utf-8")
    (folder / "strategy_gate_round3.md").write_text(render_round3(payload), encoding="utf-8")


def render_round3(payload: dict) -> str:
    lines = [
        "# Round 3",
        "",
        f"Generated {payload['generated_at']}.",
        "",
        f"Trials declared before the run: {payload['trials']}. Ids: {', '.join(payload['trial_ids'])}. Materiality was fixed at {payload['material_market_cap_fraction']} of point-in-time market cap. The untouched test starts {payload['test_start']} and was used: {payload['test_window_used']}.",
        "",
        "## Insider tape",
        "",
        f"PIT rows in the current Nifty 200: {payload['insider'].get('pit_rows')}. Feed starts {payload['insider'].get('pit_feed_starts')}. XBRL files read {payload['insider'].get('xbrl_read')}, failed {payload['insider'].get('xbrl_failed')}, JSON-only rows {payload['insider'].get('json_only')}.",
        f"SAST Reg 29 rows in the current Nifty 200: {payload['insider'].get('sast_rows')}. PDFs accepted {payload['insider'].get('sast_pdf_read')}, rejected {payload['insider'].get('sast_pdf_rejected')}.",
        f"Disclosures that named a market buy but had no usable holding percent, so no market cap: {payload['insider'].get('missing_market_cap')}. Qualified before the price filter: {payload['insider'].get('qualified_before_price_filter')}. Entries after the existing uptrend and liquidity filter: {payload['insider'].get('entries_after_price_filter')}.",
        "",
        "## Promoter open-market",
        "",
    ]
    lines.extend(_row_lines(payload["promoter_open_market"]))
    lines.extend(["", "## Dual momentum", ""])
    for row in payload["sleeves"]:
        lines.extend(_row_lines(row))
        path = row.get("path_2007_through_validation_end") or {}
        lines.append(
            f"2007 through {VALIDATION_END.isoformat()}, not used to enable: net {_fmt(path.get('net_return'))}, trades {path.get('trades')}, max drawdown {_fmt(path.get('max_drawdown'))}, ending {_fmt(path.get('ending_equity'))}, costs {_fmt(path.get('costs'))}."
        )
        lines.append("")
    funds = payload["funds"]
    lines.extend(["", "## Direct mutual funds", "", funds.get("rule") or "", "", funds.get("exit_load") or "", ""])
    if funds.get("index_scheme"):
        lines.append(f"Index scheme {funds['index_scheme']}. Liquid scheme {funds['liquid_scheme']}.")
        lines.append("")
    if funds.get("rejected_schemes"):
        lines.append(f"Schemes not used: {funds['rejected_schemes']}.")
        lines.append("")
    for name, row in (funds.get("accounts") or {}).items():
        lines.append(
            f"- {name}: contributed {_fmt(row.get('contributed'))}, ending {_fmt(row.get('ending_value'))}, profit {_fmt(row.get('profit'))}, "
            f"wealth drawdown {_fmt(row.get('max_drawdown_of_wealth'))}, time-weighted return {_fmt(row.get('time_weighted_return'))}, "
            f"time-weighted drawdown {_fmt(row.get('time_weighted_max_drawdown'))}, switches {row.get('switches')}, costs {_fmt(row.get('costs'))}, "
            f"held {row.get('held')}, index units {_fmt(row.get('index_units'))}, liquid units {_fmt(row.get('liquid_units'))}."
        )
    fresh = funds.get("fresh_holding_at_last_nav") or {}
    if fresh.get("available"):
        lines.extend(["", "### New deposit at the last NAV on or before the last Nifty session", ""])
        lines.append(
            f"Target {fresh.get('target')} scheme {fresh.get('scheme_code')} {fresh.get('scheme_label')} "
            f"NAV {_fmt(fresh.get('nav'))} on {fresh.get('nav_day')}. Nifty close {_fmt(fresh.get('nifty_close'))}, "
            f"200-day average {_fmt(fresh.get('dma200'))}. {fresh.get('note') or ''}"
        )
        for amount in ("500", "1000"):
            row = fresh.get(amount) or {}
            lines.append(f"- ₹{amount}: units {_fmt(row.get('units'))}, residual cash {_fmt(row.get('residual_cash'))}.")
    lines.extend(["", "Nothing in this report is a guarantee of future profit.", ""])
    return "\n".join(lines)


def _row_lines(row: dict) -> list[str]:
    gate = row["gate"]
    validation = row.get("validation") or {}
    lines = [
        f"### {row['id']}",
        "",
        row["description"],
        "",
        f"Gate {'PASS' if gate.get('pass') else 'FAIL'} ({', '.join(gate.get('reasons') or []) or 'none'}). "
        f"Signals {row.get('entry_signals')}. Net {_fmt(validation.get('net_return'))}, trades {validation.get('trades')}, "
        f"profit factor {_fmt(validation.get('profit_factor'))}, expectancy {_fmt(validation.get('avg_trade_pnl'))}, "
        f"max drawdown {_fmt(validation.get('max_drawdown'))}, ending {_fmt(validation.get('ending_equity'))}, costs {_fmt(validation.get('costs'))}, "
        f"deflated Sharpe probability {_fmt(gate.get('deflated_sharpe_probability'))}, walk-forward positive fraction {_fmt(gate.get('walk_forward_positive_fraction'))}.",
        "",
    ]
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
