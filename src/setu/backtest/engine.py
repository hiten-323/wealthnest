from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

from setu.backtest.metrics import ClosedTrade, group_trades, slice_metrics, summarise, walk_forward
from setu.data.calendar import earliest_fill_date, session_open
from setu.quant.adjust import CorporateAction, apply_adjustments
from setu.quant.indicators import enrich, relative_strength, return_correlation
from setu.quant.regime import classify_regime
from setu.risk.engine import UNAFFORDABLE_REASONS, Book, Intent, PositionSnap, RiskLimits, authorise, validate_limits
from setu.strategy.costs import CostSchedule, execution_drag_rate, gross_two_r, round_trip_cost, trade_costs, variable_cost_rate
from setu.strategy.preservation import locked_stop, worst_adverse_gap
from setu.strategy.score import FeatureSet, ScoreInput, score_event
from setu.timeutil import as_ist


@dataclass
class BTEvent:
    symbol: str
    event_type: str
    published_at: datetime
    source_rank: str
    source_url: str
    fingerprint: str
    title: str = ""
    order_value_inr: float | None = None
    sufficient_source: bool = True
    social_only: bool = False
    subject_scope: str = "listed_company"


@dataclass
class SymbolMeta:
    symbol: str
    company_id: str
    sector: str
    name: str = ""


@dataclass
class _Pos:
    symbol: str
    qty: int
    entry: float
    stop: float
    entry_date: date
    entry_costs: float
    event_type: str
    regime: str
    initial_stop: float = 0.0
    sessions: int = 0
    slippage: float = 0.0


@dataclass
class _Exit:
    symbol: str
    reason: str


@dataclass
class BacktestResult:
    equity: pd.Series
    benchmark: pd.Series
    trades: list[ClosedTrade]
    signals: list[dict]
    rejections: list[dict]
    metrics: dict
    splits: dict
    walk_forward: list[dict]
    grouped: dict
    notes: list[str]
    fills: list[dict] = field(default_factory=list)


