"""NSE corporate-announcement archive. A failed month stays a failure.

The public JSON is the corpus. Attachment files are not downloaded.
BSE's announcement API is not called from this module; that refusal is recorded separately.
"""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

import httpx

from setu.data.bhavcopy import _BROWSER
from setu.events.questionnaire import event_record

_ENDPOINT = "https://www.nseindia.com/api/corporate-announcements"


def month_path(root: Path, year: int, month: int) -> Path:
    return root / f"{year:04d}" / f"{year:04d}-{month:02d}.jsonl"


def fetch_month(year: int, month: int, root: Path, pause_seconds: float = 0.4) -> dict:
    """Save one month of NSE announcement rows. An existing file is left as it is."""
    target = month_path(root, year, month)
    if target.exists() and target.stat().st_size > 0:
        count = sum(1 for _ in target.open(encoding="utf-8"))
        return {"year": year, "month": month, "status": "cached", "rows": count, "error": ""}
    start = date(year, month, 1)
    if month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, month + 1, 1).fromordinal(date(year, month + 1, 1).toordinal() - 1)
    params = {
        "index": "equities",
        "from_date": start.strftime("%d-%m-%Y"),
        "to_date": end.strftime("%d-%m-%Y"),
    }
    url = _ENDPOINT
    headers = {**_BROWSER, "Referer": "https://www.nseindia.com/"}
    time.sleep(pause_seconds)
    try:
        response = httpx.get(url, params=params, headers=headers, timeout=90, follow_redirects=True)
    except httpx.HTTPError as exc:
        return {"year": year, "month": month, "status": "failed", "rows": 0, "error": exc.__class__.__name__}
    if response.status_code != 200:
        return {"year": year, "month": month, "status": "failed", "rows": 0, "error": f"http_{response.status_code}"}
    try:
        payload = response.json()
    except json.JSONDecodeError:
        return {"year": year, "month": month, "status": "failed", "rows": 0, "error": "non_json"}
    if not isinstance(payload, list):
        return {"year": year, "month": month, "status": "failed", "rows": 0, "error": "unexpected_payload"}
    target.parent.mkdir(parents=True, exist_ok=True)
    kept = 0
    with target.open("w", encoding="utf-8") as handle:
        for row in payload:
            if not isinstance(row, dict) or not row.get("symbol") or not row.get("desc"):
                continue
            compact = {
                "symbol": row.get("symbol"),
                "desc": row.get("desc"),
                "an_dt": row.get("an_dt"),
                "sort_date": row.get("sort_date"),
                "sm_name": row.get("sm_name"),
                "sm_isin": row.get("sm_isin"),
                "seq_id": row.get("seq_id"),
                "attchmntFile": row.get("attchmntFile"),
            }
            handle.write(json.dumps(compact, ensure_ascii=False) + "\n")
            kept += 1
    return {"year": year, "month": month, "status": "downloaded", "rows": kept, "error": ""}


def label_announcement(row: dict) -> dict:
    """Ten questions for one NSE announcement. priced_in stays unknown."""
    when = row.get("sort_date") or row.get("an_dt")
    symbol = str(row.get("symbol") or "").strip()
    desc = str(row.get("desc") or "").strip()
    link = row.get("attchmntFile")
    return event_record(
        what=f"{symbol} {desc}".strip(),
        when_first_public=str(when) if when else None,
        primary_source="NSE corporate announcements JSON",
        is_new=None,
        materiality="not measured from the announcement subject",
        horizon="unknown",
        contradicting_evidence="not assessed",
        invalidation="the exchange withdraws or replaces this announcement",
        data_label="FACT",
        source_url=str(link) if link else _ENDPOINT,
    )


def summarise_corpus(root: Path) -> dict:
    """Count stored rows and label each one. A row that cannot be labelled is a failure."""
    by_year: dict[str, int] = {}
    labelled = 0
    failed = 0
    sample = []
    months = []
    if root.exists():
        for path in sorted(root.glob("*/*.jsonl")):
            rows = 0
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rows += 1
                try:
                    record = label_announcement(json.loads(line))
                except (json.JSONDecodeError, ValueError):
                    failed += 1
                    continue
                if record["priced_in"] != "unknown":
                    raise RuntimeError("priced_in was set from an announcement subject")
                labelled += 1
                year = path.parent.name
                by_year[year] = by_year.get(year, 0) + 1
                if len(sample) < 3:
                    sample.append({"what": record["what"], "when_first_public": record["when_first_public"], "data_label": record["data_label"]})
            months.append({"file": path.name, "rows": rows})
    return {
        "source": _ENDPOINT,
        "rows_labelled": labelled,
        "rows_failed": failed,
        "priced_in_unknown": labelled,
        "by_year": by_year,
        "months": months,
        "sample": sample,
        "data_label": "FACT",
    }
