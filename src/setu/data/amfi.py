"""AMFI historical NAVs for a handful of scheme codes.

The portal file covers every scheme. Only the requested codes are kept.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd

_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx"
_NAVALL = "https://www.amfiindia.com/spages/NAVAll.txt"
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"}


def nav_path(cache) -> Path:
    return Path(cache) / "amfi_navs.pkl"


def fetch_navs(cache, scheme_codes: tuple[int, ...], start: date, end: date) -> pd.DataFrame:
    """Return columns scheme, day, nav. Cached rows are reused."""
    target = nav_path(cache)
    have = pd.DataFrame(columns=["scheme", "day", "nav"])
    if target.exists():
        have = pd.read_pickle(target)
    wanted = set(scheme_codes)
    frames = [have] if not have.empty else []
    missing_years: dict[int, list[int]] = {code: list(range(start.year, end.year + 1)) for code in scheme_codes}
    if not have.empty:
        for scheme, group in have.groupby("scheme"):
            code = int(scheme)
            if code not in wanted:
                continue
            present = set(int(day.year) for day in group["day"])
            missing_years[code] = [year for year in range(start.year, end.year + 1) if year not in present]
    years = sorted({year for holes in missing_years.values() for year in holes})
    missing = [code for code, holes in missing_years.items() if holes]
    if missing and years:
        downloaded = _download_years(set(missing), years, start, end)
        if not downloaded.empty:
            frames.append(downloaded)
    if not frames:
        return have
    combined = pd.concat(frames, ignore_index=True)
    combined = combined.drop_duplicates(["scheme", "day"], keep="last").sort_values(["scheme", "day"])
    combined.to_pickle(target)
    return combined[combined["scheme"].isin(list(wanted))].reset_index(drop=True)


def _download(codes: set[int], start: date, end: date) -> pd.DataFrame:
    return _download_years(codes, list(range(start.year, end.year + 1)), start, end)


def _download_years(codes: set[int], years: list[int], start: date, end: date) -> pd.DataFrame:
    rows = []
    spans = []
    for year in years:
        cursor = max(date(year, 1, 1), start)
        chunk_end = min(date(year, 12, 31), end)
        if cursor <= chunk_end:
            spans.extend(_quarters(cursor, chunk_end))
    # A full-year file of every scheme is large enough to time out. Quarters stay readable.
    with httpx.Client(headers=_HEADERS, timeout=httpx.Timeout(180, connect=20), follow_redirects=True) as client:
        for cursor, chunk_end in spans:
            query = f"{_URL}?frmdt={cursor.strftime('%d-%b-%Y')}&todt={chunk_end.strftime('%d-%b-%Y')}"
            print(f"amfi {cursor.isoformat()} {chunk_end.isoformat()}", flush=True)
            response = None
            for _attempt in range(2):
                try:
                    response = client.get(query)
                    break
                except httpx.HTTPError as exc:
                    print(f"amfi error {exc.__class__.__name__}", flush=True)
                    response = None
            if response is None or response.status_code != 200:
                status = None if response is None else response.status_code
                print(f"amfi http {status}", flush=True)
                continue
            rows.extend(_keep(response.text, codes))
    return pd.DataFrame(rows)


def _quarters(start: date, end: date) -> list[tuple[date, date]]:
    spans = []
    cursor = start
    while cursor <= end:
        quarter_month = ((cursor.month - 1) // 3 + 1) * 3
        if quarter_month == 12:
            chunk_end = date(cursor.year, 12, 31)
        else:
            chunk_end = date(cursor.year, quarter_month + 1, 1) - timedelta(days=1)
        if chunk_end > end:
            chunk_end = end
        spans.append((cursor, chunk_end))
        cursor = chunk_end + timedelta(days=1)
    return spans


class AmfiFetchError(RuntimeError):
    pass


def parse_nav_history(text: str, scheme_codes: set[int] | tuple[int, ...]) -> list[dict]:
    """Parse an AMFI history file or a NAVAll file.

    Both layouts put the NAV in field 7 and the date in the last field.
    History: code; name; plan; option; isin; isin2; nav; date
    NAVAll: code; isin; isin2; name; plan; option; nav; date
    """
    return _keep(text, set(scheme_codes))


def _keep(text: str, codes: set[int]) -> list[dict]:
    rows = []
    for line in text.splitlines():
        parts = line.split(";")
        if len(parts) < 8 or not parts[0].isdigit():
            continue
        scheme = int(parts[0])
        if scheme not in codes:
            continue
        nav = _nav(parts[6] if len(parts) > 6 else parts[-2])
        day = _day(parts[-1])
        # Historical file columns: code; name; plan; option; isin; isin2; nav; date
        if nav is None or day is None:
            nav, day = _pair(parts)
        if nav is None or day is None or nav <= 0:
            continue
        rows.append({"scheme": scheme, "day": day, "nav": nav})
    return rows


def _nav(text: str) -> float | None:
    try:
        value = float(str(text).strip())
    except ValueError:
        return None
    return value


def _day(text: str) -> date | None:
    cleaned = str(text).strip()
    for pattern in ("%d-%b-%Y", "%d-%B-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, pattern).date()
        except ValueError:
            continue
    return None


def _pair(parts: list[str]) -> tuple[float | None, date | None]:
    day = _day(parts[-1])
    nav = None
    for part in reversed(parts[:-1]):
        nav = _nav(part)
        if nav is not None and nav > 0:
            break
    return nav, day


def fetch_range(cache, scheme_codes: tuple[int, ...], start: date, end: date) -> pd.DataFrame:
    """A short NAV window kept apart from the validation cache."""
    target = Path(cache) / "amfi_recent.pkl"
    have = pd.read_pickle(target) if target.exists() else pd.DataFrame(columns=["scheme", "day", "nav"])
    wanted = set(scheme_codes)
    covered = set()
    if not have.empty:
        for scheme, group in have.groupby("scheme"):
            if int(scheme) in wanted and group["day"].min() <= start and group["day"].max() >= end:
                covered.add(int(scheme))
    missing = {code for code in scheme_codes if code not in covered}
    frames = [have] if not have.empty else []
    if missing:
        downloaded = _download(missing, start, end)
        if not downloaded.empty:
            frames.append(downloaded)
    if not frames:
        return have
    combined = pd.concat(frames, ignore_index=True)
    combined = combined.drop_duplicates(["scheme", "day"], keep="last").sort_values(["scheme", "day"])
    combined.to_pickle(target)
    return combined[combined["scheme"].isin(list(wanted))].reset_index(drop=True)


def fetch_navall(scheme_codes: set[int] | tuple[int, ...]) -> list[dict]:
    """Latest published NAV file. This is separate from the historical portal."""
    with httpx.Client(headers=_HEADERS, timeout=httpx.Timeout(60, connect=20), follow_redirects=True) as client:
        try:
            response = client.get(_NAVALL)
        except httpx.HTTPError as exc:
            raise AmfiFetchError(f"navall:{exc.__class__.__name__}") from exc
    if response.status_code != 200 or not response.text.strip():
        raise AmfiFetchError(f"navall_http:{response.status_code}")
    return parse_nav_history(response.text, scheme_codes)


def fetch_recent(cache, scheme_codes: tuple[int, ...], start: date, end: date) -> pd.DataFrame:
    """Short NAV window for the paper job. Raises AmfiFetchError when a download was required and failed."""
    target = Path(cache) / "amfi_recent.pkl"
    have = pd.read_pickle(target) if target.exists() else pd.DataFrame(columns=["scheme", "day", "nav"])
    wanted = set(scheme_codes)
    covered: set[int] = set()
    if not have.empty:
        for scheme, group in have.groupby("scheme"):
            if int(scheme) in wanted and group["day"].min() <= start and group["day"].max() >= end:
                covered.add(int(scheme))
    missing = {code for code in scheme_codes if code not in covered}
    frames = [have] if not have.empty else []
    if missing:
        frames.append(_download_strict(missing, start, end))
    if not frames:
        raise AmfiFetchError("no_nav_frame")
    combined = pd.concat(frames, ignore_index=True)
    combined = combined.drop_duplicates(["scheme", "day"], keep="last").sort_values(["scheme", "day"])
    target.parent.mkdir(parents=True, exist_ok=True)
    combined.to_pickle(target)
    out = combined[combined["scheme"].isin(list(wanted))].reset_index(drop=True)
    if out.empty:
        raise AmfiFetchError("no_nav_rows")
    return out


def _download_strict(codes: set[int], start: date, end: date) -> pd.DataFrame:
    rows: list[dict] = []
    spans = _quarters(start, end)
    failures = 0
    with httpx.Client(headers=_HEADERS, timeout=httpx.Timeout(180, connect=20), follow_redirects=True) as client:
        for cursor, chunk_end in spans:
            query = f"{_URL}?frmdt={cursor.strftime('%d-%b-%Y')}&todt={chunk_end.strftime('%d-%b-%Y')}"
            try:
                response = client.get(query)
            except httpx.HTTPError:
                failures += 1
                continue
            if response.status_code != 200:
                failures += 1
                continue
            rows.extend(_keep(response.text, codes))
    if not rows:
        raise AmfiFetchError(f"amfi_download_failed spans={len(spans)} failures={failures}")
    return pd.DataFrame(rows)


def series_for(frame: pd.DataFrame, scheme: int) -> pd.Series:
    rows = frame[frame["scheme"] == scheme].drop_duplicates("day").sort_values("day")
    if rows.empty:
        return pd.Series(dtype="float64")
    out = pd.Series(rows["nav"].to_numpy(dtype="float64"), index=list(rows["day"]))
    return out[~pd.Index(out.index).duplicated(keep="last")].sort_index()
