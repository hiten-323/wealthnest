from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

import pandas as pd

from setu.quant.adjust import CorporateAction
from setu.timeutil import utcnow


@dataclass
class BarFetch:
    bars: dict[str, pd.DataFrame]
    actions: dict[str, list[CorporateAction]]
    errors: list[str]
    source: str
    source_url: str
    fetched_at: datetime
    label: str  # MARKET or FIXTURE_NOT_REAL


class MarketDataProvider(Protocol):
    name: str

    def fetch(self, symbols: list[str], start: date, end: date) -> BarFetch: ...


class YFinanceProvider:
    """Daily OHLCV via Yahoo Finance. This is a vendor feed, not an exchange file.

    `auto_adjust` is off. Split and bonus factors come back separately so the
    adjustment code in this repository is the one the backtest uses.
    """

    name = "yfinance"
    source_url = "https://query1.finance.yahoo.com"

    def fetch(self, symbols: list[str], start: date, end: date) -> BarFetch:
        import yfinance as yf

        errors: list[str] = []
        bars: dict[str, pd.DataFrame] = {}
        actions: dict[str, list[CorporateAction]] = {}
        if not symbols:
            return BarFetch(bars, actions, errors, self.name, self.source_url, utcnow(), "MARKET")
        try:
            downloaded = yf.download(
                tickers=symbols,
                start=start.isoformat(),
                end=end.isoformat(),
                auto_adjust=False,
                group_by="ticker",
                threads=True,
                progress=False,
            )
        except Exception as exc:  # network, parser, vendor outage
            return BarFetch({}, {}, [f"yfinance_download_failed: {exc.__class__.__name__}"], self.name, self.source_url, utcnow(), "MARKET")
        for symbol in symbols:
            frame = _extract(downloaded, symbol, len(symbols) == 1)
            if frame is None or frame.empty:
                errors.append(f"no_bars:{symbol}")
                continue
            bars[symbol] = frame
            actions[symbol] = _actions(symbol)
        return BarFetch(bars, actions, errors, self.name, self.source_url, utcnow(), "MARKET")


def _extract(downloaded: pd.DataFrame, symbol: str, single: bool) -> pd.DataFrame | None:
    if downloaded is None or downloaded.empty:
        return None
    if isinstance(downloaded.columns, pd.MultiIndex):
        if symbol not in downloaded.columns.get_level_values(0):
            return None
        frame = downloaded[symbol].copy()
    elif single:
        frame = downloaded.copy()
    else:
        return None
    frame = frame.rename(columns={col: str(col).lower().replace(" ", "_") for col in frame.columns})
    needed = ["open", "high", "low", "close", "volume"]
    if any(col not in frame.columns for col in needed):
        return None
    frame = frame[needed].dropna(subset=["close"])
    frame.index = pd.to_datetime(frame.index).date
    frame = frame[~pd.Index(frame.index).duplicated(keep="last")]
    return frame


def _actions(symbol: str) -> list[CorporateAction]:
    import yfinance as yf

    ticker = symbol
    try:
        splits = yf.Ticker(ticker).splits
    except Exception:
        return []
    found: list[CorporateAction] = []
    if splits is None or len(splits) == 0:
        return found
    for when, factor in splits.items():
        try:
            ex_date = pd.Timestamp(when).date()
            value = float(factor)
        except (TypeError, ValueError):
            continue
        if value > 0 and value != 1:
            found.append(CorporateAction(ex_date=ex_date, factor=value, kind="split", symbol=symbol))
    return found


def drop_incomplete(frame: pd.DataFrame, asof: datetime) -> pd.DataFrame:
    """Drop a same-day bar before 16:00 IST. Yahoo stamps the daily bar at the open."""
    from setu.timeutil import as_ist

    if frame.empty:
        return frame
    local = as_ist(asof)
    last = frame.index[-1]
    if last == local.date() and local.time() < __import__("datetime").time(16, 0):
        return frame.iloc[:-1]
    return frame
