from __future__ import annotations

import numpy as np
import pandas as pd


def wilder_atr(frame: pd.DataFrame, window: int = 14) -> pd.Series:
    high = frame["high"].astype(float)
    low = frame["low"].astype(float)
    close = frame["close"].astype(float)
    prev = close.shift(1)
    true_range = pd.concat([(high - low), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return true_range.ewm(alpha=1 / window, adjust=False).mean()


def rolling_log_slope(close: pd.Series, window: int) -> pd.Series:
    """Daily slope of log price. Uses only the trailing window, including the current bar."""
    values = np.log(close.astype(float).to_numpy())
    out = np.full(len(values), np.nan)
    x = np.arange(window, dtype=float)
    x = x - x.mean()
    denom = float(np.dot(x, x))
    for i in range(window - 1, len(values)):
        y = values[i - window + 1 : i + 1]
        if not np.isfinite(y).all():
            continue
        y = y - y.mean()
        out[i] = float(np.dot(x, y) / denom)
    return pd.Series(out, index=close.index)


def enrich(frame: pd.DataFrame) -> pd.DataFrame:
    """Add causal columns. Row t depends only on bars at or before t."""
    out = frame.copy()
    close = out["close"].astype(float)
    volume = out["volume"].astype(float)
    out["dma20"] = close.rolling(20).mean()
    out["dma50"] = close.rolling(50).mean()
    out["dma200"] = close.rolling(200).mean()
    out["atr14"] = wilder_atr(out, 14)
    log_ret = np.log(close / close.shift(1))
    out["hv20"] = log_ret.rolling(20).std() * np.sqrt(252)
    out["ret20"] = close.pct_change(20)
    out["ret60"] = close.pct_change(60)
    out["ret120"] = close.pct_change(120)
    out["slope60"] = rolling_log_slope(close, 60)
    traded = close * volume
    out["rel_volume20"] = volume / volume.rolling(20).mean()
    out["abnormal_traded_value"] = traded / traded.rolling(20).mean() - 1.0
    out["adtv20"] = traded.rolling(20).mean()
    prev_close = close.shift(1)
    gap = (out["open"].astype(float) / prev_close - 1.0).abs() > 0.01
    out["gap_frequency60"] = gap.rolling(60).mean()
    return out


def relative_strength(stock: pd.DataFrame, benchmark: pd.DataFrame, lookback: int = 60) -> pd.Series:
    stock_ret = stock["close"].astype(float).pct_change(lookback)
    bench_ret = benchmark["close"].astype(float).pct_change(lookback).reindex(stock.index)
    return stock_ret - bench_ret


def return_correlation(left: pd.Series, right: pd.Series, window: int = 60) -> float | None:
    pair = pd.concat([left.pct_change(), right.pct_change()], axis=1).dropna().tail(window)
    if len(pair) < window:
        return None
    value = float(pair.iloc[:, 0].corr(pair.iloc[:, 1]))
    if not np.isfinite(value):
        return None
    return value
