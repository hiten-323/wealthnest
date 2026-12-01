"""Nine pre-registered ideas. The count is the multiple-testing budget.

Nothing here is added, dropped, or retuned after a result. These ids are not part
of the original seven and do not change that trial count.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from setu.events.promoter import is_promoter_or_insider_buy
from setu.strategy.candidates import MIN_ADTV, UPTREND_REGIMES
from setu.strategy.preservation import CASH_REGIMES
from setu.strategy.signals import _evening, _num, _prepare, _previous_map, _regime

NIFTY_ETF = "NIFTYBEES.NS"
LIQUID_ETF = "LIQUIDBEES.NS"
GOLD_ETF = "GOLDBEES.NS"
SECTOR_ETFS = ("BANKBEES.NS", "PSUBNKBEES.NS", "CONSUMBEES.NS", "ITBEES.NS")
AFFORDABLE_ETFS = (
    "NIFTYBEES.NS",
    "GOLDBEES.NS",
    "SETFGOLD.NS",
    "ITBEES.NS",
    "PSUBNKBEES.NS",
    "PHARMABEES.NS",
    "CONSUMBEES.NS",
)
PULLBACK_GAP = 0.03
HIGH_LOOKBACK = 252
MOMENTUM_LOOKBACK = 252
MOMENTUM_SKIP = 21
GAP_MIN = 0.01
GAP_MAX = 0.10
QUALITY_NAMES = 3


@dataclass(frozen=True)
class Idea:
    id: str
    family: str
    kind: str  # allocation or stock
    description: str


NEW_IDEAS: tuple[Idea, ...] = (
    Idea(
        "sector_rotation_rs",
        "allocation",
        "allocation",
        "Once a month, if the previous Nifty close is above its 200-day average, hold the sector ETF with the highest 60-day return provided that return is positive. Otherwise hold the liquid ETF. The menu is BANKBEES, PSUBNKBEES, CONSUMBEES, and ITBEES, and a name is eligible only once it has 60 sessions.",
    ),
    Idea(
        "nifty_trend_timing",
        "allocation",
        "allocation",
        "Hold NIFTYBEES when the previous Nifty close is above its 200-day average, and the liquid ETF otherwise. Switch only when that state changes. This is the same rule as the fallback allocator and is still one of the nine trials.",
    ),
    Idea(
        "dual_momentum",
        "allocation",
        "allocation",
        "Once a month, compare the 12-month return skipping the most recent month for NIFTYBEES and GOLDBEES. Hold the higher one when it is positive and above the liquid-fund return over the same span, if that liquid return is available. Otherwise hold the liquid ETF.",
    ),
    Idea(
        "pullback_mean_reversion",
        "stock",
        "stock",
        "Buy the next open when the previous close is above the 200-day average, the 50-day average is above the 200-day, the close is at least 3% below the 20-day average, liquidity clears the existing floor, and the previous regime is strong_up or weak_up. Exits are the existing preservation exits.",
    ),
    Idea(
        "high_52w_breakout",
        "stock",
        "stock",
        "Buy the next open when the previous close is at or above the highest close of the prior 252 sessions, above the 200-day average, liquid, and the regime is strong_up or weak_up. Exits are the existing preservation exits.",
    ),
    Idea(
        "quality_momentum_monthly",
        "stock",
        "stock",
        "On the first session of the month, enter up to three names with positive point-in-time net profit, a close above the 200-day average, and the highest 12-month return skipping the most recent month. The position cap stays at three. Exits are the existing preservation exits, including the 15-session time stop.",
    ),
    Idea(
        "results_gap_continuation",
        "stock",
        "stock",
        "After a results filing, buy that session's open when it gaps up at least 1% and less than 10% versus the previous close, point-in-time net profit and revenue growth are positive, and the previous regime is not weak_down or high_vol. The fill is the same open that defines the gap. Exits are the existing preservation exits.",
    ),
    Idea(
        "promoter_buying",
        "stock",
        "stock",
        "Buy the next open after a blurb that says a promoter, insider, or acquirer bought and does not also say sale, pledge, or disposal. The previous close must be above the 200-day average, with the liquidity floor and an uptrend regime. Annual shareholding notices are not buys. Exits are the existing preservation exits.",
    ),
    Idea(
        "etf_small_capital",
        "allocation",
        "allocation",
        "Once a month, rank NIFTYBEES, GOLDBEES, SETFGOLD, ITBEES, PSUBNKBEES, PHARMABEES, and CONSUMBEES by 60-day return and hold the strongest positive one that one unit of cash can buy. Otherwise hold the liquid ETF when one unit fits, else cash.",
    ),
)


def idea_trials() -> int:
    return len(NEW_IDEAS)


def allocation_targets(idea_id: str, frames: dict[str, pd.DataFrame], benchmark: pd.DataFrame, cash_yield: pd.Series, start: date, end: date) -> dict[date, list[str]]:
    if idea_id == "sector_rotation_rs":
        return _monthly(benchmark, start, end, lambda prev: _sector_choice(frames, benchmark, prev))
    if idea_id == "nifty_trend_timing":
        return nifty_trend_targets(benchmark, start, end)
    if idea_id == "dual_momentum":
        return _monthly(benchmark, start, end, lambda prev: _dual_choice(frames, benchmark, cash_yield, prev))
    if idea_id == "etf_small_capital":
        return _monthly(benchmark, start, end, lambda prev: _etf_rank(frames, prev))
    raise KeyError(idea_id)


def stock_entries(idea_id: str, bars, benchmark, financials, events, start: date, end: date) -> dict[str, set[date]]:
    if idea_id == "pullback_mean_reversion":
        return _price_rule(bars, benchmark, start, end, _pullback)
    if idea_id == "high_52w_breakout":
        return _price_rule(bars, benchmark, start, end, _breakout)
    if idea_id == "quality_momentum_monthly":
        return _quality(bars, benchmark, financials, start, end)
    if idea_id == "results_gap_continuation":
        return _gaps(events, bars, benchmark, financials, start, end)
    if idea_id == "promoter_buying":
        return _promoter(events, bars, benchmark, start, end)
    raise KeyError(idea_id)


def nifty_trend_targets(benchmark: pd.DataFrame, start: date, end: date) -> dict[date, list[str]]:
    bench = _prepare(benchmark)
    previous_of = _previous_map(bench.index)
    out = {}
    for today in bench.index:
        if today < start or today > end:
            continue
        previous = previous_of.get(today)
        if previous is None:
            out[today] = []
            continue
        close = _num(bench.loc[previous], "close")
        dma = _num(bench.loc[previous], "dma200")
        if close is None or dma is None:
            out[today] = []
        elif close > dma:
            out[today] = [NIFTY_ETF]
        else:
            out[today] = [LIQUID_ETF]
    return out


def _monthly(benchmark, start, end, choose) -> dict[date, list[str]]:
    bench = _prepare(benchmark)
    previous_of = _previous_map(bench.index)
    current: list[str] = []
    seen: set[tuple[int, int]] = set()
    out = {}
    for today in bench.index:
        if today < start or today > end:
            continue
        previous = previous_of.get(today)
        key = (today.year, today.month)
        if key not in seen:
            seen.add(key)
            current = [] if previous is None else list(choose(previous))
        out[today] = list(current)
    return out


def _sector_choice(frames, benchmark, previous: date) -> list[str]:
    bench = _prepare(benchmark)
    if previous not in bench.index:
        return [LIQUID_ETF]
    close = _num(bench.loc[previous], "close")
    dma = _num(bench.loc[previous], "dma200")
    if close is None or dma is None or close <= dma:
        return [LIQUID_ETF]
    best = None
    best_score = 0.0
    for symbol in SECTOR_ETFS:
        frame = frames.get(symbol)
        if frame is None or frame.empty:
            continue
        prepared = _prepare(frame)
        if previous not in prepared.index:
            continue
        score = _num(prepared.loc[previous], "ret60")
        if score is None or score <= best_score:
            continue
        best_score = score
        best = symbol
    if best is None:
        return [LIQUID_ETF]
    return [best, LIQUID_ETF]


def _dual_choice(frames, benchmark, cash_yield, previous: date) -> list[str]:
    bench = _prepare(benchmark)
    liquid = _span_return(cash_yield, bench.index, previous, MOMENTUM_LOOKBACK, MOMENTUM_SKIP)
    best = None
    best_score = 0.0 if liquid is None else max(liquid, 0.0)
    for symbol in (NIFTY_ETF, GOLD_ETF):
        frame = frames.get(symbol)
        if frame is None or frame.empty:
            continue
        prepared = _prepare(frame)
        score = _skipped_return(prepared, previous, MOMENTUM_LOOKBACK, MOMENTUM_SKIP)
        if score is None or score <= best_score:
            continue
        best_score = score
        best = symbol
    if best is None:
        return [LIQUID_ETF]
    return [best, LIQUID_ETF]


def _etf_rank(frames, previous: date) -> list[str]:
    ranked = []
    for symbol in AFFORDABLE_ETFS:
        frame = frames.get(symbol)
        if frame is None or frame.empty:
            continue
        prepared = _prepare(frame)
        if previous not in prepared.index:
            continue
        score = _num(prepared.loc[previous], "ret60")
        if score is None or score <= 0:
            continue
        ranked.append((score, symbol))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [symbol for _, symbol in ranked] + [LIQUID_ETF]


def _price_rule(bars, benchmark, start, end, rule) -> dict[str, set[date]]:
    bench = _prepare(benchmark)
    prepared = {symbol: _prepare(frame) for symbol, frame in bars.items() if frame is not None and not frame.empty}
    out = {symbol: set() for symbol in prepared}
    previous_of = _previous_map(bench.index)
    for today in bench.index:
        if today < start or today > end:
            continue
        previous = previous_of.get(today)
        if previous is None:
            continue
        regime = _regime(bench, previous)
        for symbol, frame in prepared.items():
            if previous not in frame.index:
                continue
            if rule(frame, previous, regime):
                out[symbol].add(today)
    return out


def _pullback(frame, previous, regime) -> bool:
    row = frame.loc[previous]
    close, dma200, dma50, dma20, adtv = (_num(row, name) for name in ("close", "dma200", "dma50", "dma20", "adtv20"))
    if None in (close, dma200, dma50, dma20, adtv):
        return False
    if regime not in UPTREND_REGIMES or adtv < MIN_ADTV or close <= dma200 or dma50 <= dma200 or close >= dma20:
        return False
    return (dma20 - close) / dma20 >= PULLBACK_GAP


def _breakout(frame, previous, regime) -> bool:
    row = frame.loc[previous]
    close, dma200, adtv = _num(row, "close"), _num(row, "dma200"), _num(row, "adtv20")
    if None in (close, dma200, adtv) or regime not in UPTREND_REGIMES or adtv < MIN_ADTV or close <= dma200:
        return False
    loc = frame.index.get_loc(previous)
    if not isinstance(loc, int) or loc < HIGH_LOOKBACK:
        return False
    prior = frame["close"].iloc[loc - HIGH_LOOKBACK : loc].astype(float)
    if prior.isna().any() or prior.empty:
        return False
    return close >= float(prior.max())


def _quality(bars, benchmark, financials, start, end) -> dict[str, set[date]]:
    bench = _prepare(benchmark)
    prepared = {symbol: _prepare(frame) for symbol, frame in bars.items() if frame is not None and not frame.empty}
    out = {symbol: set() for symbol in prepared}
    previous_of = _previous_map(bench.index)
    seen: set[tuple[int, int]] = set()
    for today in bench.index:
        if today < start or today > end:
            continue
        if (today.year, today.month) in seen:
            continue
        seen.add((today.year, today.month))
        previous = previous_of.get(today)
        if previous is None:
            continue
        scored = []
        for symbol, frame in prepared.items():
            if previous not in frame.index:
                continue
            row = frame.loc[previous]
            close, dma200, adtv = _num(row, "close"), _num(row, "dma200"), _num(row, "adtv20")
            if None in (close, dma200, adtv) or close <= dma200 or adtv < MIN_ADTV:
                continue
            view = None if financials is None else financials.view(symbol, _evening(previous))
            if view is None or view.net_profit is None or view.net_profit <= 0:
                continue
            score = _skipped_return(frame, previous, MOMENTUM_LOOKBACK, MOMENTUM_SKIP)
            if score is None:
                continue
            scored.append((score, symbol))
        scored.sort(key=lambda item: (-item[0], item[1]))
        for _, symbol in scored[:QUALITY_NAMES]:
            out[symbol].add(today)
    return out


def _gaps(events, bars, benchmark, financials, start, end) -> dict[str, set[date]]:
    from setu.data.calendar import earliest_fill_date, session_open

    bench = _prepare(benchmark)
    prepared = {symbol: _prepare(frame) for symbol, frame in bars.items() if frame is not None and not frame.empty}
    out = {symbol: set() for symbol in prepared}
    previous_of = _previous_map(bench.index)
    for event in events:
        if event.get("event_type") != "results" or event.get("subject_scope") == "subsidiary":
            continue
        symbol = event["symbol"]
        frame = prepared.get(symbol)
        if frame is None:
            continue
        fill = earliest_fill_date(event["published_at"])
        if fill < start or fill > end or fill not in frame.index:
            continue
        previous = previous_of.get(fill)
        if previous is None or previous not in frame.index or previous not in bench.index:
            continue
        prev_close = _num(frame.loc[previous], "close")
        opened = _num(frame.loc[fill], "open")
        adtv = _num(frame.loc[previous], "adtv20")
        if prev_close is None or opened is None or prev_close <= 0 or adtv is None or adtv < MIN_ADTV:
            continue
        gap = opened / prev_close - 1
        if gap < GAP_MIN or gap >= GAP_MAX:
            continue
        if _regime(bench, previous) in CASH_REGIMES:
            continue
        view = None if financials is None else financials.view(symbol, session_open(fill))
        if view is None or view.net_profit is None or view.net_profit <= 0 or view.revenue_growth is None or view.revenue_growth <= 0:
            continue
        out[symbol].add(fill)
    return out


def _promoter(events, bars, benchmark, start, end) -> dict[str, set[date]]:
    from setu.data.calendar import earliest_fill_date

    bench = _prepare(benchmark)
    prepared = {symbol: _prepare(frame) for symbol, frame in bars.items() if frame is not None and not frame.empty}
    out = {symbol: set() for symbol in prepared}
    previous_of = _previous_map(bench.index)
    for event in events:
        if event.get("subject_scope") == "subsidiary":
            continue
        if not is_promoter_or_insider_buy(event.get("title") or "", event.get("body") or ""):
            continue
        symbol = event["symbol"]
        frame = prepared.get(symbol)
        if frame is None:
            continue
        fill = earliest_fill_date(event["published_at"])
        if fill < start or fill > end:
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
        out[symbol].add(fill)
    return out


def _skipped_return(frame, day, lookback: int, skip: int) -> float | None:
    if day not in frame.index:
        return None
    loc = frame.index.get_loc(day)
    if not isinstance(loc, int) or loc < lookback:
        return None
    end_px = float(frame["close"].iloc[loc - skip])
    start_px = float(frame["close"].iloc[loc - lookback])
    if start_px <= 0 or end_px != end_px or start_px != start_px:
        return None
    return end_px / start_px - 1


def _span_return(yields: pd.Series, sessions, day, lookback: int, skip: int) -> float | None:
    """Compound observed liquid-fund returns from the start session through the end session."""
    if yields is None or len(yields) == 0 or day not in sessions:
        return None
    index = list(sessions)
    try:
        loc = index.index(day)
    except ValueError:
        return None
    if loc < lookback:
        return None
    window = index[loc - lookback : loc - skip + 1]
    if not window:
        return None
    compound = 1.0
    for session in window:
        if session not in yields.index:
            return None
        value = float(yields.loc[session])
        if value != value:
            return None
        compound *= 1.0 + value
    return compound - 1.0
