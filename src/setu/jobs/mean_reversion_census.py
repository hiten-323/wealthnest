"""Count mean-reversion signals on the cached bhav tape. Not an enablement trial.

The stock-gate files are not read or written. A missing panel returns a blocker.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from setu.quant.indicators import enrich
from setu.quant.regime import classify_regime
from setu.strategy.candidates import VALIDATION_END, VALIDATION_START
from setu.strategy.mean_reversion import MEAN_REVERSION_ATR_MULT, MEAN_REVERSION_ATR_WINDOW, MEAN_REVERSION_LOOKBACK


def census(panel: pd.DataFrame, nifty: pd.DataFrame) -> dict:
    bench = enrich(nifty)
    regimes: dict = {}
    for day, row in bench.iterrows():
        stamp = day.date() if hasattr(day, "date") else day
        regimes[stamp] = classify_regime(
            float(row["close"]),
            float(row["dma200"]) if pd.notna(row["dma200"]) else float("nan"),
            float(row["slope60"]) if pd.notna(row["slope60"]) else float("nan"),
            float(row["ret60"]) if pd.notna(row["ret60"]) else float("nan"),
            float(row["hv20"]) if pd.notna(row["hv20"]) else float("nan"),
        )
    frame = panel
    if "series" in frame.columns:
        frame = frame.loc[frame["series"].astype(str).str.upper() == "EQ"]
    signals = 0
    symbols = 0
    range_days = 0
    for _symbol, group in frame.groupby("symbol", sort=False):
        group = group.sort_values("date")
        high = group["high"].to_numpy(dtype=float)
        low = group["low"].to_numpy(dtype=float)
        close = group["close"].to_numpy(dtype=float)
        dates = pd.to_datetime(group["date"]).dt.date.to_numpy()
        if len(close) < MEAN_REVERSION_LOOKBACK + 1:
            continue
        mean = pd.Series(close).rolling(MEAN_REVERSION_LOOKBACK).mean().to_numpy()
        previous = np.roll(close, 1)
        previous[0] = np.nan
        true_range = np.maximum(high - low, np.maximum(np.abs(high - previous), np.abs(low - previous)))
        atr = pd.Series(true_range).rolling(MEAN_REVERSION_ATR_WINDOW).mean().to_numpy()
        in_window = np.fromiter(
            (VALIDATION_START <= day <= VALIDATION_END and regimes.get(day) == "range" for day in dates),
            dtype=bool,
            count=len(dates),
        )
        signal = (
            in_window
            & np.isfinite(mean)
            & np.isfinite(atr)
            & (atr > 0)
            & (close <= mean - MEAN_REVERSION_ATR_MULT * atr)
        )
        hit = int(signal.sum())
        if hit:
            symbols += 1
            signals += hit
    range_days = sum(1 for day, name in regimes.items() if VALIDATION_START <= day <= VALIDATION_END and name == "range")
    return {
        "label": "CENSUS_NOT_AN_ENABLEMENT_TRIAL",
        "validation": [VALIDATION_START.isoformat(), VALIDATION_END.isoformat()],
        "range_sessions": range_days,
        "symbols_with_a_signal": symbols,
        "entry_signals": signals,
        "gate_files_written": False,
        "paper_enabled": False,
        "hurdles_applied": False,
        "note": "Signal count on the cached EQ tape while the benchmark regime was range. The book was not run and the stock gate was not edited.",
    }


def load_and_count(panel_path: Path, nifty_path: Path) -> dict:
    if not panel_path.exists() or not nifty_path.exists():
        return {"label": "BLOCKED", "blocker": "bhav panel or Nifty cache is not on this machine", "gate_files_written": False}
    panel = pd.read_pickle(panel_path)
    nifty = pd.read_pickle(nifty_path)
    if isinstance(nifty, dict):
        nifty = nifty.get("frame") or nifty.get("close")
    if isinstance(nifty, pd.Series):
        nifty = nifty.to_frame("close")
        nifty["open"] = nifty["close"]
        nifty["high"] = nifty["close"]
        nifty["low"] = nifty["close"]
    keep = [column for column in ("symbol", "series", "high", "low", "close", "date") if column in panel.columns]
    panel = panel.loc[:, keep]
    return census(panel, nifty)
