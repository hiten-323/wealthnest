"""Download the free tapes for the institutional search. Nothing here is invented.

Stops at 2021-12-31. The untouched window is not requested.
"""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pandas as pd

from setu.data.amc_portfolios import AMC_PAGES, portfolio_dir, spreadsheet_links
from setu.data.bhav_history import fetch_range
from setu.data.bulk_deals import fetch_history, probe_bse
from setu.data.insider import fetch_disclosure_tables, fetch_xbrl_many, load_table, pit_dir
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_data import dividend_path
from setu.strategy.candidates import TEST_START, VALIDATION_END
from setu.strategy.round3 import BUYER_CATEGORIES

_BHAV_START = date(2015, 1, 1)
_DEAL_START = date(2010, 1, 1)
_MARKET_START = date(2014, 1, 1)
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def coverage_path() -> Path:
    return cache_dir() / "institutional_coverage.json"


def screened_xbrl_urls(rows: list[dict]) -> list[str]:
    """Market-purchase buys that link an XBRL file. This is the set the last run omitted when uncached."""
    urls = []
    for row in rows:
        category = str(row.get("personCategory") or "").strip().lower()
        mode = str(row.get("acqMode") or "").strip().lower()
        side = str(row.get("tdpTransactionType") or "").strip().lower()
        url = row.get("xbrl")
        if not url:
            continue
        if category not in BUYER_CATEGORIES or "market purchase" not in mode or side not in {"buy", "acquisition"}:
            continue
        urls.append(str(url))
    return urls


def fetch_deals() -> dict:
    return fetch_history(cache_dir(), _DEAL_START, VALIDATION_END, pause_seconds=0.45)


def fetch_bhav() -> dict:
    return fetch_range(cache_dir() / "nse_bhav_cm", _BHAV_START, VALIDATION_END, workers=8)


def fetch_disclosures() -> dict:
    tables = fetch_disclosure_tables(cache_dir(), range(2015, 2022))
    urls = screened_xbrl_urls(load_table(pit_dir(cache_dir())))
    xbrl = fetch_xbrl_many(cache_dir(), urls, workers=8)
    return {"tables": tables, "xbrl_urls": len(urls), "xbrl": xbrl}


def fetch_market() -> dict:
    import yfinance as yf

    end = TEST_START.isoformat()
    notes = {}
    nifty = _yahoo_ohlc("^NSEI", _MARKET_START.isoformat(), end)
    liquid = _yahoo_ohlc("LIQUIDBEES.NS", _MARKET_START.isoformat(), end)
    nifty = _crop(nifty)
    liquid = _crop(liquid)
    pd.to_pickle(nifty, cache_dir() / "nifty_2014_2021.pkl")
    pd.to_pickle(liquid, cache_dir() / "liquidbees_2014_2021.pkl")
    ticker = yf.Ticker("LIQUIDBEES.NS")
    dividends = ticker.dividends
    raw = 0 if dividends is None else int(len(dividends))
    if dividends is not None and len(dividends):
        dividends.index = [_as_date(value) for value in dividends.index]
        dividends = dividends[dividends.index < TEST_START]
        dividends = dividends.groupby(level=0).sum().sort_index()
    payload = {"LIQUIDBEES.NS": dividends if dividends is not None else pd.Series(dtype="float64")}
    pd.to_pickle(payload, dividend_path())
    notes["nifty_rows"] = int(len(nifty))
    notes["nifty_first"] = None if nifty.empty else str(nifty.index[0])
    notes["nifty_last"] = None if nifty.empty else str(nifty.index[-1])
    notes["liquid_rows"] = int(len(liquid))
    notes["liquid_first"] = None if liquid.empty else str(liquid.index[0])
    notes["liquid_last"] = None if liquid.empty else str(liquid.index[-1])
    notes["dividend_rows_from_vendor"] = raw
    notes["dividend_rows_through_2021"] = 0 if dividends is None else int(len(dividends))
    return notes


