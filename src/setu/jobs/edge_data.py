"""Download the tapes the pre-registered candidates are allowed to see.

Announcements and result filings stop at 2021-12-31. The untouched test is not fetched here.
A failed download stays a failure. Nothing in this module fills a missing figure.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd

from setu.data.universe import load_nifty200
from setu.data.xbrl import parse_xbrl
from setu.jobs.acquire import cache_dir
from setu.paths import data_dir
from setu.timeutil import IST, parse_ist

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}

ANN_START = date(2015, 12, 1)
ANN_END = date(2021, 12, 31)
STATEMENT_START = date(2014, 1, 1)
STATEMENT_END = date(2021, 12, 31)


def announcement_dir() -> Path:
    path = cache_dir() / "n200_ann_20151201_20211231"
    path.mkdir(parents=True, exist_ok=True)
    return path


def financial_dir() -> Path:
    path = cache_dir() / "n200_financials"
    path.mkdir(parents=True, exist_ok=True)
    return path


def xbrl_dir() -> Path:
    path = cache_dir() / "n200_xbrl"
    path.mkdir(parents=True, exist_ok=True)
    return path


def dividend_path() -> Path:
    return cache_dir() / "liquidbees_dividends.pkl"


def facts_path() -> Path:
    return cache_dir() / "n200_quarter_facts.pkl"


def manifest_path() -> Path:
    return cache_dir() / "n200_edge_manifest.json"


def prepare_edge_data(workers: int = 4) -> dict:
    """Resume from files already on disk. Writes a manifest only after the pass finishes."""
    listings = load_nifty200()
    dividends = _save_dividends()
    ann_errors = _fetch_announcements(listings)
    list_errors = _fetch_result_lists(listings)
    facts, xbrl_notes = _fetch_and_parse_xbrl(listings, workers)
    pd.to_pickle(facts, facts_path())
    manifest = {
        "complete": not ann_errors and not list_errors,
        "announcement_window": [ANN_START.isoformat(), ANN_END.isoformat()],
        "statement_window": [STATEMENT_START.isoformat(), STATEMENT_END.isoformat()],
        "symbols": len(listings),
        "announcement_errors": ann_errors,
        "financial_list_errors": list_errors,
        "dividend_rows": 0 if dividends is None else int(len(dividends)),
        "statements": len(facts),
        **xbrl_notes,
    }
    manifest_path().write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _save_dividends():
    if dividend_path().exists():
        return pd.read_pickle(dividend_path())
    import yfinance as yf

    dividends = yf.Ticker("LIQUIDBEES.NS").dividends
    nifty = yf.Ticker("NIFTYBEES.NS").dividends
    payload = {"LIQUIDBEES.NS": dividends, "NIFTYBEES.NS": nifty}
    pd.to_pickle(payload, dividend_path())
    return payload


def _fetch_announcements(listings) -> list[str]:
    errors = []
    source = "https://www.nseindia.com/api/corporate-announcements"
    with httpx.Client(headers=_HEADERS, timeout=60, follow_redirects=True) as client:
        for index, listing in enumerate(listings, start=1):
            target = announcement_dir() / f"{listing.symbol}.json"
            if target.exists() and target.stat().st_size > 2:
                continue
            print(f"announcements {index}/{len(listings)} {listing.symbol}", flush=True)
            url = (
                f"{source}?index=equities&symbol={listing.symbol}"
                f"&from_date={ANN_START.strftime('%d-%m-%Y')}&to_date={ANN_END.strftime('%d-%m-%Y')}"
            )
            response = _get(client, url)
            if response is None or response.status_code != 200:
                code = None if response is None else response.status_code
                errors.append(f"{listing.symbol}:http_{code}")
                continue
            try:
                payload = response.json()
            except json.JSONDecodeError:
                errors.append(f"{listing.symbol}:non_json")
                continue
            if not isinstance(payload, list):
                errors.append(f"{listing.symbol}:unexpected_payload")
                continue
            target.write_text(json.dumps(payload), encoding="utf-8")
            time.sleep(0.15)
    return errors


def _fetch_result_lists(listings) -> list[str]:
    errors = []
    source = "https://www.nseindia.com/api/corporates-financial-results"
    with httpx.Client(headers=_HEADERS, timeout=60, follow_redirects=True) as client:
        for index, listing in enumerate(listings, start=1):
            target = financial_dir() / f"{listing.symbol}.json"
            if target.exists() and target.stat().st_size > 2:
                continue
            print(f"financials {index}/{len(listings)} {listing.symbol}", flush=True)
            url = f"{source}?index=equities&symbol={listing.symbol}&period=Quarterly"
            response = _get(client, url)
            if response is None or response.status_code != 200:
                code = None if response is None else response.status_code
                errors.append(f"{listing.symbol}:http_{code}")
                continue
            try:
                payload = response.json()
            except json.JSONDecodeError:
                errors.append(f"{listing.symbol}:non_json")
                continue
            if not isinstance(payload, list):
                errors.append(f"{listing.symbol}:unexpected_payload")
                continue
            target.write_text(json.dumps(payload), encoding="utf-8")
            time.sleep(0.15)
    return errors


def _fetch_and_parse_xbrl(listings, workers: int) -> tuple[list[dict], dict]:
    from setu.data.financials import QuarterFact

    jobs = []
    missing_url = 0
    outside = 0
    for listing in listings:
        path = financial_dir() / f"{listing.symbol}.json"
        if not path.exists():
            continue
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        chosen = _select_rows(rows)
        missing_url += chosen["missing_url"]
        outside += chosen["outside"]
        for row in chosen["rows"]:
            jobs.append((listing.symbol, row))
    print(f"xbrl jobs {len(jobs)}", flush=True)
    facts: list[QuarterFact] = []
    failed = 0
    parsed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_one_xbrl, symbol, row) for symbol, row in jobs]
        for future in as_completed(futures):
            result = future.result()
            if result is None:
                failed += 1
                continue
            parsed += 1
            facts.append(result)
    notes = {
        "xbrl_jobs": len(jobs),
        "xbrl_parsed": parsed,
        "xbrl_failed": failed,
        "xbrl_missing_url_in_window": missing_url,
        "result_rows_outside_window_or_too_long": outside,
    }
    return [_fact_dict(row) for row in facts], notes


def _select_rows(rows: list) -> dict:
    kept = []
    missing_url = 0
    outside = 0
    consolidated_periods = set()
    usable = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        start = _dmy(row.get("fromDate"))
        end = _dmy(row.get("toDate"))
        published = parse_ist(str(row.get("broadCastDate") or ""))
        if start is None or end is None or published is None:
            outside += 1
            continue
        if (end - start) > timedelta(days=120):
            outside += 1
            continue
        if published.date() < STATEMENT_START or published.date() > STATEMENT_END:
            outside += 1
            continue
        url = str(row.get("xbrl") or "").strip()
        if not url.startswith("http") or url.rstrip("/").endswith("/-"):
            missing_url += 1
            continue
        item = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "published": published.isoformat(),
            "consolidated": str(row.get("consolidated") or ""),
            "url": url,
        }
        usable.append(item)
        if item["consolidated"].lower().startswith("consolidated"):
            consolidated_periods.add(item["end"])
    for item in usable:
        standalone = not item["consolidated"].lower().startswith("consolidated")
        if standalone and item["end"] in consolidated_periods:
            continue
        kept.append(item)
    return {"rows": kept, "missing_url": missing_url, "outside": outside}


def _one_xbrl(symbol: str, row: dict):
    url = row["url"]
    target = xbrl_dir() / f"{_safe(url)}.xml"
    text = target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
    if not text:
        with httpx.Client(headers=_HEADERS, timeout=60, follow_redirects=True) as client:
            response = _get(client, url)
        if response is None or response.status_code != 200 or b"<" not in response.content[:200]:
            return None
        text = response.text
        target.write_text(text, encoding="utf-8")
    return _parse_text(symbol, row, text)


def rebuild_quarter_facts() -> dict:
    """Parse XBRL files already on disk. Does not download, and does not touch the test window."""
    listings = load_nifty200()
    facts = []
    parsed = 0
    failed = 0
    missing = 0
    for listing in listings:
        path = financial_dir() / f"{listing.symbol}.json"
        if not path.exists():
            continue
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for row in _select_rows(rows)["rows"]:
            target = xbrl_dir() / f"{_safe(row['url'])}.xml"
            if not target.exists():
                missing += 1
                continue
            result = _parse_text(listing.symbol, row, target.read_text(encoding="utf-8", errors="replace"))
            if result is None:
                failed += 1
                continue
            parsed += 1
            facts.append(_fact_dict(result))
    pd.to_pickle(facts, facts_path())
    return {"parsed": parsed, "failed": failed, "missing_file": missing, "statements": len(facts)}


def _parse_text(symbol: str, row: dict, text: str):
    from setu.data.financials import QuarterFact

    start = date.fromisoformat(row["start"])
    end = date.fromisoformat(row["end"])
    figures = parse_xbrl(text, start, end)
    if figures is None or (figures.net_profit is None and figures.revenue is None):
        return None
    published = datetime.fromisoformat(row["published"])
    if published.tzinfo is None:
        published = published.replace(tzinfo=IST)
    return QuarterFact(
        symbol=symbol,
        published_at=published,
        period_start=figures.period_start or start,
        period_end=figures.period_end or end,
        consolidated=row["consolidated"].lower().startswith("consolidated"),
        revenue=figures.revenue,
        operating_profit=figures.operating_profit,
        operating_profit_line=figures.operating_profit_line,
        net_profit=figures.net_profit,
        eps=figures.eps,
        debt=figures.debt,
        operating_cash_flow=figures.operating_cash_flow,
        source_url=row["url"],
    )


def _fact_dict(row) -> dict:
    return {
        "symbol": row.symbol,
        "published_at": row.published_at.isoformat(),
        "period_start": row.period_start.isoformat(),
        "period_end": row.period_end.isoformat(),
        "consolidated": row.consolidated,
        "revenue": row.revenue,
        "operating_profit": row.operating_profit,
        "operating_profit_line": row.operating_profit_line,
        "net_profit": row.net_profit,
        "eps": row.eps,
        "debt": row.debt,
        "operating_cash_flow": row.operating_cash_flow,
        "source_url": row.source_url,
    }


def _get(client: httpx.Client, url: str):
    for attempt in range(3):
        try:
            response = client.get(url)
        except httpx.HTTPError:
            time.sleep(1.0 * (attempt + 1))
            continue
        if response.status_code in {403, 429, 503}:
            time.sleep(1.5 * (attempt + 1))
            continue
        return response
    return None


def _dmy(value) -> date | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip()[:11], "%d-%b-%Y").date()
    except ValueError:
        return None


def _safe(url: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in url)[-120:]
