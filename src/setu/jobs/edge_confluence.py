"""Score the pre-registered evidence rules. The untouched test is not an input.

Nothing in this module chooses a threshold after seeing a return. The trial count
is len(EVIDENCE_IDEAS). A survivorship rule can pass the arithmetic and still
stays out of the paper book.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.book import run_signal_book
from setu.backtest.metrics import walk_forward
from setu.data.bhav_history import cache_path, iter_weekdays, parse_bhav_zip
from setu.data.corporate_actions import load_nse_actions
from setu.data.delivery import cache_path as mto_path
from setu.data.delivery import load_mto_frame
from setu.data.financials import FinancialBook, _distinct_quarters
from setu.data.insider import (
    broadcast_time,
    load_table,
    parse_insider_xbrl,
    pit_dir,
    sast_dir,
    xbrl_dir,
)
from setu.events.insider_screen import market_cap, qualifies
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_round3 import _float, _pdf_ok
from setu.jobs.edge_study import _dividends, _public_metrics, build_liquid_returns, load_financial_book
from setu.paths import artifact_dir
from setu.quant.indicators import wilder_atr
from setu.research.enablement import crop_through, evaluate_candidate
from setu.risk.engine import small_account_limits
from setu.strategy.candidates import CAPITAL_GRID, GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.confluence import (
    BLOCKED_ENTRY_DATES,
    BUYBACK_FRESH,
    CONFLUENCE_MINIMA,
    DELIVERY_FRESH,
    DELIVERY_LOOKBACK,
    EARNINGS_FRESH,
    FLAG_NAMES,
    MIN_EDGE_MULTIPLE,
    PARTIAL_AT_R,
    PRIMARY_MINIMUM,
    PROMOTER_FRESH,
    RESULTS_DESC,
    RET_LOOKBACK,
    REWARD_R,
    VOL_LOOKBACK,
    EVIDENCE_IDEAS,
    blocked_entry,
    confluence_count,
    delivery_spike,
    earnings_consistent,
    evidence_trials,
    is_equity_buyback,
    low_vol_threshold,
)
from setu.strategy.costs import CostSchedule
from setu.strategy.lowprice import (
    BREAKOUT_LOOKBACK,
    MAX_BAR_RANGE,
    MIN_MEDIAN_TURNOVER,
    PRICE_CAP,
    PRICE_CAP_TIGHT,
    SURVEILLANCE_SERIES,
    TURNOVER_LOOKBACK,
)
from setu.strategy.round3 import BUYER_CATEGORIES
from setu.timeutil import IST, MARKET_OPEN, as_ist, now_ist

_PANEL = "bhav_panel_2015_2021.pkl"
_BHAV_START = date(2015, 1, 1)
_MTO_START = date(2015, 11, 1)


def run_confluence() -> dict:
    print("confluence panel", flush=True)
    panel = _panel()
    print(f"confluence rows {len(panel)} symbols {panel['symbol'].nunique()}", flush=True)
    actions, action_counts = load_nse_actions(cache_dir() / "nse_corporate_actions")
    by_symbol: dict[str, list] = {}
    for action in actions:
        by_symbol.setdefault(action.symbol, []).append(action)
    mto = load_mto_frame(cache_dir() / "nse_mto", _MTO_START, VALIDATION_END)
    mto = mto[mto["series"] == "EQ"] if not mto.empty else mto
    print(f"confluence delivery rows {len(mto)}", flush=True)
    bars, features = _bars_and_features(panel, by_symbol)
    print(f"confluence featured {len(bars)}", flush=True)
    benchmark, cash_yield, yield_notes = _market()
    sessions = [day for day in benchmark.index if _BHAV_START <= day <= VALIDATION_END]
    previous = {day: sessions[i - 1] for i, day in enumerate(sessions) if i}
    nxt = {sessions[i]: sessions[i + 1] for i in range(len(sessions) - 1)}
    session_set = set(sessions)
    _attach_delivery(features, mto)
    _attach_cross_section(features, benchmark)
    snapshots = _snapshots()
    _attach_sector(features, snapshots)
    promoter, promoter_notes = _promoter_events(bars, by_symbol, sessions, session_set, nxt, previous)
    buybacks, buyback_notes = _buyback_events(sessions, session_set, nxt, previous)
    earnings, earnings_notes = _earnings_events(sessions, session_set, nxt, previous)
    result_blocks, result_notes = _result_blocks(sessions, session_set, nxt)
    fresh = {
        "delivery": _event_fresh(features, "delivery_event", sessions, DELIVERY_FRESH),
        "promoter": _event_fresh_from(promoter, sessions, PROMOTER_FRESH),
        "buyback": _event_fresh_from(buybacks, sessions, BUYBACK_FRESH),
        "earnings": _event_fresh_from(earnings, sessions, EARNINGS_FRESH),
    }
    entries = _entries(features, benchmark, sessions, nxt, previous, fresh, promoter, buybacks, earnings, result_blocks)
    print("confluence books", flush=True)
    limits = small_account_limits()
    simulated = {}
    for idea in EVIDENCE_IDEAS:
        spec = _exit_spec(idea.id, limits)
        simulated[idea.id] = _run_idea(idea.id, entries[idea.id], bars, benchmark, cash_yield, spec)
        trades = simulated[idea.id]["gate_trades"]
        print(f"{idea.id} signals {simulated[idea.id]['entry_signals']} trades {trades}", flush=True)
    liquid = _run_idea("liquid_cash", {}, bars, benchmark, cash_yield, _exit_spec("liquid_cash", limits))
    nifty_net = _nifty_net(benchmark)
    rows = []
    enabled = []
    for idea in EVIDENCE_IDEAS:
        block = _judge(idea, simulated[idea.id], cash_yield, liquid, nifty_net)
        rows.append(block)
        if idea.enableable and block["gate"]["pass"]:
            enabled.append(idea.id)
    payload = {
        "generated_at": now_ist().isoformat(),
        "trials": evidence_trials(),
        "trial_ids": [idea.id for idea in EVIDENCE_IDEAS],
        "flag_names": list(FLAG_NAMES),
        "confluence_minima": list(CONFLUENCE_MINIMA),
        "enabled": enabled,
        "test_window_used": False,
        "test_window_note": (
            f"The cash bhavcopy cache ends {VALIDATION_END.isoformat()}. "
            f"The untouched window from {TEST_START.isoformat()} was not loaded."
        ),
        "validation_start": VALIDATION_START.isoformat(),
        "validation_end": VALIDATION_END.isoformat(),
        "gate_capital": GATE_CAPITAL,
        "reward_r": REWARD_R,
        "min_edge_multiple": MIN_EDGE_MULTIPLE,
        "partial_at_r": PARTIAL_AT_R,
        "ideas": rows,
        "promoter": promoter_notes,
        "buyback": buyback_notes,
        "earnings": earnings_notes,
        "results_calendar": result_notes,
        "actions": action_counts,
        "delivery_files": int(sum(1 for day in iter_weekdays(_MTO_START, VALIDATION_END) if mto_path(cache_dir() / "nse_mto", day).exists())),
        "bhav_rows": int(len(panel)),
        "symbols": int(panel["symbol"].nunique()),
        "snapshots": [{"asof": day.isoformat(), "names": len(mapping)} for day, mapping in snapshots],
        "yield": yield_notes,
        "blocked_entry_dates": sorted(day.isoformat() for day in BLOCKED_ENTRY_DATES),
        "gaps": _gaps(),
        "price_cap_note": (
            f"₹{PRICE_CAP_TIGHT:g} is a count of the same ₹{PRICE_CAP:g} trades, not another trial."
        ),
    }
    _write(payload)
    return payload


def _exit_spec(idea_id: str, limits):
    from dataclasses import replace

    partial = PARTIAL_AT_R
    trail = True
    ratchet = True
    hold = limits
    if idea_id == "confluence_min_4_fixed_stop":
        partial = None
        trail = False
        ratchet = False
    elif idea_id == "confluence_min_4_no_partial":
        partial = None
    elif idea_id == "confluence_min_4_time15":
        hold = replace(limits, max_hold_sessions=15)
    return {"limits": hold, "partial": partial, "trail": trail, "ratchet": ratchet}


def _run_idea(idea_id, entries, bars, benchmark, cash_yield, spec) -> dict:
    used = {symbol: bars[symbol] for symbol in entries if symbol in bars and entries[symbol]}
    signals = sum(len(days) for days in entries.values())
    runs = {}
    schedules = [CostSchedule(), CostSchedule(dp_charge_inr=0.0)]
    for schedule in schedules:
        capitals = CAPITAL_GRID if schedule.dp_charge_inr else (GATE_CAPITAL,)
        for capital in capitals:
            runs[(schedule.dp_charge_inr, float(capital))] = run_signal_book(
                used,
                benchmark,
                entries,
                cash_yield,
                VALIDATION_START,
                VALIDATION_END,
                float(capital),
                limits=spec["limits"],
                costs=schedule,
                strategy_id=idea_id,
                reward_r=REWARD_R,
                min_edge_multiple=MIN_EDGE_MULTIPLE,
                partial_at_r=spec["partial"],
                trail=spec["trail"],
                ratchet=spec["ratchet"],
            )
    gate = runs[(CostSchedule().dp_charge_inr, float(GATE_CAPITAL))]
    return {
        "entry_signals": signals,
        "runs": runs,
        "gate_trades": gate.metrics.get("trades"),
        "under_50": _price_slice(entries, bars, PRICE_CAP),
        "under_20": _price_slice(entries, bars, PRICE_CAP_TIGHT),
    }


def _price_slice(entries, bars, cap: float) -> int:
    count = 0
    for symbol, days in entries.items():
        frame = bars.get(symbol)
        if frame is None:
            continue
        for day in days:
            loc = frame.index.get_loc(day) if day in frame.index else None
            if not isinstance(loc, int) or loc == 0:
                continue
            previous = float(frame.iloc[loc - 1]["close"])
            if previous < cap:
                count += 1
    return count


def _judge(idea, simulated, cash_yield, liquid, nifty_net) -> dict:
    key = (CostSchedule().dp_charge_inr, float(GATE_CAPITAL))
    gate_run = simulated["runs"][key]
    equity = crop_through(gate_run.equity, VALIDATION_END)
    trades = [trade for trade in gate_run.trades if trade.exit_date <= VALIDATION_END]
    folded = walk_forward(equity, gate_run.benchmark, trades)
    gate = evaluate_candidate(equity, gate_run.metrics, folded, cash_yield, evidence_trials())
    if not idea.enableable:
        gate = {**gate, "pass": False, "reasons": [*gate["reasons"], "survivorship_universe_not_enableable"]}
    zero = CostSchedule(dp_charge_inr=0.0)
    sensitivity = simulated["runs"][(zero.dp_charge_inr, float(GATE_CAPITAL))]
    grid = []
    for capital in CAPITAL_GRID:
        run = simulated["runs"][(CostSchedule().dp_charge_inr, float(capital))]
        grid.append(
            {
                "starting_equity": capital,
                "ending_equity": run.metrics.get("ending_equity"),
                "net_return": run.metrics.get("net_return"),
                "trades": run.metrics.get("trades"),
                "costs": run.metrics.get("costs"),
                "max_drawdown": run.metrics.get("max_drawdown"),
            }
        )
    return {
        "id": idea.id,
        "enableable": idea.enableable,
        "description": idea.description,
        "entry_signals": simulated["entry_signals"],
        "entries_previous_close_under_50": simulated["under_50"],
        "entries_previous_close_under_20": simulated["under_20"],
        "gate": gate,
        "validation": {
            **_public_metrics(gate_run.metrics),
            "avg_win": gate_run.metrics.get("avg_win"),
            "avg_loss": gate_run.metrics.get("avg_loss"),
            "avg_holding_sessions": gate_run.metrics.get("avg_holding_sessions"),
        },
        "walk_forward": [
            {"start": row.get("start"), "end": row.get("end"), "net_return": row.get("net_return"), "trades": row.get("trades")}
            for row in folded
        ],
        "skips": gate_run.skips,
        "capital_grid": grid,
        "dp_off_gate_capital": _public_metrics(sensitivity.metrics),
        "validation_liquid_fund": _public_metrics(liquid["runs"][key].metrics),
        "validation_nifty_price_index": nifty_net,
        "test_period_omitted": True,
    }


def _panel() -> pd.DataFrame:
    target = cache_dir() / _PANEL
    if target.exists():
        return pd.read_pickle(target)
    frames = []
    for day in iter_weekdays(_BHAV_START, VALIDATION_END):
        path = cache_path(cache_dir() / "nse_bhav_cm", day)
        if not path.exists() or path.stat().st_size < 200:
            continue
        frame = parse_bhav_zip(path)
        if frame.empty:
            continue
        frame = frame.copy()
        frame["date"] = day
        frames.append(frame)
    panel = pd.concat(frames, ignore_index=True)
    panel.to_pickle(target)
    return panel


def _bars_and_features(panel: pd.DataFrame, actions_by_symbol: dict) -> tuple[dict, pd.DataFrame]:
    bars = {}
    pieces = []
    for symbol, group in panel.groupby("symbol", sort=False):
        frame = _feature_frame(group.sort_values("date"), actions_by_symbol.get(symbol, []))
        if frame is None or frame.empty:
            continue
        bars[symbol] = frame
        piece = frame.loc[:, ["close", "series", "ret60", "vol63", "dma200", "liquid", "new_high", "delivery_event"]].copy()
        piece["symbol"] = symbol
        piece["date"] = frame.index
        pieces.append(piece.reset_index(drop=True))
    features = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame()
    return bars, features


def _feature_frame(group: pd.DataFrame, actions) -> pd.DataFrame | None:
    group = group.drop_duplicates("date", keep="last")
    if len(group) < TURNOVER_LOOKBACK:
        return None
    dates = group["date"].tolist()
    close = group["close"].to_numpy(float)
    high = group["high"].to_numpy(float)
    low = group["low"].to_numpy(float)
    opened = group["open"].to_numpy(float)
    turnover = group["turnover"].to_numpy(float)
    mult = np.ones(len(dates))
    cum = 1.0
    cursor = 0
    facts = sorted(actions, key=lambda action: _day(action.ex_date))
    for index, day in enumerate(dates):
        while cursor < len(facts) and _day(facts[cursor].ex_date) <= day:
            cum *= float(facts[cursor].factor)
            cursor += 1
        mult[index] = cum
    level = close / mult
    ret60 = np.full(len(close), np.nan)
    if len(close) > RET_LOOKBACK:
        base = level[:-RET_LOOKBACK]
        good = base > 0
        ret60[RET_LOOKBACK:] = np.where(good, level[RET_LOOKBACK:] / np.where(good, base, np.nan) - 1.0, np.nan)
    daily = np.full(len(close), np.nan)
    if len(close) > 1:
        base = level[:-1]
        good = base > 0
        daily[1:] = np.where(good, level[1:] / np.where(good, base, np.nan) - 1.0, np.nan)
    vol = pd.Series(daily).rolling(VOL_LOOKBACK).std().to_numpy()
    prior_max = pd.Series(level).shift(1).rolling(BREAKOUT_LOOKBACK).max().to_numpy()
    new_high = (level > prior_max) & np.isfinite(prior_max)
    median = np.full(len(turnover), np.nan)
    if len(turnover) >= TURNOVER_LOOKBACK:
        view = np.lib.stride_tricks.sliding_window_view(turnover, TURNOVER_LOOKBACK)
        median[TURNOVER_LOOKBACK - 1 :] = np.partition(view, TURNOVER_LOOKBACK // 2, axis=1)[:, TURNOVER_LOOKBACK // 2]
    span = np.where(close > 0, (high - low) / close, np.inf)
    series = group["series"].astype(str).str.upper().to_numpy()
    liquid = (median >= MIN_MEDIAN_TURNOVER) & (span <= MAX_BAR_RANGE) & (series == "EQ") & np.isfinite(median)
    work = pd.DataFrame(
        {
            "open": opened,
            "high": high,
            "low": low,
            "close": close,
            "volume": np.where(close > 0, turnover / close, 0.0),
            "series": series,
        },
        index=pd.Index(dates, name="date"),
    )
    work["dma50"] = work["close"].rolling(50).mean()
    work["dma200"] = work["close"].rolling(200).mean()
    work["atr14"] = wilder_atr(work, 14)
    work["ret60"] = ret60
    work["vol63"] = vol
    work["hv20"] = pd.Series(daily, index=work.index).rolling(20).std() * np.sqrt(252)
    work["slope60"] = _slope(np.log(np.where(close > 0, close, np.nan)), 60)
    work["adtv20"] = pd.Series(turnover, index=work.index).rolling(20).mean()
    work["liquid"] = liquid
    work["new_high"] = new_high
    work["delivery_event"] = False
    work["low_vol"] = False
    work["sector_top"] = False
    return work


def _slope(log_close: np.ndarray, window: int) -> np.ndarray:
    out = np.full(len(log_close), np.nan)
    if len(log_close) < window:
        return out
    x = np.arange(window, dtype=float)
    x = x - x.mean()
    denom = float(np.dot(x, x))
    finite = np.isfinite(log_close)
    if not finite.all():
        log_close = np.where(finite, log_close, 0.0)
    dots = np.convolve(log_close, x[::-1], mode="valid") / denom
    out[window - 1 :] = dots
    if not finite.all():
        bad = np.convolve((~finite).astype(float), np.ones(window), mode="valid")
        out[window - 1 :] = np.where(bad > 0, np.nan, out[window - 1 :])
    return out


def _attach_delivery(features: pd.DataFrame, mto: pd.DataFrame) -> None:
    if features.empty or mto.empty:
        return
    parts = []
    for symbol, group in mto.groupby("symbol", sort=False):
        group = group.sort_values("date")
        values = group["deliverable_qty"].to_numpy(float)
        median = np.full(len(values), np.nan)
        if len(values) > DELIVERY_LOOKBACK:
            view = np.lib.stride_tricks.sliding_window_view(values, DELIVERY_LOOKBACK)
            median[DELIVERY_LOOKBACK:] = np.partition(view[:-1], DELIVERY_LOOKBACK // 2, axis=1)[:, DELIVERY_LOOKBACK // 2]
        kept = group.copy()
        kept["prior_median"] = median
        parts.append(kept)
    delivery = pd.concat(parts, ignore_index=True)
    merged = features.merge(
        delivery[["date", "symbol", "delivery_pct", "deliverable_qty", "prior_median"]],
        on=["date", "symbol"],
        how="left",
    )
    # Previous close on the bhav tape, not the delivery file.
    merged = merged.sort_values(["symbol", "date"])
    previous_close = merged.groupby("symbol")["close"].shift(1)
    flag = (
        merged["delivery_pct"].ge(60)
        & previous_close.gt(0)
        & merged["close"].gt(previous_close)
        & merged["prior_median"].gt(0)
        & merged["deliverable_qty"].ge(1.5 * merged["prior_median"])
    ).fillna(False)
    merged["delivery_event"] = flag
    on = {(symbol, day): value for symbol, day, value in zip(merged["symbol"], merged["date"], flag)}
    features["delivery_event"] = [bool(on.get((symbol, day), False)) for symbol, day in zip(features["symbol"], features["date"])]


def _attach_cross_section(features: pd.DataFrame, benchmark: pd.DataFrame) -> None:
    features["low_vol"] = False
    nifty_ret = benchmark["ret60"]
    for day, group in features.groupby("date", sort=False):
        liquid = group[group["liquid"].astype(bool)]
        threshold = low_vol_threshold(liquid["vol63"].tolist())
        if threshold is None:
            continue
        chosen = liquid.index[liquid["vol63"].le(threshold) & liquid["vol63"].notna()]
        features.loc[chosen, "low_vol"] = True
    days = pd.unique(features["date"])
    ret_map = {day: _num(nifty_ret, day) for day in days}
    up_map = {day: _above_dma(benchmark, day) for day in days}
    features["nifty_ret60"] = features["date"].map(ret_map)
    features["nifty_up"] = features["date"].map(up_map)
    features["relative_strength"] = (
        features["liquid"].astype(bool)
        & features["ret60"].notna()
        & features["nifty_ret60"].notna()
        & features["dma200"].notna()
        & (features["ret60"] > features["nifty_ret60"])
        & (features["close"] > features["dma200"])
    )


def _attach_sector(features: pd.DataFrame, snapshots: list[tuple[date, dict[str, str]]]) -> None:
    features["sector_top"] = False
    if not snapshots:
        return
    asofs = [day for day, _mapping in snapshots]
    for day, group in features.groupby("date", sort=False):
        mapping = _mapping_asof(asofs, snapshots, day)
        if not mapping:
            continue
        liquid = group[group["liquid"].astype(bool) & group["ret60"].notna()]
        buckets: dict[str, list[float]] = {}
        symbols: dict[str, list] = {}
        for index, row in liquid.iterrows():
            industry = mapping.get(row["symbol"])
            if not industry:
                continue
            buckets.setdefault(industry, []).append(float(row["ret60"]))
            symbols.setdefault(industry, []).append(index)
        ranked = [(name, values) for name, values in buckets.items() if len(values) >= 5]
        if not ranked:
            continue
        best_name = max(ranked, key=lambda item: float(np.mean(item[1])))[0]
        keep = [index for index in symbols[best_name] if float(features.at[index, "ret60"]) > 0]
        if keep:
            features.loc[keep, "sector_top"] = True


def _mapping_asof(asofs, snapshots, day: date) -> dict[str, str]:
    chosen = None
    for asof, mapping in snapshots:
        if asof <= day:
            chosen = mapping
        else:
            break
    return chosen or {}


def _entries(features, benchmark, sessions, nxt, previous, fresh, promoter, buybacks, earnings, result_blocks) -> dict:
    blank = {idea.id: {} for idea in EVIDENCE_IDEAS}
    if features.empty:
        return blank
    by_symbol: dict[str, pd.DataFrame] = {symbol: group.set_index("date") for symbol, group in features.groupby("symbol", sort=False)}
    for symbol, frame in by_symbol.items():
        for row in frame.itertuples():
            day = row.Index
            entry = nxt.get(day)
            if entry is None or entry < VALIDATION_START or entry > VALIDATION_END:
                continue
            if not bool(row.liquid) or str(row.series) in SURVEILLANCE_SERIES or str(row.series) != "EQ":
                continue
            flags = {
                "delivery": day in fresh["delivery"].get(symbol, ()),
                "low_vol": bool(row.low_vol),
                "relative_strength": bool(row.relative_strength),
                "sector_top": bool(row.sector_top),
                "promoter": day in fresh["promoter"].get(symbol, ()),
                "buyback": day in fresh["buyback"].get(symbol, ()),
                "earnings": day in fresh["earnings"].get(symbol, ()),
            }
            if bool(row.delivery_event):
                _add(blank["delivery_spike"], symbol, entry)
            if bool(row.low_vol):
                _add(blank["low_vol_tilt"], symbol, entry)
            if bool(row.relative_strength):
                _add(blank["relative_strength"], symbol, entry)
                if not blocked_entry(entry):
                    _add(blank["rs_avoid_calendar"], symbol, entry)
                if symbol in result_blocks and entry not in result_blocks.get(symbol, ()):
                    _add(blank["rs_avoid_results"], symbol, entry)
            if bool(row.sector_top):
                _add(blank["sector_top"], symbol, entry)
            if day in promoter.get(symbol, ()):
                _add(blank["promoter_open_market_bhav"], symbol, entry)
                if float(row.close) < PRICE_CAP:
                    _add(blank["lowprice_promoter_open_market"], symbol, entry)
            if day in buybacks.get(symbol, ()):
                _add(blank["buyback_announcement"], symbol, entry)
            if day in earnings.get(symbol, ()):
                _add(blank["earnings_consistency"], symbol, entry)
            if bool(row.new_high) and bool(row.nifty_up) and float(row.close) < PRICE_CAP:
                _add(blank["lowprice_breakout_nifty"], symbol, entry)
            count = confluence_count(flags)
            if bool(row.nifty_up) and not blocked_entry(entry):
                for minimum in CONFLUENCE_MINIMA:
                    if count >= minimum:
                        _add(blank[f"confluence_min_{minimum}"], symbol, entry)
                if count >= PRIMARY_MINIMUM:
                    _add(blank["confluence_min_4_fixed_stop"], symbol, entry)
                    _add(blank["confluence_min_4_no_partial"], symbol, entry)
                    _add(blank["confluence_min_4_time15"], symbol, entry)
    both = blank["lowprice_ensemble_agree"]
    for symbol, days in blank["lowprice_breakout_nifty"].items():
        overlap = days & blank["lowprice_promoter_open_market"].get(symbol, set())
        if overlap:
            both[symbol] = set(overlap)
    return blank


def _add(bucket, symbol, day) -> None:
    bucket.setdefault(symbol, set()).add(day)


def _event_fresh(features, column, sessions, fresh: int) -> dict[str, set[date]]:
    index = {day: position for position, day in enumerate(sessions)}
    out: dict[str, set[date]] = {}
    hits = features[features[column].astype(bool)]
    for symbol, day in zip(hits["symbol"], hits["date"]):
        position = index.get(day)
        if position is None:
            continue
        out.setdefault(symbol, set()).update(sessions[position : position + fresh])
    return out


def _event_fresh_from(events: dict[str, set[date]], sessions, fresh: int) -> dict[str, set[date]]:
    index = {day: position for position, day in enumerate(sessions)}
    out: dict[str, set[date]] = {}
    for symbol, days in events.items():
        for day in days:
            position = index.get(day)
            if position is None:
                continue
            out.setdefault(symbol, set()).update(sessions[position : position + fresh])
    return out


def _promoter_events(bars, actions_by_symbol, sessions, session_set, nxt, previous) -> tuple[dict, dict]:
    notes = {
        "pit_rows": 0,
        "json_only": 0,
        "xbrl_cached": 0,
        "xbrl_uncached_omitted": 0,
        "xbrl_unparsed": 0,
        "qualified": 0,
        "sast_rows": 0,
        "sast_pdf_read": 0,
        "sast_pdf_rejected": 0,
        "missing_market_cap": 0,
    }
    events: dict[str, set[date]] = {}
    closes = {symbol: frame["close"] for symbol, frame in bars.items()}
    universe = set(closes)
    for row in load_table(pit_dir(cache_dir())):
        symbol = str(row.get("symbol") or "").upper()
        if symbol not in universe:
            continue
        notes["pit_rows"] += 1
        published = broadcast_time(row.get("date"))
        if published is None or published.date() > VALIDATION_END:
            continue
        category = str(row.get("personCategory") or "").strip().lower()
        mode = str(row.get("acqMode") or "").strip().lower()
        side = str(row.get("tdpTransactionType") or "").strip().lower()
        if category not in BUYER_CATEGORIES or "market purchase" not in mode or side not in {"buy", "acquisition"}:
            continue
        if row.get("xbrl"):
            parsed = _cached_xbrl(str(row.get("xbrl")))
            if parsed is None:
                notes["xbrl_uncached_omitted"] += 1
                continue
            if not parsed:
                notes["xbrl_unparsed"] += 1
                continue
            notes["xbrl_cached"] += 1
            for facts in parsed:
                _keep_promoter(
                    events,
                    notes,
                    symbol,
                    published,
                    facts.get("CategoryOfPerson"),
                    facts.get("ModeOfAcquisitionOrDisposal"),
                    facts.get("SecuritiesAcquiredOrDisposedTransactionType"),
                    facts.get("TypeOfInstrument"),
                    _float(facts.get("SecuritiesAcquiredOrDisposedValueOfSecurity")),
                    _float(facts.get("SecuritiesHeldPostAcquistionOrDisposalNumberOfSecurity")),
                    _float(facts.get("SecuritiesHeldPostAcquistionOrDisposalPercentageOfShareholding")),
                    closes,
                    sessions,
                    session_set,
                    nxt,
                )
            continue
        notes["json_only"] += 1
        _keep_promoter(
            events,
            notes,
            symbol,
            published,
            row.get("personCategory"),
            row.get("acqMode"),
            row.get("tdpTransactionType"),
            row.get("secType"),
            _float(row.get("secVal")),
            _float(row.get("afterAcqSharesNo")),
            _float(row.get("afterAcqSharesPer")),
            closes,
            sessions,
            session_set,
            nxt,
        )
    pending = []
    for row in load_table(sast_dir(cache_dir())):
        symbol = str(row.get("symbol") or "").upper()
        if symbol not in universe:
            continue
        notes["sast_rows"] += 1
        published = broadcast_time(row.get("timestamp") or row.get("time"))
        if published is None or published.date() > VALIDATION_END or str(row.get("promoterType")) != "Y":
            continue
        shares = _float(row.get("noOfShareAcq"))
        session = _last_before(sessions, published.date())
        raw = None if session is None else _positive(closes.get(symbol), session)
        value = None if shares is None or raw is None else shares * raw
        signal = _signal_day(published, sessions, session_set, nxt)
        if signal is None:
            continue
        event = _qualify(
            symbol,
            published,
            "promoters",
            row.get("acquisitionMode"),
            row.get("acqSaleType"),
            row.get("acqType"),
            value,
            _float(row.get("noOfShareAft")),
            _float(row.get("totAftShare")),
            closes,
            sessions,
        )
        if event == "no_cap":
            notes["missing_market_cap"] += 1
        elif event:
            pending.append((row, symbol, signal))
    print(f"confluence sast pdfs {len(pending)}", flush=True)
    from concurrent.futures import ThreadPoolExecutor, as_completed

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_pdf_ok, row, {"symbol": symbol}): (symbol, signal) for row, symbol, signal in pending}
        for future in as_completed(futures):
            symbol, signal = futures[future]
            try:
                accepted = bool(future.result())
            except Exception:
                accepted = False
            if accepted:
                notes["sast_pdf_read"] += 1
                events.setdefault(symbol, set()).add(signal)
                notes["qualified"] += 1
            else:
                notes["sast_pdf_rejected"] += 1
    return events, notes


def _cached_xbrl(url: str) -> list[dict] | None:
    name = url.rstrip("/").split("/")[-1]
    path = xbrl_dir(cache_dir()) / name
    if not path.exists() or path.stat().st_size < 100:
        return None
    return parse_insider_xbrl(path.read_text(encoding="utf-8", errors="replace"))


def _keep_promoter(events, notes, symbol, published, category, mode, side, instrument, value, shares, percent, closes, sessions, session_set, nxt):
    signal = _signal_day(published, sessions, session_set, nxt)
    if signal is None:
        return
    event = _qualify(symbol, published, category, mode, side, instrument, value, shares, percent, closes, sessions)
    if event == "no_cap":
        notes["missing_market_cap"] += 1
    elif event:
        events.setdefault(symbol, set()).add(signal)
        notes["qualified"] += 1


def _qualify(symbol, published, category, mode, side, instrument, value, shares, percent, closes, sessions):
    session = _last_before(sessions, published.date())
    raw = None if session is None else _positive(closes.get(symbol), session)
    cap = market_cap(raw, shares, percent)
    if cap is None:
        mode_text = (mode or "").strip().lower()
        screened = "market purchase" in mode_text or mode_text == "open market"
        if value and value > 0 and category and screened:
            return "no_cap"
        return None
    if not qualifies(str(category or ""), mode, side, instrument, value, cap):
        return None
    return True


def _buyback_events(sessions, session_set, nxt, previous) -> tuple[dict, dict]:
    folder = cache_dir() / "n200_ann_20151201_20211231"
    events: dict[str, set[date]] = {}
    notes = {"files": 0, "equity_buyback_blurbs": 0, "symbols": 0}
    if not folder.exists():
        return events, notes
    for path in sorted(folder.glob("*.json")):
        notes["files"] += 1
        rows = json.loads(path.read_text(encoding="utf-8"))
        earliest = None
        symbol = path.stem.upper()
        for row in rows:
            if not is_equity_buyback(row.get("desc"), row.get("attchmntText")):
                continue
            notes["equity_buyback_blurbs"] += 1
            published = broadcast_time(str(row.get("an_dt") or ""))
            if published is None or published.date() > VALIDATION_END:
                continue
            signal = _signal_day(published, sessions, session_set, nxt)
            if signal is None:
                continue
            if earliest is None or signal < earliest:
                earliest = signal
                symbol = str(row.get("symbol") or symbol).upper()
        if earliest is not None:
            events.setdefault(symbol, set()).add(earliest)
    notes["symbols"] = len(events)
    return events, notes


def _earnings_events(sessions, session_set, nxt, previous) -> tuple[dict, dict]:
    book, coverage = load_financial_book()
    events: dict[str, set[date]] = {}
    fired = 0
    for symbol, rows in book._by_symbol.items():
        known: list = []
        for row in rows:
            if row.published_at.date() > VALIDATION_END:
                continue
            known.append(row)
            quarters = _distinct_quarters(known)
            if not earnings_consistent([quarter.net_profit for quarter in quarters]):
                continue
            signal = _signal_day(row.published_at, sessions, session_set, nxt)
            if signal is None:
                continue
            events.setdefault(symbol, set()).add(signal)
            fired += 1
    coverage = dict(coverage)
    coverage["streak_signals"] = fired
    coverage["symbols_with_a_streak"] = len(events)
    return events, coverage


def _result_blocks(sessions, session_set, nxt) -> tuple[dict, dict]:
    folder = cache_dir() / "n200_ann_20151201_20211231"
    blocked: dict[str, set[date]] = {}
    notes = {"filings": 0}
    if not folder.exists():
        return blocked, notes
    index = {day: position for position, day in enumerate(sessions)}
    for path in folder.glob("*.json"):
        symbol = path.stem.upper()
        for row in json.loads(path.read_text(encoding="utf-8")):
            if str(row.get("desc") or "") != RESULTS_DESC:
                continue
            published = broadcast_time(str(row.get("an_dt") or ""))
            if published is None:
                continue
            notes["filings"] += 1
            entry = _entry_day(published, sessions, session_set, nxt)
            if entry is None or entry not in index:
                continue
            position = index[entry]
            blocked.setdefault(symbol, set()).update(sessions[position : position + 2])
    return blocked, notes


def _signal_day(published, sessions, session_set, nxt):
    entry = _entry_day(published, sessions, session_set, nxt)
    if entry is None:
        return None
    position = _session_index(sessions).get(entry)
    if not position:
        return None
    return sessions[position - 1]


def _session_index(sessions) -> dict[date, int]:
    cached = getattr(_session_index, "cache", None)
    if cached is None or cached[0] is not sessions:
        cached = (sessions, {day: position for position, day in enumerate(sessions)})
        _session_index.cache = cached
    return cached[1]


def _entry_day(published, sessions, session_set, nxt):
    local = as_ist(published)
    day = local.date()
    if day in session_set and local.time() <= MARKET_OPEN:
        return day
    if day in session_set:
        return nxt.get(day)
    return _first_after(sessions, day)


def _last_before(sessions, day: date):
    prior = [value for value in sessions if value < day]
    return prior[-1] if prior else None


def _first_after(sessions, day: date):
    for value in sessions:
        if value > day:
            return value
    return None


def _positive(series, day):
    if series is None or day not in series.index:
        return None
    value = float(series.loc[day])
    if value <= 0 or value != value:
        return None
    return value


def _snapshots() -> list[tuple[date, dict[str, str]]]:
    folder = cache_dir() / "membership_archive"
    found = []
    for path in sorted(folder.glob("nifty200_*.csv")):
        stamp = path.stem.split("_", 1)[1][:8]
        day = datetime.strptime(stamp, "%Y%m%d").date()
        if day > VALIDATION_END:
            continue
        frame = pd.read_csv(path)
        mapping = {
            str(symbol).strip().upper(): str(industry).strip()
            for symbol, industry in zip(frame["Symbol"], frame["Industry"])
            if str(symbol).strip() and str(industry).strip()
        }
        found.append((day, mapping))
    return sorted(found)


def _market():
    prices = pd.read_pickle(cache_dir() / "prices_n200_2006_20261021.pkl")
    frames = prices["frames"]
    benchmark = frames["^NSEI"].copy()
    benchmark.index = [_day(value) for value in benchmark.index]
    benchmark = benchmark[~pd.Index(benchmark.index).duplicated(keep="last")].sort_index()
    benchmark = benchmark.loc[benchmark.index <= VALIDATION_END]
    from setu.quant.indicators import enrich

    benchmark = enrich(benchmark)
    benchmark.index = [_day(value) for value in benchmark.index]
    benchmark = benchmark[~pd.Index(benchmark.index).duplicated(keep="last")].sort_index()
    dividends = _dividends()
    cash_yield, notes = build_liquid_returns(frames["LIQUIDBEES.NS"], dividends.get("LIQUIDBEES.NS"))
    cash_yield = cash_yield[cash_yield.index <= VALIDATION_END]
    return benchmark, cash_yield, notes


def _nifty_net(benchmark: pd.DataFrame) -> dict:
    window = benchmark.loc[(benchmark.index >= VALIDATION_START) & (benchmark.index <= VALIDATION_END), "close"].astype(float)
    if len(window) < 2 or float(window.iloc[0]) <= 0:
        return {"sessions": int(len(window)), "net_return": None}
    return {"sessions": int(len(window)), "net_return": float(window.iloc[-1] / window.iloc[0] - 1.0)}


def _above_dma(benchmark: pd.DataFrame, day: date) -> bool:
    if day not in benchmark.index:
        return False
    row = benchmark.loc[day]
    close = _num(row, "close")
    dma = _num(row, "dma200")
    return close is not None and dma is not None and close > dma


def _num(row, column=None):
    if column is None:
        value = row
    else:
        if column not in getattr(row, "index", ()):
            return None
        value = row[column]
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if value != value:
        return None
    return value


def _day(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return value.date()


def _gaps() -> dict:
    return {
        "bulk_and_block": "NSE historical bulk-deals and block-deals for 04-Jan-2021 to 08-Jan-2021 returned HTTP 200 and an HTML shell, not deals. The current snapshot endpoint is one session (19 Oct 2026). BSE BulkDeal returned HTTP 403. No institutional-buyer trial was run.",
        "amc_portfolios": "AMFI monthly-portfolio page returned HTTP 404. portal amjan2016repo.xls returned HTTP 404. No scheme-count trial was run.",
        "shareholding_pattern": "NSE corporate-share-holdings for INFY returned HTTP 404. No MF/DII/FII holding-change trial was run.",
        "news_sentiment": "No point-in-time sentiment source was available. No sentiment trial was run.",
        "analyst_estimates": "No point-in-time estimate or upgrade file was available. Analyst-meet announcements are not estimate changes. No upgrade trial was run.",
        "pledge_reduction": "Pledge blurbs do not say whether the encumbrance was created or released. No pledge-reduction trial was run.",
        "fii_dii_cash": "fiidiiTradeReact returns the latest cash session only. fo/fii_stats XLS files are FII derivatives statistics, not cash-market DII flow, and were not used as a trial.",
        "surveillance_lists": "ASM/GSM history was not retrieved. BE, BZ, BL, and BT on that day's bhavcopy are excluded. Names that stayed in EQ are not.",
        "circuits": "The bhavcopy has no price band. A 20% gap and a one-price bar are the book's existing proxy, not an official circuit.",
        "open_market_buyback": "Most buyback blurbs do not say open market or tender. The rule is the announcement, not a confirmed open-market buyback.",
        "sector_gap": "Nifty 200 membership files used for industry are 13 Nov 2017, 13 Jan 2018, 15 Mar 2018, and 2 Feb 2019. Nothing before the first file, and no file between Feb 2019 and the validation end. Later files are after 2021 and were not used.",
    }


def _write(payload: dict) -> None:
    folder = artifact_dir()
    (folder / "strategy_gate_confluence.json").write_text(json.dumps(_jsonable(payload), indent=2), encoding="utf-8")
    (folder / "strategy_gate_confluence.md").write_text(render_confluence(payload), encoding="utf-8")
    enabled = {
        "generated_at": payload["generated_at"],
        "enabled": payload["enabled"],
        "trials": payload["trials"],
        "test_window_used": False,
    }
    (folder / "strategy_gate_confluence_enabled.json").write_text(json.dumps(enabled, indent=2), encoding="utf-8")


def _fmt(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def render_confluence(payload: dict) -> str:
    lines = [
        "# Evidence confluence",
        "",
        f"Generated {payload['generated_at']}.",
        "",
        f"Trials counted toward deflated Sharpe: {payload['trials']}.",
        f"Enabled for paper: {payload['enabled'] or '[]'}.",
        f"Test window used: {payload['test_window_used']}. {payload['test_window_note']}",
        "",
        "The gate is the unchanged 2016–2021 hurdle at ₹10,00,000 with the ₹15.93 DP schedule. "
        "A zero-DP column is a cost sensitivity and is not a trial. "
        "Rules built only on the current Nifty 200 filing cache are marked not enableable.",
        "",
        "## Results",
        "",
    ]
    for row in payload["ideas"]:
        gate = row["gate"]
        validation = row["validation"] or {}
        lines.append(
            f"- `{row['id']}` {'enableable' if row['enableable'] else 'not enableable'}: "
            f"{'PASS' if gate.get('pass') else 'FAIL'} {', '.join(gate.get('reasons') or [])}. "
            f"Signals {row['entry_signals']}. Trades {validation.get('trades')}. "
            f"Hit rate {_fmt(validation.get('win_rate'))}. "
            f"Avg win {_fmt(validation.get('avg_win'))}. Avg loss {_fmt(validation.get('avg_loss'))}. "
            f"Net {_fmt(validation.get('net_return'))}. PF {_fmt(validation.get('profit_factor'))}. "
            f"Max DD {_fmt(validation.get('max_drawdown'))}. "
            f"DSR p {_fmt(gate.get('deflated_sharpe_probability'))}. "
            f"Walk-forward {gate.get('walk_forward_windows')} windows, positive {_fmt(gate.get('walk_forward_positive_fraction'))}. "
            f"Under ₹50 entries {row['entries_previous_close_under_50']}, under ₹20 {row['entries_previous_close_under_20']}. "
            f"DP-off net {_fmt((row.get('dp_off_gate_capital') or {}).get('net_return'))}."
        )
    liquid = (payload["ideas"][0].get("validation_liquid_fund") if payload["ideas"] else {}) or {}
    nifty = (payload["ideas"][0].get("validation_nifty_price_index") if payload["ideas"] else {}) or {}
    lines.extend(
        [
            "",
            f"Liquid-fund book over the same sessions: net {_fmt(liquid.get('net_return'))}, trades {liquid.get('trades')}.",
            f"Nifty price index over the validation sessions: net {_fmt(nifty.get('net_return'))}.",
            "",
            "## What was not tested",
            "",
        ]
    )
    for key, text in payload["gaps"].items():
        lines.append(f"- {key}: {text}")
    lines.extend(
        [
            "",
            "## Coverage",
            "",
            f"Bhavcopy rows {payload['bhav_rows']}, symbols {payload['symbols']}. Delivery files {payload['delivery_files']}.",
            f"Promoter notes: {json.dumps(payload['promoter'], default=str)}.",
            f"Buyback notes: {json.dumps(payload['buyback'], default=str)}.",
            f"Earnings notes: {json.dumps(payload['earnings'], default=str)}.",
            f"Results filings: {json.dumps(payload['results_calendar'], default=str)}.",
            f"Membership snapshots: {json.dumps(payload['snapshots'])}.",
            "",
        ]
    )
    return "\n".join(lines)


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    if isinstance(value, float) and value != value:
        return None
    return value


def load_confluence_enabled() -> list[str]:
    """Paper stock ids from this search. Missing file enables nothing."""
    path = artifact_dir() / "strategy_gate_confluence_enabled.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    allowed = {idea.id for idea in EVIDENCE_IDEAS if idea.enableable}
    return [item for item in payload.get("enabled") or [] if item in allowed]