def run_backtest(
    bars: dict[str, pd.DataFrame],
    benchmark: pd.DataFrame,
    events: list[BTEvent],
    meta: dict[str, SymbolMeta],
    actions: dict[str, list[CorporateAction]] | None = None,
    sector_bars: dict[str, pd.DataFrame] | None = None,
    limits: RiskLimits | None = None,
    costs: CostSchedule | None = None,
    start: date | None = None,
    end: date | None = None,
    starting_equity: float = 500.0,
    veto_symbols: set[str] | None = None,
    members_on=None,
    financials=None,
    mode: str = "event",
    profit_lock: bool = False,
    allowed_event_types: set[str] | None = None,
    results_calendar: list | None = None,
) -> BacktestResult:
    """Fill at the open, using only information known before that open.

    Indicators are split/bonus adjusted with a point-in-time divisor: a future
    split does not change the raw fill price or the rupee ATR used for the stop.
    """
    limits = limits or RiskLimits()
    validate_limits(limits)
    costs = costs or CostSchedule()
    actions = actions or {}
    sector_bars = sector_bars or {}
    notes = [
        "Fills are simulated. Nothing in this report is a broker confirmation.",
        "Orders are filled at the next session open after the information is known. After-close filings cannot fill in the session that already ended.",
        "Split and bonus adjustments are point-in-time. Ordinary dividends are not adjusted.",
        (
            "Entries require a reconstructed 50-name point-in-time membership. Sessions that do not reconstruct are not traded."
            if members_on is not None
            else "No point-in-time membership filter was supplied on this run."
        ),
        (
            "Financial figures are used only after their publication timestamp."
            if financials is not None
            else "Point-in-time financial statements were not supplied. The financial component stays at a neutral 50."
        ),
        f"Starting equity is {starting_equity:.2f} rupees. The next session deploys the previous close: cash plus open marks, after realised profit and costs.",
        "Quantity is a whole number of shares. A name that cannot support one share under the cash, notional, or per-share risk cap is skipped.",
        "A sized trade is skipped when its round-trip cost, including the flat DP debit, is at least the 2R gross target.",
        "A stop that gaps through fills at the open, not at the stop. Sizing uses the worse of the stop distance and the prior 60-session down gap.",
        "Profit-locking stops are on." if profit_lock else "Profit-locking stops are off on this run.",
        f"Run mode is {mode}.",
        "A daily stop assumes a fill at the stop when the low trades through it and the open does not. The intrabar path is unknown.",
        "Sharpe and Sortino use a zero cash rate and are undefined when returns have zero variance.",
    ]
    raw = {symbol: enrich(_normalise(frame)) for symbol, frame in bars.items() if frame is not None and not frame.empty}
    adjusted = {
        symbol: enrich(apply_adjustments(_normalise(frame), actions.get(symbol, [])))
        for symbol, frame in bars.items()
        if symbol in raw
    }
    bench = enrich(_normalise(benchmark))
    if bench.empty:
        raise ValueError("benchmark series is empty")
    sessions = [day for day in list(bench.index) if (start is None or day >= start) and (end is None or day <= end)]
    rs_cache = {symbol: relative_strength(frame, bench) for symbol, frame in adjusted.items()}
    sector_rs: dict[str, pd.Series] = {}
    for symbol, info in meta.items():
        sector_frame = sector_bars.get(info.sector)
        if sector_frame is not None and symbol in adjusted:
            sector_rs[symbol] = relative_strength(adjusted[symbol], enrich(_normalise(sector_frame)))

    cash = starting_equity
    peak = starting_equity
    week_equity = starting_equity
    month_equity = starting_equity
    positions: dict[str, _Pos] = {}
    exits: list[_Exit] = []
    used: set[str] = set()
    equity_points: list[tuple[date, float]] = []
    bench_points: list[tuple[date, float]] = []
    signals: list[dict] = []
    rejections: list[dict] = []
    fills: list[dict] = []
    closed: list[ClosedTrade] = []
    exposure_samples: list[float] = []
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    ordered_events = sorted(events, key=lambda item: as_ist(item.published_at))

    for today in sessions:
        previous = _previous(bench.index, today)
        if previous is None:
            continue
        day_start = equity_points[-1][1] if equity_points else starting_equity
        mark_prev = _mark(cash, positions, raw, previous)
        if equity_points:
            prev_day = equity_points[-1][0]
            if today.isocalendar()[:2] != prev_day.isocalendar()[:2]:
                week_equity = mark_prev
            if (today.year, today.month) != (prev_day.year, prev_day.month):
                month_equity = mark_prev

        still_open: list[_Exit] = []
        for exit_order in exits:
            pos = positions.get(exit_order.symbol)
            if pos is None:
                continue
            report = _sell_at_open(pos, today, raw, cash, costs, exit_order.reason, closed)
            if report["status"] != "filled":
                still_open.append(exit_order)
                rejections.append(report)
                continue
            cash = report["cash"]
            positions.pop(exit_order.symbol, None)
            _accumulate(report, fills)
            total_costs, total_slippage, total_notional = _add_totals(report, total_costs, total_slippage, total_notional)
        exits = still_open

        regime = _regime_at(bench, previous)
        book = _book(mark_prev, cash, peak, day_start, week_equity, month_equity, positions, raw, previous, meta)
        visible = [
            event
            for event in ordered_events
            if event.fingerprint not in used
            and as_ist(event.published_at) <= session_open(today)
            and earliest_fill_date(event.published_at) <= today
        ]
        for event in visible:
            used.add(event.fingerprint)
            outcome = _consider_entry(
                event, previous, today, raw, adjusted, rs_cache, sector_rs, regime, book, meta,
                limits, costs, cash, positions, closed, veto_symbols,
            )
            signals.append(outcome["signal"])
            if outcome["fill"] is None:
                rejections.append(outcome["rejection"])
                continue
            cash = outcome["fill"]["cash"]
            book = outcome["book"]
            _accumulate(outcome["fill"], fills)
            total_costs, total_slippage, total_notional = _add_totals(outcome["fill"], total_costs, total_slippage, total_notional)

        for symbol, pos in list(positions.items()):
            bar = _row(raw, symbol, today)
            if bar is None:
                continue
            if float(bar["low"]) > pos.stop:
                continue
            gapped = float(bar["open"]) <= pos.stop
            raw_exit = float(bar["open"]) if gapped else pos.stop
            report = _account_sell(pos, today, raw_exit, cash, costs, "stop_gap" if gapped else "stop", closed)
            cash = report["cash"]
            positions.pop(symbol, None)
            _accumulate(report, fills)
            total_costs, total_slippage, total_notional = _add_totals(report, total_costs, total_slippage, total_notional)

        mark = _mark(cash, positions, raw, today)
        peak = max(peak, mark)
        exposure_samples.append(0.0 if mark <= 0 else (mark - cash) / mark)
        equity_points.append((today, mark))
        bench_points.append((today, float(bench.loc[today, "close"])))

        for symbol, pos in positions.items():
            bar = _row(raw, symbol, today)
            adj = _row(adjusted, symbol, today)
            if bar is None or adj is None:
                continue
            pos.sessions += 1
            atr = _scaled(adj, "atr14")
            trailed = None
            if atr is not None and atr > 0:
                trailed = float(bar["close"]) - limits.atr_stop_mult * atr
            if profit_lock:
                pos.stop = locked_stop(pos.entry, pos.initial_stop or pos.stop, float(bar["close"]), pos.stop, trailed)
            elif trailed is not None and trailed > pos.stop:
                pos.stop = trailed
            dma50 = _scaled(adj, "dma50")
            trend_break = dma50 is not None and float(bar["close"]) < dma50
            if trend_break or pos.sessions >= limits.max_hold_sessions:
                exits.append(_Exit(symbol, "trend_break" if trend_break else "time_stop"))

    equity = pd.Series({day: value for day, value in equity_points}, dtype="float64")
    bench_series = pd.Series({day: value for day, value in bench_points}, dtype="float64")
    exposure = float(sum(exposure_samples) / len(exposure_samples)) if exposure_samples else 0.0
    metrics = summarise(equity, bench_series, closed, total_notional, total_costs, total_slippage, exposure)
    metrics.update(_capital_metrics(starting_equity, equity, total_costs, signals, rejections))
    return BacktestResult(
        equity=equity,
        benchmark=bench_series,
        trades=closed,
        signals=signals,
        rejections=rejections,
        metrics=metrics,
        splits=slice_metrics(equity, bench_series, closed),
        walk_forward=walk_forward(equity, bench_series, closed),
        grouped=group_trades(closed),
        notes=notes,
        fills=fills,
    )


