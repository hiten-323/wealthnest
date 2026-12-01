"""One preservation book shared by every pre-registered candidate.

`entries[symbol]` lists sessions whose open may be bought. The caller may include
a date only when the reason was known before that open. This module does not
invent a signal and it does not choose among candidates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from setu.backtest.metrics import ClosedTrade, summarise
from setu.quant.indicators import enrich, return_correlation
from setu.quant.regime import classify_regime
from setu.risk.engine import Book, Intent, PositionSnap, RiskLimits, authorise, preservation_limits
from setu.strategy.costs import CostSchedule, execution_drag_rate, round_trip_cost, trade_costs, variable_cost_rate
from setu.strategy.preservation import CASH_REGIMES, locked_stop, worst_adverse_gap


@dataclass
class _Pos:
    symbol: str
    qty: int
    entry: float
    stop: float
    initial_stop: float
    entry_date: date
    entry_costs: float
    slippage: float
    regime: str
    sessions: int = 0
    partial_done: bool = False


@dataclass
class BookRun:
    equity: pd.Series
    benchmark: pd.Series
    trades: list[ClosedTrade]
    metrics: dict
    skips: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def run_signal_book(
    bars: dict[str, pd.DataFrame],
    benchmark: pd.DataFrame,
    entries: dict[str, set[date]],
    cash_yield: pd.Series | None,
    start: date,
    end: date,
    starting_equity: float,
    limits: RiskLimits | None = None,
    costs: CostSchedule | None = None,
    strategy_id: str = "candidate",
    reward_r: float = 2.0,
    min_edge_multiple: float = 1.0,
    partial_at_r: float | None = None,
    trail: bool = True,
    ratchet: bool = True,
) -> BookRun:
    """Fill at the open. Idle cash earns the previous session's liquid-fund return.

    The default arguments reproduce the original preservation book: a 2R cost gate,
    an ATR trail, the profit ratchet, and no partial sale.
    """
    limits = limits or preservation_limits()
    costs = costs or CostSchedule()
    raw = {symbol: _prepare(frame) for symbol, frame in bars.items() if frame is not None and not getattr(frame, "empty", True)}
    bench = _prepare(benchmark)
    sessions = [day for day in list(bench.index) if start <= day <= end]
    notes = [
        "Fills are simulated.",
        f"Features used for a fill are from the previous session. The stop is {limits.atr_stop_mult:g} previous ATRs under the previous close.",
        "A stop that gaps through fills at the open. Sizing uses the worse of that stop distance and the prior 60-session down gap.",
        "Idle cash is credited on a session when that session is an ex-date in the liquid-fund return series. The dividend is known that morning. A session with no observation earns nothing and is not imputed.",
        f"Exits are scheduled at the close and filled at the next open: {limits.max_hold_sessions} sessions, a close under the 50-day average, or a weak_down or high_vol regime.",
        f"A new entry is skipped unless {reward_r:g}R clears {min_edge_multiple:g} times the round-trip cost.",
        f"Candidate id {strategy_id}.",
    ]
    empty = pd.Series(dtype="float64")
    if len(sessions) < 2:
        return BookRun(empty, empty, [], summarise(empty, empty, [], 0.0, 0.0, 0.0, 0.0), {}, notes)

    cash = float(starting_equity)
    peak = cash
    week_equity = cash
    month_equity = cash
    positions: dict[str, _Pos] = {}
    pending: dict[str, str] = {}
    closed: list[ClosedTrade] = []
    equity_points: list[tuple[date, float]] = []
    bench_points: list[tuple[date, float]] = []
    skips: dict[str, int] = {}
    total_costs = 0.0
    total_slippage = 0.0
    total_notional = 0.0
    exposure_samples: list[float] = []
    drag = execution_drag_rate(costs)
    buy_rate = variable_cost_rate("BUY", "NSE", costs)
    yields = None if cash_yield is None else cash_yield.dropna()
    previous_of = _previous_map(bench.index)
    due: dict[date, list[str]] = {}
    for symbol, days in entries.items():
        for day in days:
            due.setdefault(day, []).append(symbol)
    for names in due.values():
        names.sort()

    for today in sessions:
        previous = previous_of.get(today)
        if previous is None:
            continue
        if equity_points:
            prev_day, prev_equity = equity_points[-1]
            if today.isocalendar()[:2] != prev_day.isocalendar()[:2]:
                week_equity = prev_equity
            if (today.year, today.month) != (prev_day.year, prev_day.month):
                month_equity = prev_equity
        if yields is not None and today in yields.index:
            rate = float(yields.loc[today])
            if rate == rate:
                cash *= 1.0 + rate

        for symbol in list(pending):
            pos = positions.get(symbol)
            bar = _row(raw, symbol, today)
            if pos is None or bar is None:
                continue
            cash, costs_paid, slip, notional = _sell(pos, today, float(bar["open"]), cash, costs, drag, pending[symbol], closed)
            total_costs += costs_paid
            total_slippage += slip
            total_notional += notional
            positions.pop(symbol, None)
            pending.pop(symbol, None)

        for symbol, pos in list(positions.items()):
            bar = _row(raw, symbol, today)
            if bar is None or symbol in pending:
                continue
            if partial_at_r is not None and not pos.partial_done and pos.qty >= 2:
                risk = pos.entry - pos.initial_stop
                target = pos.entry + partial_at_r * risk
                # If the bar trades through the stop, the stop is assumed to come first.
                if risk > 0 and float(bar["low"]) > pos.stop and float(bar["high"]) >= target:
                    raw_exit = float(bar["open"]) if float(bar["open"]) >= target else target
                    sold = pos.qty // 2
                    cash, costs_paid, slip, notional = _sell_portion(
                        pos, sold, today, raw_exit, cash, costs, drag, "partial_2r", closed
                    )
                    total_costs += costs_paid
                    total_slippage += slip
                    total_notional += notional
                    pos.partial_done = True
            if float(bar["low"]) > pos.stop:
                continue
            gapped = float(bar["open"]) <= pos.stop
            raw_exit = float(bar["open"]) if gapped else pos.stop
            cash, costs_paid, slip, notional = _sell(
                pos, today, raw_exit, cash, costs, drag, "stop_gap" if gapped else "stop", closed
            )
            total_costs += costs_paid
            total_slippage += slip
            total_notional += notional
            positions.pop(symbol, None)

        regime = _regime(bench, previous)
        day_start = _mark(cash, positions, raw, previous)
        mark_prev = day_start
        for symbol in due.get(today, ()):
            if symbol in positions:
                _skip(skips, "already_held")
                continue
            blocked = _book_block(mark_prev, peak, day_start, week_equity, month_equity, positions, limits)
            if blocked:
                for reason in blocked:
                    _skip(skips, reason)
                continue
            report = _buy(
                symbol, today, previous, raw, cash, positions, mark_prev, peak, week_equity, month_equity,
                limits, costs, drag, buy_rate, regime, skips, day_start, reward_r, min_edge_multiple,
            )
            if report is None:
                continue
            cash = report["cash"]
            total_costs += report["costs"]
            total_slippage += report["slippage"]
            total_notional += report["notional"]
            mark_prev = _mark(cash, positions, raw, previous)

        mark = _mark(cash, positions, raw, today)
        peak = max(peak, mark)
        exposure_samples.append(0.0 if mark <= 0 else (mark - cash) / mark)
        equity_points.append((today, mark))
        bench_points.append((today, float(bench.loc[today, "close"])))

        for symbol, pos in positions.items():
            bar = _row(raw, symbol, today)
            if bar is None:
                continue
            pos.sessions += 1
            atr = _num(bar, "atr14")
            trailed = None
            if trail and atr is not None:
                trailed = float(bar["close"]) - limits.atr_stop_mult * atr
            if ratchet:
                pos.stop = locked_stop(
                    pos.entry,
                    pos.initial_stop,
                    float(bar["close"]),
                    pos.stop,
                    trailed if trail else None,
                )
            elif trail and trailed is not None and trailed == trailed:
                pos.stop = max(pos.stop, trailed)
            dma50 = _num(bar, "dma50")
            if regime in CASH_REGIMES:
                pending[symbol] = "regime_exit"
            elif dma50 is not None and float(bar["close"]) < dma50:
                pending[symbol] = "trend_break"
            elif pos.sessions >= limits.max_hold_sessions:
                pending[symbol] = "time_stop"

    equity = pd.Series({day: value for day, value in equity_points}, dtype="float64")
    bench_series = pd.Series({day: value for day, value in bench_points}, dtype="float64")
    exposure = float(sum(exposure_samples) / len(exposure_samples)) if exposure_samples else 0.0
    metrics = summarise(equity, bench_series, closed, total_notional, total_costs, total_slippage, exposure)
    if closed:
        metrics["avg_trade_pnl"] = float(sum(trade.pnl for trade in closed) / len(closed))
    else:
        metrics["avg_trade_pnl"] = None
    metrics["starting_equity"] = starting_equity
    return BookRun(equity, bench_series, closed, metrics, skips, notes)


def _buy(symbol, today, previous, raw, cash, positions, equity, peak, week_equity, month_equity, limits, costs, drag, buy_rate, regime, skips, day_start, reward_r=2.0, min_edge_multiple=1.0):
    bar = _row(raw, symbol, today)
    prev = _row(raw, symbol, previous)
    if bar is None or prev is None:
        _skip(skips, "missing_bar")
        return None
    prev_close = float(prev["close"])
    atr = _num(prev, "atr14")
    adtv = _num(prev, "adtv20") or 0.0
    if prev_close <= 0 or atr is None or atr <= 0:
        _skip(skips, "missing_feature")
        return None
    open_ = float(bar["open"])
    if prev_close > 0 and abs(open_ / prev_close - 1) > 0.20:
        _skip(skips, "circuit_limit")
        return None
    if open_ > prev_close * (1 + limits.max_chase_pct):
        _skip(skips, "chase_limit")
        return None
    stop = prev_close - limits.atr_stop_mult * atr
    entry = prev_close * (1 + drag)
    if stop <= 0 or open_ <= stop or entry <= stop:
        _skip(skips, "opened_through_stop")
        return None
    # One share that cannot fit in cash or the order-notional cap cannot be authorised.
    # Skipping the gap and correlation work does not change the fill.
    if entry > cash:
        _skip(skips, "unaffordable_share_price")
        return None
    if entry > equity * limits.max_order_notional_pct:
        _skip(skips, "one_share_exceeds_notional_cap")
        return None
    gap = worst_adverse_gap(raw[symbol], previous)
    corr = _corr(symbol, positions, raw, previous)
    decision = authorise(
        Intent(
            symbol=symbol,
            company_id=symbol,
            sector="unknown",
            side="BUY",
            is_entry=True,
            instrument_type="EQ",
            entry=entry,
            stop=stop,
            adtv_inr=adtv,
            correlation_to_book=corr,
            adverse_gap=gap,
        ),
        _book(equity, cash, peak, day_start, week_equity, month_equity, positions, raw, previous),
        limits,
        buy_variable_rate=buy_rate,
        fixed_buy_cost=costs.brokerage_flat_inr,
    )
    if not decision.authorised:
        for reason in decision.reasons:
            _skip(skips, reason)
        return None
    gross = (entry - stop) * reward_r * decision.quantity if decision.quantity >= 1 and entry > stop else 0.0
    trade_cost = round_trip_cost(entry * decision.quantity, "NSE", costs)
    if gross <= min_edge_multiple * trade_cost:
        _skip(skips, "fixed_costs_exceed_gross")
        return None
    fill = open_ * (1 + drag)
    per_share = fill - stop
    if per_share <= 0:
        _skip(skips, "non_positive_risk")
        return None
    qty = min(decision.quantity, int((equity * limits.equity_risk_pct) // per_share))
    if qty < 1:
        _skip(skips, "quantity_rounded_to_zero")
        return None
    breakdown = trade_costs("BUY", fill * qty, "NSE", costs)
    if fill * qty + breakdown.total > cash + 1e-6:
        _skip(skips, "insufficient_cash")
        return None
    cash -= fill * qty + breakdown.total
    positions[symbol] = _Pos(
        symbol=symbol,
        qty=qty,
        entry=fill,
        stop=stop,
        initial_stop=stop,
        entry_date=today,
        entry_costs=breakdown.total,
        slippage=abs(fill - open_) * qty,
        regime=regime,
    )
    return {"cash": cash, "costs": breakdown.total, "slippage": abs(fill - open_) * qty, "notional": fill * qty}


def _sell_portion(pos: _Pos, qty: int, today, raw_price, cash, costs, drag, reason, closed):
    """Sell `qty` shares and leave the rest open. Entry costs are split by quantity."""
    price = raw_price * (1 - drag)
    breakdown = trade_costs("SELL", price * qty, "NSE", costs)
    cash += price * qty - breakdown.total
    share = qty / pos.qty
    entry_costs = pos.entry_costs * share
    entry_slip = pos.slippage * share
    pnl = (price - pos.entry) * qty - breakdown.total - entry_costs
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
            costs=entry_costs + breakdown.total,
            slippage=slip + entry_slip,
            event_type=reason,
            regime=pos.regime,
            holding_sessions=pos.sessions,
        )
    )
    pos.qty -= qty
    pos.entry_costs -= entry_costs
    pos.slippage -= entry_slip
    return cash, breakdown.total, slip, price * qty


def _sell(pos: _Pos, today, raw_price, cash, costs, drag, reason, closed):
    price = raw_price * (1 - drag)
    breakdown = trade_costs("SELL", price * pos.qty, "NSE", costs)
    cash += price * pos.qty - breakdown.total
    pnl = (price - pos.entry) * pos.qty - breakdown.total - pos.entry_costs
    slip = abs(price - raw_price) * pos.qty
    closed.append(
        ClosedTrade(
            symbol=pos.symbol,
            qty=pos.qty,
            entry_date=pos.entry_date,
            exit_date=today,
            entry_price=pos.entry,
            exit_price=price,
            pnl=pnl,
            costs=pos.entry_costs + breakdown.total,
            slippage=slip + pos.slippage,
            event_type=reason,
            regime=pos.regime,
            holding_sessions=pos.sessions,
        )
    )
    return cash, breakdown.total, slip, price * pos.qty


def _book(equity, cash, peak, day_start, week_equity, month_equity, positions, raw, day) -> Book:
    snaps = []
    for symbol, pos in positions.items():
        bar = _row(raw, symbol, day)
        price = float(bar["close"]) if bar is not None else pos.entry
        snaps.append(PositionSnap(symbol, symbol, "unknown", pos.qty, price))
    return Book(
        equity=equity,
        cash=cash,
        peak_equity=peak,
        day_start_equity=day_start,
        week_start_equity=week_equity,
        month_start_equity=month_equity,
        positions=snaps,
    )


def _corr(symbol, positions, raw, day):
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


def _regime(bench, day) -> str:
    row = bench.loc[day]

    def val(column):
        if column not in row.index:
            return float("nan")
        value = row[column]
        return float(value) if value == value else float("nan")

    return classify_regime(val("close"), val("dma200"), val("slope60"), val("ret60"), val("hv20"))


def _row(frames, symbol, day):
    frame = frames.get(symbol)
    if frame is None or day not in frame.index:
        return None
    return frame.loc[day]


def _previous_map(index) -> dict:
    days = list(index)
    return {day: days[i - 1] for i, day in enumerate(days) if i}


def _book_block(equity, peak, day_start, week_equity, month_equity, positions, limits) -> list[str]:
    """Book-level entry blocks. These do not depend on the symbol, so the fill is unchanged."""
    reasons: list[str] = []
    if day_start > 0 and (equity - day_start) / day_start <= -limits.max_daily_loss_pct:
        reasons.append("daily_loss_limit")
    if week_equity > 0 and (equity - week_equity) / week_equity <= -limits.max_weekly_loss_pct:
        reasons.append("weekly_loss_limit")
    if month_equity > 0 and (equity - month_equity) / month_equity <= -limits.max_monthly_loss_pct:
        reasons.append("monthly_loss_limit")
    if peak > 0 and (peak - equity) / peak >= limits.max_drawdown_pct:
        reasons.append("drawdown_limit")
    if len(positions) >= limits.max_open_positions:
        reasons.append("max_open_positions")
    return reasons


def _prepare(frame: pd.DataFrame) -> pd.DataFrame:
    needed = {"open", "high", "low", "close", "dma50", "dma200", "atr14", "slope60", "adtv20", "hv20", "ret60"}
    base = frame if needed.issubset(frame.columns) else enrich(frame)
    index = base.index
    if len(index) and isinstance(index[0], date) and not hasattr(index[0], "hour") and index.is_monotonic_increasing and not index.has_duplicates:
        return base
    return _dates(base)


def _dates(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out.index = [_as_date(value) for value in out.index]
    out = out[~pd.Index(out.index).duplicated(keep="last")]
    return out.sort_index()


def _as_date(value):
    if isinstance(value, date) and not hasattr(value, "hour"):
        return value
    if hasattr(value, "date"):
        return value.date()
    return value


def _num(row, column):
    if column not in row.index:
        return None
    value = row[column]
    if value != value:
        return None
    return float(value)


def _skip(skips: dict[str, int], reason: str) -> None:
    skips[reason] = skips.get(reason, 0) + 1