def fetch_amc() -> dict:
    root = portfolio_dir(cache_dir())
    notes = {}
    headers = {"User-Agent": _UA, "Accept": "text/html,application/xhtml+xml,*/*"}
    with httpx.Client(headers=headers, timeout=40, follow_redirects=True) as client:
        for amc, pages in AMC_PAGES.items():
            record = {"pages": [], "files": 0, "downloaded": 0, "failed": 0, "links": 0}
            links: list[str] = []
            for url in pages:
                try:
                    response = client.get(url)
                except httpx.HTTPError as exc:
                    record["pages"].append({"url": url, "error": exc.__class__.__name__})
                    continue
                record["pages"].append({"url": url, "status": response.status_code, "bytes": len(response.content)})
                if response.status_code == 200 and "html" in response.headers.get("content-type", "text/html"):
                    links.extend(spreadsheet_links(response.text, str(response.url)))
                time.sleep(0.4)
            unique = list(dict.fromkeys(links))
            record["links"] = len(unique)
            folder = root / amc
            folder.mkdir(parents=True, exist_ok=True)
            for link in unique:
                name = urlparse(link).path.rstrip("/").split("/")[-1]
                if not name or _after_validation(name):
                    continue
                target = folder / name
                record["files"] += 1
                if target.exists() and target.stat().st_size > 200:
                    continue
                try:
                    response = client.get(link)
                except httpx.HTTPError:
                    record["failed"] += 1
                    continue
                content = response.content
                if response.status_code != 200 or len(content) < 200 or content[:1] == b"<":
                    record["failed"] += 1
                    continue
                target.write_bytes(content)
                record["downloaded"] += 1
                time.sleep(0.4)
            notes[amc] = record
            print(f"amc {amc} links {record['links']} downloaded {record['downloaded']}", flush=True)
    return notes


def _after_validation(name: str) -> bool:
    from setu.data.amc_portfolios import month_from_filename

    month = month_from_filename(name)
    return month is not None and month >= TEST_START


def _as_date(value):
    if isinstance(value, date) and not hasattr(value, "hour"):
        return value
    if hasattr(value, "date"):
        return value.date()
    return value