def _consider_entry(event, previous, today, raw, adjusted, rs_cache, sector_rs, regime, book, meta, limits, costs, cash, positions, closed, veto_symbols):
    info = meta.get(event.symbol)
    raw_bar = _row(raw, event.symbol, previous)
    adj_bar = _row(adjusted, event.symbol, previous)
    base_signal = {
        "date": str(today),
        "feature_date": str(previous),
        "symbol": event.symbol,
        "event_type": event.event_type,
        "source_url": event.source_url,
        "fingerprint": event.fingerprint,
    }
    if info is None or raw_bar is None or adj_bar is None:
        return {
            "signal": {**base_signal, "state": "DATA_REVIEW_REQUIRED", "score": 0, "reasons": ["missing_history"]},
            "fill": None,
            "rejection": {"date": str(today), "symbol": event.symbol, "state": "DATA_REVIEW_REQUIRED", "reasons": ["missing_history"]},
            "book": book,
        }
    close = float(raw_bar["close"])
    one_share_cost = round_trip_cost(close, "NSE", costs)
    features = _features(raw_bar, adj_bar, rs_cache.get(event.symbol), sector_rs.get(event.symbol), previous)
    scored = score_event(
        ScoreInput(
            event_type=event.event_type,
            source_rank=event.source_rank,
            sufficient_source=event.sufficient_source,
            social_only=event.social_only,
            materiality_ratio=None,
            features=features,
            regime=regime,
            stale=False,
            restricted=False,
            entry_cost_rate=variable_cost_rate("BUY", "NSE", costs),
            exit_cost_rate=variable_cost_rate("SELL", "NSE", costs),
            drag_rate=execution_drag_rate(costs),
        )
    )
    state = scored.state
    reasons = list(scored.reasons)
    if veto_symbols and event.symbol in veto_symbols and state == "BUY_CANDIDATE":
        state = "NO_TRADE"
        reasons.append("ai_research_veto")
    signal = {
        **base_signal,
        "state": state,
        "score": scored.score,
        "reasons": reasons,
        "deployable_equity": book.equity,
        "one_share_round_trip_inr": one_share_cost,
        "one_share_round_trip_pct_of_equity": None if book.equity <= 0 else one_share_cost / book.equity,
    }
    if state != "BUY_CANDIDATE" or scored.stop is None or scored.estimated_entry is None:
        return {"signal": signal, "fill": None, "rejection": {**signal, "state": state}, "book": book}
    corr = _corr(event.symbol, positions, raw, previous)
    decision = authorise(
        Intent(
            symbol=event.symbol,
            company_id=info.company_id,
            sector=info.sector,
            side="BUY",
            is_entry=True,
            instrument_type="EQ",
            entry=scored.estimated_entry,
            stop=scored.stop,
            adtv_inr=float(features.adtv20 or 0),
            correlation_to_book=corr,
            adverse_gap=worst_adverse_gap(raw.get(event.symbol), previous),
        ),
        book,
        limits,
        buy_variable_rate=variable_cost_rate("BUY", "NSE", costs),
        fixed_buy_cost=costs.brokerage_flat_inr,
    )
    if not decision.authorised:
        return {
            "signal": signal,
            "fill": None,
            "rejection": {**signal, "state": "RISK_REJECT", "reasons": decision.reasons},
            "book": book,
        }
    gross = gross_two_r(scored.estimated_entry, scored.stop, decision.quantity)
    trade_cost = round_trip_cost(scored.estimated_entry * decision.quantity, "NSE", costs)
    if gross <= trade_cost:
        return {
            "signal": signal,
            "fill": None,
            "rejection": {
                **signal,
                "state": "RISK_REJECT",
                "reasons": ["fixed_costs_exceed_gross"],
                "round_trip_cost_inr": trade_cost,
                "gross_two_r_inr": gross,
            },
            "book": book,
        }
    report = _buy_at_open(
        event, info, decision.quantity, scored.stop, float(raw_bar["close"]), today, raw, cash, costs, limits, positions, regime
    )
    if report["status"] != "filled":
        return {"signal": signal, "fill": None, "rejection": report, "book": book}
    book = _reserve(book, info, report["qty"], scored.estimated_entry)
    return {"signal": signal, "fill": report, "rejection": None, "book": book}


