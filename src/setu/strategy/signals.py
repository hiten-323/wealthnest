"""Turn the frozen candidate rules into entry sessions. No thresholds are fitted here."""

from __future__ import annotations

from datetime import date, datetime, time

import pandas as pd

from setu.data.calendar import earliest_fill_date, session_open
from setu.quant.indicators import enrich
from setu.quant.regime import classify_regime
from setu.strategy.candidates import (
    LOW_VOL_HV20,
    MIN_ADTV,
    ORDER_MATERIALITY,
    TRADEABLE_REGIMES,
    UPTREND_REGIMES,
)
from setu.timeutil import IST


def price_entries(
    candidate_id: str,
    bars: dict[str, pd.DataFrame],
    benchmark: pd.DataFrame,
    financials,
    start: date,
    end: date,
) -> dict[str, set[date]]:
    bench = _prepare(benchmark)
    regimes = {day: _regime(bench, day) for day in bench.index}
    prepared = {symbol: _prepare(frame) for symbol, frame in bars.items() if frame is not None and not frame.empty}
    out: dict[str, set[date]] = {symbol: set() for symbol in prepared}
    previous_of = _previous_map(bench.index)
    sessions = [day for day in bench.index if start <= day <= end]
    for today in sessions:
        previous = previous_of.get(today)
        if previous is None:
            continue
        regime = regimes.get(previous, "range")
        bench_ret = _num(bench.loc[previous], "ret60") if previous in bench.index else None
        for symbol, frame in prepared.items():
            if previous not in frame.index:
                continue
            row = frame.loc[previous]
            if _price_ok(candidate_id, row, regime, bench_ret, financials, symbol, previous):
                out[symbol].add(today)
    return out


def event_entries(
    candidate_id: str,
    events: list[dict],
    bars: dict[str, pd.DataFrame],
    benchmark: pd.DataFrame,
    financials,
    start: date,
    end: date,
) -> dict[str, set[date]]:
    bench = _prepare(benchmark)
    prepared = {symbol: _prepare(frame) for symbol, frame in bars.items() if frame is not None and not frame.empty}
    out: dict[str, set[date]] = {symbol: set() for symbol in prepared}
    previous_of = _previous_map(bench.index)
    for event in events:
        symbol = event["symbol"]
        if symbol not in prepared:
            continue
        if event.get("subject_scope") == "subsidiary":
            continue
        fill = earliest_fill_date(event["published_at"])
        if fill < start or fill > end:
            continue
        previous = previous_of.get(fill)
        frame = prepared[symbol]
        if previous is None or previous not in frame.index or previous not in bench.index:
            continue
        if _event_ok(candidate_id, event, frame.loc[previous], _regime(bench, previous), financials, symbol, session_open(fill)):
            out[symbol].add(fill)
    return out


def _price_ok(candidate_id, row, regime, bench_ret, financials, symbol, feature_day) -> bool:
    close = _num(row, "close")
    dma200 = _num(row, "dma200")
    adtv = _num(row, "adtv20")
    if close is None or dma200 is None or close <= dma200:
        return False
    if adtv is None or adtv < MIN_ADTV:
        return False
    if candidate_id == "rs_uptrend":
        dma20 = _num(row, "dma20")
        dma50 = _num(row, "dma50")
        slope = _num(row, "slope60")
        stock_ret = _num(row, "ret60")
        rs = None if stock_ret is None or bench_ret is None else stock_ret - bench_ret
        return regime in UPTREND_REGIMES and dma20 is not None and dma50 is not None and dma20 > dma50 and slope is not None and slope > 0 and rs is not None and rs > 0
    if candidate_id == "trend_regime":
        slope = _num(row, "slope60")
        return regime in TRADEABLE_REGIMES and slope is not None and slope > 0
    if candidate_id == "low_vol_quality":
        hv = _num(row, "hv20")
        if regime not in TRADEABLE_REGIMES or hv is None or hv >= LOW_VOL_HV20:
            return False
        view = None if financials is None else financials.view(symbol, _evening(feature_day))
        return view is not None and view.net_profit is not None and view.net_profit > 0
    return False


def _event_ok(candidate_id, event, row, regime, financials, symbol, asof: datetime) -> bool:
    close = _num(row, "close")
    dma200 = _num(row, "dma200")
    adtv = _num(row, "adtv20")
    if close is None or dma200 is None or adtv is None or adtv < MIN_ADTV:
        return False
    kind = event["event_type"]
    if candidate_id == "positive_quarter_drift":
        if kind != "results":
            return False
        view = None if financials is None else financials.view(symbol, asof)
        return (
            view is not None
            and view.net_profit is not None
            and view.net_profit > 0
            and view.revenue_growth is not None
            and view.revenue_growth > 0
        )
    if candidate_id == "material_order":
        if kind != "order_win":
            return False
        view = None if financials is None else financials.view(symbol, asof)
        order = event.get("order_value_inr")
        if view is None or view.ttm_revenue is None or view.ttm_revenue <= 0 or order is None:
            return False
        return order / view.ttm_revenue >= ORDER_MATERIALITY
    if candidate_id == "buyback_uptrend":
        return kind == "buyback" and close > dma200 and regime in UPTREND_REGIMES
    if candidate_id == "dividend_uptrend":
        return kind == "dividend" and close > dma200 and regime in UPTREND_REGIMES
    return False


def _regime(bench, day) -> str:
    row = bench.loc[day]

    def val(column):
        if column not in row.index:
            return float("nan")
        value = row[column]
        return float(value) if value == value else float("nan")

    return classify_regime(val("close"), val("dma200"), val("slope60"), val("ret60"), val("hv20"))


def _prepare(frame: pd.DataFrame) -> pd.DataFrame:
    needed = {"open", "high", "low", "close", "dma20", "dma50", "dma200", "atr14", "hv20", "ret60", "slope60", "adtv20"}
    base = frame if needed.issubset(frame.columns) else enrich(frame)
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


def _previous_map(index) -> dict[date, date]:
    days = list(index)
    return {day: days[i - 1] for i, day in enumerate(days) if i}


def _num(row, column):
    if column not in getattr(row, "index", []):
        return None
    value = row[column]
    if value != value:
        return None
    return float(value)


def _evening(day: date) -> datetime:
    return datetime.combine(day, time(23, 59), tzinfo=IST)