def _crop(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    frame = frame.copy()
    frame.index = [_as_date(value) for value in frame.index]
    frame = frame[frame.index < TEST_START]
    return frame[~pd.Index(frame.index).duplicated(keep="last")].sort_index()


def _yahoo_ohlc(ticker: str, start: str, end: str) -> pd.DataFrame:
    import yfinance as yf

    frame = yf.download(ticker, start=start, end=end, auto_adjust=False, progress=False, threads=False)
    if frame is None or len(frame) == 0:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    if isinstance(frame.columns, pd.MultiIndex):
        level0 = [str(value).lower() for value in frame.columns.get_level_values(0)]
        if "close" in level0:
            frame.columns = frame.columns.get_level_values(0)
        else:
            frame.columns = frame.columns.get_level_values(-1)
    frame = frame.rename(columns={column: str(column).strip().lower().replace(" ", "_") for column in frame.columns})
    keep = [name for name in ("open", "high", "low", "close", "volume") if name in frame.columns]
    return frame.loc[:, keep].dropna(subset=["close"])


def write_coverage(extra: dict) -> None:
    import fcntl

    path = coverage_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        raw = handle.read()
        try:
            current = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            current = {}
        current.update(extra)
        handle.seek(0)
        handle.truncate()
        handle.write(json.dumps(current, indent=2, default=str))
        handle.flush()
        fcntl.flock(handle, fcntl.LOCK_UN)


def main(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Download free institutional tapes through 2021")
    parser.add_argument("--deals", action="store_true")
    parser.add_argument("--bhav", action="store_true")
    parser.add_argument("--disclosures", action="store_true")
    parser.add_argument("--market", action="store_true")
    parser.add_argument("--amc", action="store_true")
    parser.add_argument("--sbi", action="store_true")
    parser.add_argument("--bse", action="store_true")
    args = parser.parse_args(argv)
    if args.deals:
        notes = fetch_deals()
        write_coverage({"deals": _deal_summary(notes)})
    if args.bhav:
        write_coverage({"bhav": fetch_bhav()})
    if args.disclosures:
        write_coverage({"disclosures": fetch_disclosures()})
    if args.market:
        write_coverage({"market": fetch_market()})
    if args.bse:
        write_coverage({"bse": probe_bse(cache_dir())})
    if args.amc:
        write_coverage({"amc": fetch_amc()})
    if args.sbi:
        write_coverage({"sbi": fetch_sbi()})


def fetch_sbi() -> dict:
    """SBI monthly scheme workbooks. A month with no file stays empty."""
    import re

    folder = portfolio_dir(cache_dir()) / "sbi"
    folder.mkdir(parents=True, exist_ok=True)
    headers = {
        "User-Agent": _UA,
        "Accept": "text/html,application/json,*/*",
        "Content-Type": "application/json;charset=utf-8",
        "Referer": "https://www.sbimf.com/portfolios",
        "Origin": "https://www.sbimf.com",
    }
    endpoint = "https://www.sbimf.com/ajaxcall/CMS/GetSchemePortfolioSheets"
    names = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    notes = {"months": [], "downloaded": 0, "cached": 0, "failed": 0, "empty": 0}
    with httpx.Client(headers=headers, timeout=90, follow_redirects=True) as client:
        client.get("https://www.sbimf.com/portfolios")
        for year in range(2010, 2022):
            for month_index, month in enumerate(names, start=1):
                if date(year, month_index, 1) >= TEST_START:
                    continue
                try:
                    response = client.post(endpoint, json={"FundId": 0, "PSYear": str(year), "PSMonth": month, "PSFrequency": "Monthly"})
                except httpx.HTTPError as exc:
                    notes["months"].append({"month": f"{year}-{month_index:02d}", "error": exc.__class__.__name__})
                    notes["failed"] += 1
                    continue
                links = re.findall(r"""href\s*=\s*["']([^"']+)["']""", response.text, flags=re.I)
                chosen = _sbi_files(links)
                record = {"month": f"{year}-{month_index:02d}", "status": response.status_code, "files": len(chosen)}
                if not chosen:
                    notes["empty"] += 1
                for link in chosen:
                    name = link.split("?")[0].rstrip("/").split("/")[-1]
                    target = folder / f"{year}-{month_index:02d}-{name}"
                    if target.exists() and target.stat().st_size > 500:
                        notes["cached"] += 1
                        continue
                    try:
                        payload = client.get(link)
                    except httpx.HTTPError:
                        notes["failed"] += 1
                        continue
                    if payload.status_code != 200 or len(payload.content) < 500 or payload.content[:1] == b"<":
                        notes["failed"] += 1
                        continue
                    target.write_bytes(payload.content)
                    notes["downloaded"] += 1
                    time.sleep(0.3)
                notes["months"].append(record)
                if month_index == 12:
                    print(f"sbi {year} downloaded {notes['downloaded']} empty_months {notes['empty']}", flush=True)
                time.sleep(0.25)
    return {"downloaded": notes["downloaded"], "cached": notes["cached"], "failed": notes["failed"], "empty_months": notes["empty"], "months": notes["months"]}


def _sbi_files(links: list[str]) -> list[str]:
    unique = []
    seen = set()
    for link in links:
        if ".xls" not in link.lower():
            continue
        key = link.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        unique.append(link)
    names = [(link, link.split("?")[0].lower()) for link in unique]
    consolidated = [link for link, name in names if "all-scheme" in name]
    if consolidated:
        return consolidated
    earlier = [link for link, name in names if "equity-and-debt" in name and "portfolio" in name]
    if earlier:
        return earlier
    return [link for link, _name in names]


def _deal_summary(notes: dict) -> dict:
    summary = {}
    for key in ("bulk_deals", "block_deals"):
        rows = notes.get(key) or []
        summary[key] = {
            "months": len(rows),
            "downloaded": sum(1 for row in rows if row["status"] == "downloaded"),
            "cached": sum(1 for row in rows if row["status"] == "cached"),
            "failed": sum(1 for row in rows if row["status"] not in {"downloaded", "cached"}),
            "first_failure": next((row for row in rows if row["status"] not in {"downloaded", "cached"}), None),
        }
    return summary


if __name__ == "__main__":
    main()