def _buy_at_open(event, info, qty, stop, signal_close, today, raw, cash, costs, limits, positions, regime: str) -> dict:
    bar = _row(raw, event.symbol, today)
    prev = _previous(raw[event.symbol].index, today)
    if bar is None or prev is None:
        return {"status": "rejected", "reason": "missing_open", "symbol": event.symbol, "date": str(today)}
    previous_close = float(raw[event.symbol].loc[prev, "close"])
    open_ = float(bar["open"])
    if previous_close > 0 and abs(open_ / previous_close - 1) > 0.20:
        return {"status": "rejected", "reason": "circuit_limit", "symbol": event.symbol, "date": str(today)}
    if open_ > signal_close * (1 + limits.max_chase_pct):
        return {"status": "rejected", "reason": "chase_limit", "symbol": event.symbol, "date": str(today)}
    if open_ <= stop:
        return {"status": "rejected", "reason": "opened_through_stop", "symbol": event.symbol, "date": str(today)}
    prev_volume = float(raw[event.symbol].loc[prev, "volume"])
    room = int(prev_volume * limits.max_order_pct_of_adtv if False else prev_volume * 0.10)
    qty = min(qty, room)
    per_share = open_ * (1 + execution_drag_rate(costs)) - stop
    if per_share <= 0:
        return {"status": "rejected", "reason": "non_positive_risk", "symbol": event.symbol, "date": str(today)}
    budget = _mark(cash, positions, raw, prev) * limits.equity_risk_pct
    qty = min(qty, int(budget // per_share))
    if qty < 1:
        return {"status": "rejected", "reason": "participation_or_risk_cap", "symbol": event.symbol, "date": str(today)}
    price = open_ * (1 + execution_drag_rate(costs))
    breakdown = trade_costs("BUY", price * qty, "NSE", costs)
    if price * qty + breakdown.total > cash + 1e-6:
        return {"status": "rejected", "reason": "insufficient_cash", "symbol": event.symbol, "date": str(today)}
    cash -= price * qty + breakdown.total
    positions[event.symbol] = _Pos(
        symbol=event.symbol,
        qty=qty,
        entry=price,
        stop=stop,
        entry_date=today,
        entry_costs=breakdown.total,
        event_type=event.event_type,
        regime=regime,
        initial_stop=stop,
        slippage=abs(price - open_) * qty,
    )
    return {
        "status": "filled",
        "symbol": event.symbol,
        "side": "BUY",
        "date": str(today),
        "qty": qty,
        "price": price,
        "costs": breakdown.total,
        "slippage": abs(price - open_) * qty,
        "notional": price * qty,
        "cash": cash,
        "event_type": event.event_type,
        "simulated": True,
        "broker_confirmed": False,
    }


def _sell_at_open(pos: _Pos, today, raw, cash, costs, reason, closed) -> dict:
    bar = _row(raw, pos.symbol, today)
    if bar is None:
        return {"status": "rejected", "reason": "missing_open", "symbol": pos.symbol, "date": str(today)}
    return _account_sell(pos, today, float(bar["open"]), cash, costs, reason, closed)


def _account_sell(pos: _Pos, today, raw_price, cash, costs, reason, closed) -> dict:
    price = raw_price * (1 - execution_drag_rate(costs))
    qty = pos.qty
    breakdown = trade_costs("SELL", price * qty, "NSE", costs)
    cash += price * qty - breakdown.total
    pnl = (price - pos.entry) * qty - breakdown.total - pos.entry_costs
    slip = abs(price - raw_price) * qty
    closed.append(
        ClosedTrade(
            symbol=pos.symbol,
            qty=qty,
            entry_date=pos.entry_date,
            exit_date=today,
            entry_price=pos.entry,
            exit_price=price,
            pnl=pnl,
            costs=pos.entry_costs + breakdown.total,
            slippage=slip + pos.slippage,
            event_type=pos.event_type,
            regime=pos.regime,
            holding_sessions=pos.sessions,
        )
    )
    return {
        "status": "filled",
        "symbol": pos.symbol,
        "side": "SELL",
        "date": str(today),
        "qty": qty,
        "price": price,
        "costs": breakdown.total,
        "slippage": slip,
        "notional": price * qty,
        "cash": cash,
        "pnl": pnl,
        "reason": reason,
        "event_type": pos.event_type,
        "simulated": True,
        "broker_confirmed": False,
    }


def _features(raw_bar, adj_bar, rs, sector, day) -> FeatureSet:
    def dim(column):
        if column not in adj_bar.index and column not in getattr(adj_bar, "index", []):
            value = adj_bar[column] if column in adj_bar else float("nan")
        else:
            value = adj_bar[column]
        if value != value:
            return None
        return float(value)

    def series_at(series):
        if series is None or day not in series.index:
            return None
        value = series.loc[day]
        if value != value:
            return None
        return float(value)

    return FeatureSet(
        close=float(raw_bar["close"]),
        dma20=_scaled(adj_bar, "dma20"),
        dma50=_scaled(adj_bar, "dma50"),
        dma200=_scaled(adj_bar, "dma200"),
        atr14=_scaled(adj_bar, "atr14"),
        slope60=dim("slope60"),
        ret20=dim("ret20"),
        ret60=dim("ret60"),
        ret120=dim("ret120"),
        rs_nifty60=series_at(rs),
        rs_sector60=series_at(sector),
        rel_volume20=dim("rel_volume20"),
        abnormal_traded_value=dim("abnormal_traded_value"),
        adtv20=float(raw_bar["adtv20"]) if raw_bar["adtv20"] == raw_bar["adtv20"] else None,
        hv20=dim("hv20"),
        gap_frequency60=dim("gap_frequency60"),
    )


def _scaled(adj_bar, column: str) -> float | None:
    value = adj_bar[column]
    divisor = adj_bar["adj_divisor"] if "adj_divisor" in adj_bar else 1.0
    if value != value or divisor != divisor:
        return None
    return float(value) * float(divisor)


def _regime_at(bench: pd.DataFrame, day: date) -> str:
    row = bench.loc[day]

    def val(col):
        value = row[col] if col in row else float("nan")
        return float(value) if value == value else float("nan")

    return classify_regime(val("close"), val("dma200"), val("slope60"), val("ret60"), val("hv20"))


def _book(equity, cash, peak, day_start, week_start, month_start, positions, raw, day, meta) -> Book:
    snaps = []
    for symbol, pos in positions.items():
        bar = _row(raw, symbol, day)
        price = float(bar["close"]) if bar is not None else pos.entry
        info = meta[symbol]
        snaps.append(PositionSnap(symbol, info.company_id, info.sector, pos.qty, price))
    return Book(
        equity=equity,
        cash=cash,
        peak_equity=peak,
        day_start_equity=day_start,
        week_start_equity=week_start,
        month_start_equity=month_start,
        positions=snaps,
    )


def _reserve(book: Book, info: SymbolMeta, qty: int, price: float) -> Book:
    book.pending_entry_notional += qty * price
    book.pending_entry_symbols.append(info.symbol)
    book.pending_entry_companies.append(info.company_id)
    book.pending_entry_sectors[info.sector] = book.pending_entry_sectors.get(info.sector, 0.0) + qty * price
    book.trades_today += 1
    book.turnover_today += qty * price
    book.cash = max(0.0, book.cash - qty * price)
    return book


def _corr(symbol, positions, raw, day) -> float | None:
    if not positions:
        return None
    values = []
    left = raw[symbol]["close"]
    for other in positions:
        if other not in raw:
            return None
        value = return_correlation(left.loc[:day], raw[other]["close"].loc[:day])
        if value is None:
            return None
        values.append(value)
    return max(values)


def _mark(cash, positions, raw, day) -> float:
    total = cash
    for symbol, pos in positions.items():
        bar = _row(raw, symbol, day)
        total += pos.qty * (float(bar["close"]) if bar is not None else pos.entry)
    return total


def _row(frames, symbol, day):
    frame = frames.get(symbol)
    if frame is None or day not in frame.index:
        return None
    return frame.loc[day]


def _previous(index, day):
    prior = [item for item in index if item < day]
    return prior[-1] if prior else None


def _normalise(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out.index = [_as_date(ts) for ts in out.index]
    out = out[~pd.Index(out.index).duplicated(keep="last")]
    return out.sort_index()


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if type(value) is date:
        return value
    if hasattr(value, "date"):
        return value.date()
    return value


def _accumulate(report: dict, fills: list[dict]) -> None:
    fills.append(report)


def _add_totals(report, costs, slippage, notional):
    return costs + float(report.get("costs") or 0), slippage + float(report.get("slippage") or 0), notional + float(report.get("notional") or 0)


def _capital_metrics(starting_equity: float, equity: pd.Series, total_costs: float, signals: list[dict], rejections: list[dict]) -> dict:
    unaffordable = 0
    reason_counts: dict[str, int] = {}
    for row in rejections:
        reasons = [reason for reason in (row.get("reasons") or [row.get("reason")]) if reason]
        if any(reason in UNAFFORDABLE_REASONS for reason in reasons):
            unaffordable += 1
        for reason in reasons:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    one_share = [float(row["one_share_round_trip_inr"]) for row in signals if row.get("one_share_round_trip_inr") is not None]
    one_share_pct = [
        float(row["one_share_round_trip_pct_of_equity"])
        for row in signals
        if row.get("one_share_round_trip_pct_of_equity") is not None
    ]
    average = float(equity.mean()) if len(equity) else None
    return {
        "starting_equity": starting_equity,
        "cost_drag_pct_of_start": None if starting_equity <= 0 else total_costs / starting_equity,
        "cost_drag_pct_of_average_equity": None if not average else total_costs / average,
        "unaffordable_signals": unaffordable,
        "rejection_reasons": reason_counts,
        "median_one_share_round_trip_inr": None if not one_share else float(pd.Series(one_share).median()),
        "median_one_share_round_trip_pct_of_equity": None if not one_share_pct else float(pd.Series(one_share_pct).median()),
    }
