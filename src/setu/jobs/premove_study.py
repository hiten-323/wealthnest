"""Score pre-declared features of a 5% close-to-close gainer.

The feature is knowable at the previous close, or from an announcement
timestamped before 09:15. The fill is that session's open. A gap printed at
the open being bought is not a rule. 2022 is not loaded.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise, walk_forward
from setu.data.announcements import month_path
from setu.data.bhav_history import cache_path, iter_weekdays, parse_bhav_zip
from setu.data.bulk_deals import load_deals
from setu.data.delivery import cache_path as mto_path
from setu.data.delivery import parse_mto
from setu.jobs.acquire import cache_dir
from setu.jobs.downside_study import _cash_yield
from setu.jobs.ema_study import _nifty_close, ema_trial_count
from setu.paths import artifact_dir
from setu.research.enablement import MIN_TRADES, evaluate_candidate
from setu.strategy.candidates import GATE_CAPITAL, TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.costs import CostSchedule, execution_drag_rate, intraday_schedule, trade_costs
from setu.strategy.defence import first_open_after
from setu.strategy.event_engine import mappings
from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER
from setu.strategy.premove import (
    BLOCKED,
    BULK_SESSIONS,
    FEATURES,
    announcement_kind,
    clean_bar,
    delivery_spike,
    first_entry_session,
    gainer_day,
    prior_gap_flag,
    recent_bulk,
    relative_strength_20,
    relative_strength_prior,
    rule_ids,
    volume_build,
)
from setu.strategy.variants import round_trip_pnl
from setu.timeutil import now_ist

_CAPITALS = (500.0, 25_000.0, float(GATE_CAPITAL))
_EXTRA_BLOCKED = (
    {
        "id": "bse_panel",
        "plain": "Not scored. A 2016 BSE bhavcopy request returned an HTML page. This study uses NSE EQ only.",
    },
    {
        "id": "index_reconstitution",
        "plain": "Not scored. No point-in-time Nifty or Sensex addition file is on this machine. The undated constituent lists were not used.",
    },
)


def premove_trial_count(include_bulk: bool) -> int:
    prior = ema_trial_count()
    if prior != 719:
        raise RuntimeError(f"pre-move prior trial count drifted: {prior}")
    return prior + len(rule_ids(include_bulk))


def run_premove() -> dict:
    sessions, symbols, features, nifty = _panel()
    if not sessions or sessions[-1] >= TEST_START or sessions[0] >= TEST_START:
        raise RuntimeError("pre-move panel includes the untouched test or is empty")
    if len(sessions) < 400:
        raise RuntimeError("pre-move history is not on disk")
    features["nifty_close"] = nifty
    include_bulk, coverage, deal = _bulk(symbols, sessions)
    flags, ann_stats = _flags(features, nifty, deal, sessions, symbols, include_bulk)
    liquid, clean, gainers = _labels(features)
    population = _to_entry(liquid)
    enrichment = _enrich(flags, gainers, population, clean, sessions)
    gap_share = _gap_share(features, gainers, population, sessions)
    coincidence = _coincidence(gainers, population, sessions, symbols)
    cash = _cash_yield(sessions)
    trials = premove_trial_count(include_bulk)
    rows = []
    for identity in rule_ids(include_bulk):
        feature_name, exit_name = _split(identity)
        schedule = intraday_schedule() if exit_name == "close" else CostSchedule()
        entry = flags[feature_name] & population & _to_entry(clean)
        books = {
            capital: _book(identity, entry, features, sessions, cash, schedule, exit_name, capital)
            for capital in _CAPITALS
        }
        gate_book = books[float(GATE_CAPITAL)]
        metrics = gate_book["metrics"]
        gate = evaluate_candidate(gate_book["equity"], metrics, gate_book["walk"], cash, trials)
        trades = int(metrics.get("trades") or 0)
        row = {
            "id": identity,
            "feature": feature_name,
            "exit": exit_name,
            "cost": schedule.name,
            "pass": bool(gate["pass"]),
            "sample_too_small_for_gate": trades < MIN_TRADES,
            "reasons": list(gate.get("reasons") or []),
            "trades": trades,
            "hit_rate": metrics.get("win_rate"),
            "profit_factor": metrics.get("profit_factor"),
            "avg_trade_pnl": metrics.get("avg_trade_pnl"),
            "capture_rate": gate_book["capture_rate"],
            "capture_hits": gate_book["capture_hits"],
            "unaffordable": gate_book["unaffordable"],
            "net_return": metrics.get("net_return"),
            "max_drawdown": metrics.get("max_drawdown"),
            "deflated_sharpe_probability": gate.get("deflated_sharpe_probability"),
            "walk_forward_windows": gate.get("walk_forward_windows"),
            "walk_forward_positive_fraction": gate.get("walk_forward_positive_fraction"),
            "books": {
                str(int(capital)): _book_row(books[capital]) for capital in (500.0, 25_000.0)
            },
        }
        row["plain"] = _plain(row)
        rows.append(row)
        print(
            f"premove {identity} trades {trades} pass {row['pass']} avg {metrics.get('avg_trade_pnl')}",
            flush=True,
        )
    enabled = [row["id"] for row in rows if row["pass"]]
    blocked = list(BLOCKED)
    if not include_bulk:
        blocked.append(
            {
                "id": "bulk_5d",
                "plain": "Not scored. The NSE bulk and block month files were missing or unreadable, so no deal row was invented.",
            }
        )
    blocked.extend(_EXTRA_BLOCKED)
    payload = {
        "generated_at": now_ist().isoformat(),
        "symbols": len(symbols),
        "sessions": len(sessions),
        "first_session": sessions[0].isoformat(),
        "last_session": sessions[-1].isoformat(),
        "nifty_sessions": int(np.isfinite(nifty).sum()),
        "include_bulk": include_bulk,
        "deal_coverage": coverage,
        "announcements": ann_stats,
        "gainer_rows": int(_validation(gainers & population, sessions).sum()),
        "gap_share_of_gainers": gap_share,
        "index_event_coincidence": coincidence,
        "enrichment": enrichment,
        "tried": len(rows),
        "passed": len(enabled),
        "enabled": enabled,
        "trials": trials,
        "prior_trials": trials - len(rows),
        "new_trials": len(rows),
        "features": list(FEATURES if include_bulk else tuple(name for name in FEATURES if name != "bulk_5d")),
        "min_trades": MIN_TRADES,
        "gate_capital": GATE_CAPITAL,
        "gate_relaxed": False,
        "orders_sent": False,
        "blocked": blocked,
        "variants": rows,
        "test_window_used": False,
        "note": (
            "Each rule is known at the previous close, except an announcement timestamped before 09:15, which may use that morning's open. "
            "The fill is the open. One rule sells that session's close and pays the intraday schedule. "
            "The other sells the next open and pays delivery costs, including DP. "
            "One name is bought, the highest turnover on the signal session. Size stays inside cash. "
            "The ₹500 and ₹25,000 books repeat those signals and are not extra trials. "
            "The gate is judged at ₹10,00,000. Deflated Sharpe counts these rules on top of the 719 trials already scored. "
            "The share of gainer days that opened at least 1% up is a description. "
            "Dated public events already in the catalogue are compared with gainer days and are not scored again."
        ),
    }
    root = artifact_dir()
    (root / "strategy_gate_premove.json").write_text(json.dumps(payload, indent=2, default=_json) + "\n", encoding="utf-8")
    (root / "strategy_gate_premove.md").write_text(_markdown(payload), encoding="utf-8")
    print(f"premove passed {len(enabled)} tried {len(rows)} trials {trials}", flush=True)
    return payload


def _panel():
    bhav_root = cache_dir() / "nse_bhav_cm"
    index_root = cache_dir() / "nse_index"
    buckets: dict[str, list] = {}
    dates: list[date] = []
    nifty_rows: list[float] = []
    for day in iter_weekdays(date(2014, 7, 1), date(2021, 12, 31)):
        index_file = index_root / f"{day.year}" / f"ind_close_all_{day.strftime('%d%m%Y')}.csv"
        bhav = cache_path(bhav_root, day)
        if not index_file.exists() or not bhav.exists():
            continue
        nifty = _nifty_close(index_file)
        if nifty is None:
            continue
        frame = parse_bhav_zip(bhav)
        row_index = len(dates)
        dates.append(day)
        nifty_rows.append(nifty)
        if frame.empty:
            continue
        for record in frame.itertuples(index=False):
            if record.series != "EQ":
                continue
            buckets.setdefault(record.symbol, []).append(
                (
                    row_index,
                    float(record.open),
                    float(record.high),
                    float(record.low),
                    float(record.close),
                    float(record.prev_close),
                    float(record.quantity),
                    float(record.turnover),
                )
            )
        if row_index and row_index % 400 == 0:
            print(f"premove bhav {dates[-1].isoformat()} symbols {len(buckets)}", flush=True)
    if len(dates) < 400:
        raise RuntimeError("pre-move history is not on disk")
    symbols = sorted(symbol for symbol, rows in buckets.items() if len(rows) >= 30)
    shape = (len(dates), len(symbols))
    columns = {name: np.full(shape, np.nan) for name in ("open", "high", "low", "close", "prev", "quantity", "turnover")}
    places = {symbol: index for index, symbol in enumerate(symbols)}
    for symbol, rows in buckets.items():
        column = places.get(symbol)
        if column is None:
            continue
        for row_index, open_, high, low, close, prev, quantity, turnover in rows:
            columns["open"][row_index, column] = open_
            columns["high"][row_index, column] = high
            columns["low"][row_index, column] = low
            columns["close"][row_index, column] = close
            columns["prev"][row_index, column] = prev
            columns["quantity"][row_index, column] = quantity
            columns["turnover"][row_index, column] = turnover
    del buckets
    delivery = np.full(shape, np.nan)
    mto_root = cache_dir() / "nse_mto"
    present = 0
    for row_index, day in enumerate(dates):
        path = mto_path(mto_root, day)
        if not path.exists() or path.stat().st_size < 200:
            continue
        frame = parse_mto(path, day)
        if frame.empty:
            continue
        present += 1
        eq = frame[frame["series"] == "EQ"]
        for record in eq.itertuples(index=False):
            column = places.get(record.symbol)
            if column is None:
                continue
            delivery[row_index, column] = float(record.delivery_pct)
        if row_index and row_index % 400 == 0:
            print(f"premove mto {day.isoformat()} files {present}", flush=True)
    print(f"premove panel dates {len(dates)} symbols {len(symbols)} mto {present}", flush=True)
    features = {**columns, "delivery": delivery, "symbols": symbols}
    return dates, symbols, features, np.array(nifty_rows, dtype=float)


def _bulk(symbols, sessions):
    rows, coverage = load_deals(cache_dir(), date(2014, 7, 1), date(2021, 12, 31))
    missing = sum(int(item.get("months_missing") or 0) for item in coverage.values())
    buys = [row for row in rows if row["side"] == "buy" and row["date"] < TEST_START]
    include = missing == 0 and bool(buys) and bool(coverage)
    deal = np.zeros((len(sessions), len(symbols)), dtype=bool)
    if not include:
        return False, coverage, deal
    places = {symbol: index for index, symbol in enumerate(symbols)}
    date_pos = {day: index for index, day in enumerate(sessions)}
    painted = 0
    for row in buys:
        column = places.get(row["symbol"])
        index = date_pos.get(row["date"])
        if column is None or index is None:
            continue
        deal[index, column] = True
        painted += 1
    coverage = {**coverage, "buy_rows": len(buys), "painted": painted}
    print(f"premove bulk buys {len(buys)} painted {painted}", flush=True)
    return True, coverage, deal


def _flags(features, nifty, deal, sessions, symbols, include_bulk):
    print("premove features", flush=True)
    flags = {
        "delivery_spike": _to_entry(delivery_spike(features["delivery"])),
        "volume_build": _to_entry(volume_build(features["quantity"])),
        "rs_prior": _to_entry(relative_strength_prior(features["close"], features["prev"], nifty)),
        "rs_20": _to_entry(relative_strength_20(features["close"], nifty)),
        "prior_gap": _to_entry(prior_gap_flag(features["open"], features["prev"])),
    }
    if include_bulk:
        flags["bulk_5d"] = _to_entry(recent_bulk(deal, BULK_SESSIONS))
    any_flag, results, board, stats = _announcements(sessions, symbols)
    flags["announcement_any"] = any_flag
    flags["announcement_results"] = results
    flags["announcement_board"] = board
    return flags, stats


def _announcements(sessions, symbols):
    shape = (len(sessions), len(symbols))
    any_flag = np.zeros(shape, dtype=bool)
    results = np.zeros(shape, dtype=bool)
    board = np.zeros(shape, dtype=bool)
    places = {symbol: index for index, symbol in enumerate(symbols)}
    date_pos = {day: index for index, day in enumerate(sessions)}
    root = cache_dir() / "nse_announcements"
    read = 0
    used = 0
    files = 0
    for year in range(2016, 2022):
        for month in range(1, 13):
            path = month_path(root, year, month)
            if not path.exists():
                continue
            files += 1
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    read += 1
                    row = json.loads(line)
                    column = places.get(str(row.get("symbol") or "").upper().replace(" ", ""))
                    if column is None:
                        continue
                    stamp = _stamp(row.get("sort_date") or row.get("an_dt"))
                    if stamp is None or stamp.date() >= TEST_START:
                        continue
                    entry = first_entry_session(sessions, stamp)
                    if entry is None or entry >= TEST_START or entry > VALIDATION_END:
                        continue
                    index = date_pos.get(entry)
                    if index is None:
                        continue
                    any_flag[index, column] = True
                    kind = announcement_kind(str(row.get("desc") or ""))
                    if kind == "results":
                        results[index, column] = True
                    elif kind == "board":
                        board[index, column] = True
                    used += 1
        print(f"premove announcements {year} used {used}", flush=True)
    return any_flag, results, board, {"files": files, "rows_read": read, "rows_on_panel": used}


def _labels(features):
    median = pd.DataFrame(features["turnover"]).rolling(20).median().to_numpy()
    liquid = np.isfinite(median) & (median >= MIN_MEDIAN_TURNOVER)
    clean = clean_bar(features["close"], features["high"], features["low"], features["prev"])
    gainers = gainer_day(features["close"], features["high"], features["low"], features["prev"])
    return liquid, clean, gainers


def _enrich(flags, gainers, population, outcome_clean, sessions) -> list[dict]:
    """Feature rates on the entry day. A jump outside the 20% screen stays out of both groups."""
    rows_on = _val_rows(sessions)
    pop = population & outcome_clean
    pop[~rows_on] = False
    gain = pop & gainers
    rows = []
    for name in FEATURES:
        if name not in flags:
            continue
        flag = flags[name]
        g_hit = int((gain & flag).sum())
        g_n = int(gain.sum())
        base_hit = int((pop & ~gainers & flag).sum())
        base_n = int((pop & ~gainers).sum())
        g_rate = None if g_n == 0 else g_hit / g_n
        b_rate = None if base_n == 0 else base_hit / base_n
        lift = None if g_rate is None or b_rate is None or b_rate == 0 else g_rate / b_rate
        yearly = {}
        for year in range(2016, 2022):
            year_rows = np.array([day.year == year for day in sessions])[:, None]
            g_year = gain & year_rows
            b_year = pop & ~gainers & year_rows
            g_yn = int(g_year.sum())
            b_yn = int(b_year.sum())
            yearly[str(year)] = {
                "gainer_rate": None if g_yn == 0 else int((g_year & flag).sum()) / g_yn,
                "baseline_rate": None if b_yn == 0 else int((b_year & flag).sum()) / b_yn,
            }
        rows.append(
            {
                "id": name,
                "gainer_rate": g_rate,
                "baseline_rate": b_rate,
                "lift": lift,
                "gainer_rows": g_n,
                "baseline_rows": base_n,
                "by_year": yearly,
                "plain": _enrich_plain(name, g_rate, b_rate, lift),
            }
        )
    return rows


def _gap_share(features, gainers, population, sessions) -> dict:
    gap = prior_gap_flag(features["open"], features["prev"])
    chosen = population & gainers
    chosen[~_val_rows(sessions)] = False
    total = int(chosen.sum())
    gapped = int((chosen & gap).sum())
    return {
        "gainer_rows": total,
        "gapped_at_least_1pct": gapped,
        "share": None if total == 0 else gapped / total,
    }


def _coincidence(gainers, population, sessions, symbols) -> dict:
    baskets: dict[date, set[str]] = {}
    for mapping in mappings():
        for event in mapping.events:
            entry = first_open_after(sessions, event.public_at)
            if entry is None or entry < VALIDATION_START or entry > VALIDATION_END:
                continue
            baskets.setdefault(entry, set()).update(mapping.symbols)
    chosen = population & gainers
    chosen[~_val_rows(sessions)] = False
    gainer_days = {sessions[index] for index in range(len(sessions)) if chosen[index].any()}
    overlap_days = gainer_days & set(baskets)
    symbol_hits = 0
    gainer_rows = int(chosen.sum())
    places = {symbol: index for index, symbol in enumerate(symbols)}
    for index, day in enumerate(sessions):
        names = baskets.get(day)
        if not names or not chosen[index].any():
            continue
        for name in names:
            column = places.get(name)
            if column is not None and chosen[index, column]:
                symbol_hits += 1
    return {
        "catalogued_entry_sessions": len(baskets),
        "gainer_sessions": len(gainer_days),
        "sessions_in_both": len(overlap_days),
        "gainer_rows": gainer_rows,
        "gainer_rows_in_a_mapped_basket": symbol_hits,
        "plain": (
            f"Catalogued event entry sessions in 2016–2021: {len(baskets)}. "
            f"Sessions with at least one liquid 5–20% gainer: {len(gainer_days)}. "
            f"Sessions in both: {len(overlap_days)}. "
            f"Gainer rows whose symbol was on a mapped basket that entered that session: {symbol_hits} of {gainer_rows}."
        ),
    }


def _book(identity, entry, features, sessions, cash, schedule, exit_name, capital) -> dict:
    drag = execution_drag_rate(schedule)
    close = features["close"]
    open_ = features["open"]
    high = features["high"]
    low = features["low"]
    prev = features["prev"]
    turnover = features["turnover"]
    symbols = features["symbols"]
    cash_amount = float(capital)
    trades: list[ClosedTrade] = []
    points = []
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    capture_hits = 0
    unaffordable = 0
    holding = None
    for index, day in enumerate(sessions):
        if day < VALIDATION_START or day > VALIDATION_END:
            continue
        rate = cash.get(day, np.nan) if len(cash) else np.nan
        if np.isfinite(rate):
            cash_amount *= 1.0 + float(rate)
        if exit_name == "next_open" and holding is not None:
            raw_exit = float(open_[index, holding["column"]])
            result = round_trip_pnl(holding["raw_entry"], raw_exit, holding["qty"], schedule)
            cash_amount += holding["qty"] * result["sell_px"] - (result["costs"] - holding["buy_costs"])
            total_costs += result["costs"]
            total_slippage += result["slippage"]
            total_notional += holding["qty"] * result["buy_px"]
            trades.append(_trade(identity, symbols, holding, day, index, result))
            if _captured(close, high, low, prev, holding["entry_index"], holding["column"]):
                capture_hits += 1
            holding = None
        exit_index = index if exit_name == "close" else index + 1
        if exit_index >= len(sessions) or sessions[exit_index] > VALIDATION_END or sessions[exit_index] >= TEST_START:
            points.append((day, _marked(cash_amount, holding, close, index)))
            continue
        column = _pick(entry[index], turnover[index - 1] if index else None, open_[index], _exit_row(open_, close, exit_name, index))
        if column is None:
            points.append((day, _marked(cash_amount, holding, close, index)))
            continue
        raw_entry = float(open_[index, column])
        buy_px = raw_entry * (1.0 + drag)
        qty = int(cash_amount // buy_px) if buy_px > 0 else 0
        while qty >= 1:
            outlay = buy_px * qty + trade_costs("BUY", buy_px * qty, "NSE", schedule).total
            if outlay <= cash_amount + 1e-6:
                break
            qty -= 1
        if qty < 1:
            unaffordable += 1
            points.append((day, _marked(cash_amount, holding, close, index)))
            continue
        if exit_name == "close":
            raw_exit = float(close[index, column])
            result = round_trip_pnl(raw_entry, raw_exit, qty, schedule)
            cash_amount += result["pnl"]
            total_costs += result["costs"]
            total_slippage += result["slippage"]
            total_notional += result["buy_px"] * qty
            holding_stub = {"column": column, "qty": qty, "raw_entry": raw_entry, "entry": day, "entry_index": index, "buy_costs": 0.0}
            trades.append(_trade(identity, symbols, holding_stub, day, index, result))
            if _captured(close, high, low, prev, index, column):
                capture_hits += 1
            points.append((day, cash_amount))
            continue
        buy_costs = trade_costs("BUY", buy_px * qty, "NSE", schedule).total
        cash_amount -= buy_px * qty + buy_costs
        holding = {
            "column": column,
            "qty": qty,
            "raw_entry": raw_entry,
            "entry": day,
            "entry_index": index,
            "buy_costs": buy_costs,
        }
        points.append((day, _marked(cash_amount, holding, close, index)))
    if holding is not None:
        # The exit session was required before entry. A position left open is a bug.
        raise RuntimeError("pre-move overnight book still open at the end of validation")
    equity = pd.Series({day: value for day, value in points}, dtype="float64")
    bench = pd.Series(features["nifty_close"], index=pd.Index(sessions)).reindex(equity.index)
    metrics = summarise(equity, bench, trades, total_notional, total_costs, total_slippage, 0.0)
    metrics["avg_trade_pnl"] = None if not trades else float(sum(trade.pnl for trade in trades) / len(trades))
    folded = walk_forward(equity, bench, trades) if len(equity) else []
    return {
        "equity": equity,
        "metrics": metrics,
        "walk": folded,
        "capture_hits": capture_hits,
        "capture_rate": None if not trades else capture_hits / len(trades),
        "unaffordable": unaffordable,
    }


def _pick(mask, turnover_row, open_row, exit_row):
    if turnover_row is None:
        return None
    tradable = mask & np.isfinite(open_row) & (open_row > 0) & np.isfinite(exit_row) & (exit_row > 0) & np.isfinite(turnover_row) & (turnover_row > 0)
    if not tradable.any():
        return None
    values = np.where(tradable, turnover_row, -1.0)
    if float(values.max()) <= 0:
        return None
    return int(np.argmax(values))


def _exit_row(open_, close, exit_name, index):
    if exit_name == "close":
        return close[index]
    return open_[index + 1]


def _marked(cash_amount, holding, close, index) -> float:
    if holding is None:
        return cash_amount
    price = close[index, holding["column"]]
    if not np.isfinite(price) or price <= 0:
        return cash_amount
    return cash_amount + holding["qty"] * float(price)


def _captured(close, high, low, prev, index, column) -> bool:
    return bool(gainer_day(close[index, column], high[index, column], low[index, column], prev[index, column]))


def _trade(identity, symbols, holding, day, index, result) -> ClosedTrade:
    return ClosedTrade(
        symbol=symbols[holding["column"]],
        qty=holding["qty"],
        entry_date=holding["entry"],
        exit_date=day,
        entry_price=result["buy_px"],
        exit_price=result["sell_px"],
        pnl=result["pnl"],
        costs=result["costs"],
        slippage=result["slippage"],
        event_type=identity,
        regime="",
        holding_sessions=index - holding["entry_index"],
    )


def _book_row(book) -> dict:
    metrics = book["metrics"]
    return {
        "trades": int(metrics.get("trades") or 0),
        "hit_rate": metrics.get("win_rate"),
        "profit_factor": metrics.get("profit_factor"),
        "avg_trade_pnl": metrics.get("avg_trade_pnl"),
        "capture_rate": book["capture_rate"],
        "unaffordable": book["unaffordable"],
        "net_return": metrics.get("net_return"),
    }


def _to_entry(flag: np.ndarray) -> np.ndarray:
    out = np.zeros(flag.shape, dtype=bool)
    out[1:] = np.asarray(flag[:-1], dtype=bool)
    return out


def _val_rows(sessions) -> np.ndarray:
    return np.array([VALIDATION_START <= day <= VALIDATION_END for day in sessions])


def _val_index(sessions) -> np.ndarray:
    rows = np.array([VALIDATION_START <= day <= VALIDATION_END for day in sessions])
    return rows[:, None]


def _validation(mask, sessions) -> np.ndarray:
    return mask & _val_index(sessions)


def _split(identity: str) -> tuple[str, str]:
    if identity.endswith("_next_open"):
        return identity[: -len("_next_open")], "next_open"
    if identity.endswith("_close"):
        return identity[: -len("_close")], "close"
    raise ValueError(identity)


def _stamp(value) -> datetime | None:
    text = str(value or "").strip()
    if len(text) < 19:
        return None
    try:
        return datetime.fromisoformat(text[:19])
    except ValueError:
        return None


def _plain(row: dict) -> str:
    state = "PASS" if row["pass"] else "FAIL"
    small = " Sample is too small for the 30-trade gate." if row["sample_too_small_for_gate"] else ""
    small_books = row["books"]
    book_500 = small_books["500"]
    book_25000 = small_books["25000"]
    return (
        f"{row['id']}: {state}. Trades {row['trades']}. Hit rate {_fmt(row['hit_rate'])}. "
        f"Profit factor {_fmt(row['profit_factor'])}. "
        f"Average trade at ₹10,00,000 ₹{_fmt(row['avg_trade_pnl'])}. "
        f"At ₹500, {book_500['trades']} trades, hit rate {_fmt(book_500['hit_rate'])}, "
        f"profit factor {_fmt(book_500['profit_factor'])}, average ₹{_fmt(book_500['avg_trade_pnl'])} "
        f"({book_500['unaffordable']} signals did not fit). "
        f"At ₹25,000, {book_25000['trades']} trades, hit rate {_fmt(book_25000['hit_rate'])}, "
        f"profit factor {_fmt(book_25000['profit_factor'])}, average ₹{_fmt(book_25000['avg_trade_pnl'])} "
        f"({book_25000['unaffordable']} signals did not fit). "
        f"Share of entries that closed 5–20% up {_fmt(row['capture_rate'])}. "
        f"Account net {_fmt(row['net_return'])}.{small}"
    )


def _enrich_plain(name, gainer_rate, baseline_rate, lift) -> str:
    return (
        f"{name}: share of 5–20% gainers {_fmt(gainer_rate)}, share of other liquid names {_fmt(baseline_rate)}, "
        f"ratio {_fmt(lift)}."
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


def _markdown(payload: dict) -> str:
    lines = [
        "# Pre-move gainers",
        "",
        "Paper only. NSE cash names through 2021-12-31. Nothing from 2022 was loaded. No order was sent.",
        "",
        f"Rules tried {payload['tried']}. Passed {payload['passed']}. Deflated Sharpe trials {payload['trials']}.",
        "",
        payload["note"],
        "",
        f"Panel {payload['first_session']} to {payload['last_session']}, {payload['sessions']} sessions, {payload['symbols']} names.",
        "",
        (
            f"Liquid 5–20% gainer rows: {payload['gainer_rows']}. "
            f"Of those, {payload['gap_share_of_gainers']['gapped_at_least_1pct']} opened at least 1% above the previous close "
            f"(share {_fmt(payload['gap_share_of_gainers']['share'])})."
        ),
        "",
        payload["index_event_coincidence"]["plain"],
        "",
        "Not scored:",
        "",
    ]
    for row in payload["blocked"]:
        lines.append(f"- {row['id']}: {row['plain']}")
    lines.extend(["", "How often the feature was already true on a gainer day:", ""])
    for row in payload["enrichment"]:
        lines.append(f"- {row['plain']}")
    lines.extend(["", "Gate, one name per day:", ""])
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
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    raise TypeError(type(value).__name__)


def load_premove_shadow(root=None) -> dict:
    """Enabled ids from the written gate. A missing file enables nothing."""
    path = (root or artifact_dir()) / "strategy_gate_premove.json"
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
    }


if __name__ == "__main__":
    run_premove()
