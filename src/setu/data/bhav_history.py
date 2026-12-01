"""NSE cash bhavcopy history. A missing file stays missing."""

from __future__ import annotations

import io
import zipfile
from datetime import date, timedelta
from pathlib import Path

import httpx
import pandas as pd

from setu.data.bhavcopy import _BROWSER, equity_bhavcopy_urls

KEEP_SERIES = frozenset({"EQ", "BE", "BZ", "BL", "BT"})


def iter_weekdays(start: date, end: date):
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5:
            yield cursor
        cursor += timedelta(days=1)


def cache_path(root: Path, day: date) -> Path:
    return root / f"{day.year}" / f"cm{day.strftime('%d%b%Y').upper()}bhav.csv.zip"


def fetch_day(day: date, root: Path, client: httpx.Client) -> str:
    """Save the zip when the exchange returns one. Holidays stay absent."""
    target = cache_path(root, day)
    if target.exists() and target.stat().st_size > 0:
        return "cached"
    target.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    for url in equity_bhavcopy_urls(day):
        try:
            response = client.get(url)
        except httpx.HTTPError as exc:
            errors.append(exc.__class__.__name__)
            continue
        if response.status_code != 200 or not response.content:
            errors.append(str(response.status_code))
            continue
        payload = response.content
        if url.endswith(".csv") and not payload.startswith(b"PK"):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr(f"cm{day.strftime('%d%b%Y').upper()}bhav.csv", payload)
            payload = buffer.getvalue()
        if payload[:2] != b"PK":
            errors.append("not_zip")
            continue
        target.write_bytes(payload)
        return "downloaded"
    return "missing:" + ",".join(errors)


def fetch_range(root: Path, start: date, end: date, workers: int = 8) -> dict[str, int]:
    """Download cash bhavcopy zips. A holiday stays missing. Already-cached days are skipped."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    days = list(iter_weekdays(start, end))
    counts = {"cached": 0, "downloaded": 0, "missing": 0, "weekdays": len(days)}

    def one(day: date) -> str:
        with httpx.Client(headers=_BROWSER, timeout=40, follow_redirects=True) as client:
            return fetch_day(day, root, client)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, day) for day in days]
        done = 0
        for future in as_completed(futures):
            status = future.result()
            done += 1
            if status == "cached":
                counts["cached"] += 1
            elif status == "downloaded":
                counts["downloaded"] += 1
            else:
                counts["missing"] += 1
            if done % 200 == 0:
                print(f"bhav {done}/{len(days)} downloaded {counts['downloaded']} missing {counts['missing']}", flush=True)
    return counts


def parse_bhav_zip(path: Path) -> pd.DataFrame:
    archive = zipfile.ZipFile(path)
    frame = pd.read_csv(io.BytesIO(archive.read(archive.namelist()[0])))
    return parse_bhav_frame(frame)


def parse_bhav_frame(frame: pd.DataFrame) -> pd.DataFrame:
    columns = {str(column).strip().upper(): column for column in frame.columns}
    needed = ("SYMBOL", "SERIES", "OPEN", "HIGH", "LOW", "CLOSE")
    if any(name not in columns for name in needed):
        return pd.DataFrame(columns=["symbol", "series", "open", "high", "low", "close", "prev_close", "quantity", "turnover", "isin"])
    rows = []
    for record in frame.to_dict(orient="records"):
        series = str(record[columns["SERIES"]]).strip().upper()
        if series not in KEEP_SERIES:
            continue
        symbol = str(record[columns["SYMBOL"]]).strip().upper()
        if not symbol or symbol == "NAN":
            continue
        try:
            close = float(record[columns["CLOSE"]])
        except (TypeError, ValueError):
            continue
        if close != close or close <= 0:
            continue

        def _num(name: str, fallback: float) -> float:
            column = columns.get(name)
            if column is None:
                return fallback
            try:
                value = float(record[column])
            except (TypeError, ValueError):
                return fallback
            if value != value or value < 0:
                return fallback
            return value

        isin_col = columns.get("ISIN")
        isin = "" if isin_col is None else str(record[isin_col] or "").strip()
        rows.append(
            {
                "symbol": symbol,
                "series": series,
                "open": _num("OPEN", close),
                "high": _num("HIGH", close),
                "low": _num("LOW", close),
                "close": close,
                "prev_close": _num("PREVCLOSE", 0.0),
                "quantity": _num("TOTTRDQTY", 0.0),
                "turnover": _num("TOTTRDVAL", 0.0),
                "isin": isin,
            }
        )
    return pd.DataFrame(rows)
