"""Replace ETF bars that Yahoo printed an extra split factor on.

The check is a centered median. A bar is a candidate only when its close is
below half or above twice that median. It is replaced only when that day's
NSE bhavcopy close sits on the same scale as the median. No price is invented
when the bhavcopy is missing or disagrees with the surrounding bars.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from setu.data.bhavcopy import fetch_equity_ohlc


def suspicious_days(frame: pd.DataFrame) -> list[date]:
    if frame is None or frame.empty or "close" not in frame.columns:
        return []
    close = frame["close"].astype(float)
    median = close.rolling(11, center=True, min_periods=5).median()
    ratio = close / median.replace(0, pd.NA)
    mask = (ratio < 0.5) | (ratio > 2.0)
    days = []
    for value in close.index[mask.fillna(False)]:
        days.append(value if isinstance(value, date) and not hasattr(value, "hour") else value.date())
    return days


def repair_with_official(frame: pd.DataFrame, official: dict[date, dict[str, float]]) -> tuple[pd.DataFrame, list[dict]]:
    """Return a copy with candidate bars replaced by official OHLC when it fits."""
    out = frame.copy()
    notes = []
    if out.empty or "close" not in out.columns:
        return out, notes
    close = out["close"].astype(float)
    median = close.rolling(11, center=True, min_periods=5).median()
    index = {value if isinstance(value, date) and not hasattr(value, "hour") else value.date(): value for value in out.index}
    for day, row in official.items():
        label = index.get(day)
        if label is None:
            continue
        med = float(median.loc[label])
        vendor = float(out.loc[label, "close"])
        official_close = float(row["close"])
        if med <= 0 or vendor <= 0 or official_close <= 0:
            continue
        vendor_off = vendor < med * 0.5 or vendor > med * 2.0
        official_fits = med * 0.5 <= official_close <= med * 2.0
        if not vendor_off or not official_fits:
            notes.append(
                {
                    "day": day.isoformat(),
                    "replaced": False,
                    "vendor_close": vendor,
                    "bhavcopy_close": official_close,
                    "median_close": med,
                }
            )
            continue
        before = {field: float(out.loc[label, field]) for field in ("open", "high", "low", "close") if field in out.columns}
        for field in ("open", "high", "low", "close"):
            if field in out.columns and field in row:
                out.loc[label, field] = float(row[field])
        notes.append(
            {
                "day": day.isoformat(),
                "replaced": True,
                "vendor_close": before.get("close"),
                "bhavcopy_open": float(row["open"]),
                "bhavcopy_high": float(row["high"]),
                "bhavcopy_low": float(row["low"]),
                "bhavcopy_close": official_close,
                "median_close": med,
            }
        )
    return out, notes


def repair_etf_frames(frames: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], list[dict]]:
    needed: dict[date, set[str]] = {}
    for symbol, frame in frames.items():
        bare = symbol[:-3] if symbol.endswith(".NS") else symbol
        for day in suspicious_days(frame):
            needed.setdefault(day, set()).add(bare)
    official_by_day: dict[date, dict[str, dict[str, float]]] = {}
    fetch_notes = []
    for day in sorted(needed):
        rows, url = fetch_equity_ohlc(day)
        official_by_day[day] = rows
        fetch_notes.append({"day": day.isoformat(), "url": url, "rows": len(rows)})
    repaired = {}
    notes = []
    for symbol, frame in frames.items():
        bare = symbol[:-3] if symbol.endswith(".NS") else symbol
        official = {}
        for day in suspicious_days(frame):
            row = official_by_day.get(day, {}).get(bare)
            if row is not None:
                official[day] = row
        updated, changes = repair_with_official(frame, official)
        repaired[symbol] = updated
        for change in changes:
            change["symbol"] = symbol
            notes.append(change)
    return repaired, {"bars": notes, "bhavcopy": fetch_notes}
