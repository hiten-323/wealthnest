"""NSE security-wise delivery files (MTO). A missing day stays missing."""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path

import httpx
import pandas as pd

from setu.data.bhav_history import iter_weekdays
from setu.data.bhavcopy import _BROWSER

_URL = "https://nsearchives.nseindia.com/archives/equities/mto/MTO_{stamp}.DAT"


def cache_path(root: Path, day: date) -> Path:
    return root / f"{day.year}" / f"MTO_{day.strftime('%d%m%Y')}.DAT"


def fetch_day(day: date, root: Path, client: httpx.Client) -> str:
    target = cache_path(root, day)
    if target.exists() and target.stat().st_size > 200:
        return "cached"
    target.parent.mkdir(parents=True, exist_ok=True)
    url = _URL.format(stamp=day.strftime("%d%m%Y"))
    try:
        response = client.get(url)
    except httpx.HTTPError as exc:
        return exc.__class__.__name__
    if response.status_code != 200 or not response.content.startswith(b"Security Wise"):
        return f"missing:{response.status_code}"
    target.write_bytes(response.content)
    return "downloaded"


def parse_mto(path: Path, day: date) -> pd.DataFrame:
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = []
    for line in text.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 7 or parts[0] != "20":
            continue
        symbol = parts[2].upper()
        series = parts[3].upper()
        if not symbol or not series:
            continue
        try:
            traded = float(parts[4])
            deliverable = float(parts[5])
            percent = float(parts[6])
        except ValueError:
            continue
        rows.append(
            {
                "date": day,
                "symbol": symbol,
                "series": series,
                "traded_qty": traded,
                "deliverable_qty": deliverable,
                "delivery_pct": percent,
            }
        )
    return pd.DataFrame(rows)


def load_mto_frame(root: Path, start: date, end: date) -> pd.DataFrame:
    frames = []
    for day in iter_weekdays(start, end):
        path = cache_path(root, day)
        if not path.exists() or path.stat().st_size < 200:
            continue
        frame = parse_mto(path, day)
        if not frame.empty:
            frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=["date", "symbol", "series", "traded_qty", "deliverable_qty", "delivery_pct"])
    return pd.concat(frames, ignore_index=True)


def fetch_range(root: Path, start: date, end: date, workers: int = 12) -> dict[str, int]:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    days = list(iter_weekdays(start, end))
    counts = {"cached": 0, "downloaded": 0, "missing": 0}

    def one(day: date) -> str:
        with httpx.Client(headers=_BROWSER, timeout=30, follow_redirects=True) as client:
            return fetch_day(day, root, client)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, day) for day in days]
        for future in as_completed(futures):
            status = future.result()
            if status == "cached":
                counts["cached"] += 1
            elif status == "downloaded":
                counts["downloaded"] += 1
            else:
                counts["missing"] += 1
    counts["weekdays"] = len(days)
    return counts
