"""Download pre-XBRL NSE result pages and turn them into point-in-time statements.

Pages already saved are not fetched again. A page that does not parse stays a failure.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from pathlib import Path

import httpx
import pandas as pd

from setu.data.legacy_results import parse_legacy_results
from setu.jobs.acquire import cache_dir
from setu.jobs.edge_data import financial_dir
from setu.timeutil import IST, parse_ist

PUBLISHED_THROUGH = date(2021, 12, 31)


def legacy_html_dir() -> Path:
    path = cache_dir() / "n200_legacy_html"
    path.mkdir(parents=True, exist_ok=True)
    return path


def legacy_facts_path() -> Path:
    return cache_dir() / "n200_legacy_facts.pkl"


def fetch_legacy_financials(workers: int = 8) -> dict:
    jobs = _jobs()
    downloaded, errors = _download(jobs, workers)
    facts, notes = _parse(jobs)
    pd.to_pickle(facts, legacy_facts_path())
    notes.update({"urls": len(jobs), "downloaded_now": downloaded, "download_errors": errors[:30], "download_error_count": len(errors)})
    return notes


def _jobs() -> list[dict]:
    jobs = []
    seen = set()
    for path in sorted(financial_dir().glob("*.json")):
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            published = parse_ist(str(row.get("broadCastDate") or row.get("filingDate") or ""))
            start = _dmy(row.get("fromDate"))
            end = _dmy(row.get("toDate"))
            if published is None or start is None or end is None:
                continue
            if published.date() > PUBLISHED_THROUGH or (end - start).days > 120:
                continue
            xbrl = str(row.get("xbrl") or "").strip()
            if xbrl.startswith("http") and not xbrl.rstrip("/").endswith("/-"):
                continue
            url = str(row.get("resultDetailedDataLink") or "").strip()
            if not url.startswith("http") or url in seen:
                continue
            seen.add(url)
            jobs.append(
                {
                    "symbol": path.stem,
                    "url": url,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "published": published.isoformat(),
                    "consolidated": str(row.get("consolidated") or "").lower().startswith("consolidated"),
                }
            )
    return jobs


def _download(jobs: list[dict], workers: int) -> tuple[int, list[str]]:
    pending = [job for job in jobs if not _html_path(job["url"]).exists()]
    errors: list[str] = []
    done = 0
    print(f"legacy html pending {len(pending)} of {len(jobs)}", flush=True)

    def one(job: dict) -> str | None:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"}
        try:
            response = httpx.get(job["url"], headers=headers, timeout=httpx.Timeout(20.0, connect=10.0), follow_redirects=True)
        except httpx.HTTPError as exc:
            return f"{job['symbol']}:{exc.__class__.__name__}"
        if response.status_code != 200 or b"<" not in response.content[:400]:
            return f"{job['symbol']}:http_{response.status_code}"
        _html_path(job["url"]).write_bytes(response.content)
        return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, job) for job in pending]
        for index, future in enumerate(as_completed(futures), start=1):
            error = future.result()
            if error:
                errors.append(error)
            else:
                done += 1
            if index % 500 == 0:
                print(f"legacy html {index}/{len(pending)} ok={done} errors={len(errors)}", flush=True)
    return done, errors


def _parse(jobs: list[dict]) -> tuple[list[dict], dict]:
    parsed = []
    missing = 0
    failed = 0
    period_mismatch = 0
    for job in jobs:
        path = _html_path(job["url"])
        if not path.exists():
            missing += 1
            continue
        figures = parse_legacy_results(path.read_text(encoding="utf-8", errors="replace"))
        if figures is None:
            failed += 1
            continue
        ended = figures["period_ended"]
        if ended is not None and ended.isoformat() != job["end"]:
            period_mismatch += 1
            continue
        published = datetime.fromisoformat(job["published"])
        if published.tzinfo is None:
            published = published.replace(tzinfo=IST)
        parsed.append(
            {
                "symbol": job["symbol"],
                "published_at": published.isoformat(),
                "period_start": job["start"],
                "period_end": job["end"],
                "consolidated": job["consolidated"],
                "revenue": figures["revenue"],
                "operating_profit": None,
                "operating_profit_line": "",
                "net_profit": figures["net_profit"],
                "eps": figures["eps"],
                "debt": None,
                "operating_cash_flow": None,
                "source_url": job["url"],
                "source": "nse_legacy_html",
            }
        )
    kept = _prefer_consolidated(parsed)
    dates = [row["published_at"] for row in kept]
    notes = {
        "parsed_pages": len(parsed),
        "statements_after_preferring_consolidated": len(kept),
        "missing_file": missing,
        "unparsed": failed,
        "period_mismatch": period_mismatch,
        "first_published": min(dates) if dates else None,
        "last_published": max(dates) if dates else None,
        "symbols": len({row["symbol"] for row in kept}),
        "with_revenue": sum(1 for row in kept if row["revenue"] is not None),
        "with_net_profit": sum(1 for row in kept if row["net_profit"] is not None),
    }
    return kept, notes


def _prefer_consolidated(rows: list[dict]) -> list[dict]:
    consolidated_periods = {(row["symbol"], row["period_end"]) for row in rows if row["consolidated"]}
    kept = []
    for row in rows:
        if not row["consolidated"] and (row["symbol"], row["period_end"]) in consolidated_periods:
            continue
        kept.append(row)
    return kept


def _html_path(url: str) -> Path:
    name = "".join(ch if ch.isalnum() else "_" for ch in url)[-140:]
    return legacy_html_dir() / f"{name}.html"


def _dmy(value) -> date | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip()[:11], "%d-%b-%Y").date()
    except ValueError:
        return None
