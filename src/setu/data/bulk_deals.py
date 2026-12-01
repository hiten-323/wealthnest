"""NSE bulk and block deals, plus a BSE attempt.

The historical file is the report-detail CSV, not the older HTML shell at
`/api/historical/bulk-deals`. A month that does not return a CSV is recorded
and is not filled in.
"""

from __future__ import annotations

import csv
import io
import json
import time
from datetime import date
from pathlib import Path

import httpx

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REPORT_URL = "https://www.nseindia.com/report-detail/display-bulk-and-block-deals"
CSV_URL = "https://www.nseindia.com/api/historicalOR/bulk-block-short-deals"
BULK = "bulk_deals"
BLOCK = "block_deals"
_MONTHS = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}


def cache_root(cache) -> Path:
    path = Path(cache) / "nse_bulk_block"
    path.mkdir(parents=True, exist_ok=True)
    return path


def month_path(cache, deal_type: str, day: date) -> Path:
    folder = cache_root(cache) / deal_type
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{day.year:04d}-{day.month:02d}.csv"


def iter_months(start: date, end: date):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield date(year, month, 1)
        month += 1
        if month == 13:
            month = 1
            year += 1


def month_end(day: date) -> date:
    if day.month == 12:
        return date(day.year, 12, 31)
    return date(day.year, day.month + 1, 1).fromordinal(date(day.year, day.month + 1, 1).toordinal() - 1)


def parse_nse_date(text: str) -> date | None:
    parts = str(text or "").strip().split("-")
    if len(parts) != 3:
        return None
    month = _MONTHS.get(parts[1].strip().upper()[:3])
    if month is None:
        return None
    try:
        return date(int(parts[2]), month, int(parts[0]))
    except ValueError:
        return None


def _number(text: str) -> float | None:
    cleaned = str(text or "").strip().replace(",", "").replace(" ", "")
    if cleaned in {"", "-", "NA", "NIL"}:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if value != value:
        return None
    return value


def _column(row: dict[str, str], *needles: str) -> str:
    for key, value in row.items():
        lowered = key.lower()
        if all(needle in lowered for needle in needles):
            return value
    return ""


def parse_deals_csv(text: str, deal_type: str) -> list[dict]:
    """One dict per data row. Indian digit grouping is removed. A header-only file is empty."""
    sample = text.lstrip("\ufeff")
    if "date" not in sample[:400].lower():
        return []
    reader = csv.DictReader(io.StringIO(sample))
    rows = []
    for raw in reader:
        item = {str(key or "").strip(): str(value or "").strip() for key, value in raw.items() if key}
        stamp = parse_nse_date(_column(item, "date"))
        symbol = _column(item, "symbol").upper().replace(" ", "")
        side_text = _column(item, "buy", "sell").strip().lower()
        if side_text in {"b", "buy"} or side_text.startswith("buy"):
            side = "buy"
        elif side_text in {"s", "sell"} or side_text.startswith("sell"):
            side = "sell"
        else:
            side = ""
        quantity = _number(_column(item, "quantity"))
        price = _number(_column(item, "price"))
        if stamp is None or not symbol or side not in {"buy", "sell"} or quantity is None or price is None:
            continue
        if quantity < 0 or price <= 0:
            continue
        rows.append(
            {
                "date": stamp,
                "symbol": symbol,
                "client_name": _column(item, "client"),
                "side": side,
                "quantity": quantity,
                "price": price,
                "security_name": _column(item, "security"),
                "remarks": _column(item, "remark"),
                "deal_type": deal_type,
            }
        )
    return rows


def _looks_like_csv(content: bytes) -> bool:
    head = content[:250].lstrip(b"\xef\xbb\xbf").lower()
    return b"date" in head and b"symbol" in head and b"<html" not in head


def _client() -> httpx.Client:
    client = httpx.Client(
        headers={"User-Agent": _UA, "Accept": "*/*"},
        timeout=httpx.Timeout(60, connect=20),
        follow_redirects=True,
    )
    client.get(REPORT_URL)
    return client


def _api_headers() -> dict[str, str]:
    return {
        "User-Agent": _UA,
        "Accept": "*/*",
        "Referer": REPORT_URL,
        "X-Requested-With": "XMLHttpRequest",
    }


def fetch_month(cache, deal_type: str, day: date, client: httpx.Client) -> str:
    target = month_path(cache, deal_type, day)
    if target.exists() and _looks_like_csv(target.read_bytes()[:300]):
        return "cached"
    end = month_end(day)
    query = (
        f"{CSV_URL}?optionType={deal_type}"
        f"&from={day.strftime('%d-%m-%Y')}&to={end.strftime('%d-%m-%Y')}&csv=true"
    )
    try:
        response = client.get(query, headers=_api_headers())
    except httpx.HTTPError as exc:
        return exc.__class__.__name__
    if response.status_code != 200 or not _looks_like_csv(response.content):
        return f"missing:{response.status_code}:{len(response.content)}"
    target.write_bytes(response.content)
    return "downloaded"


def fetch_history(cache, start: date, end: date, pause_seconds: float = 0.45) -> dict:
    """Monthly chunks. The session is warmed on the report page, not the homepage."""
    notes = {"bulk_deals": [], "block_deals": [], "pause_seconds": pause_seconds}
    client = _client()
    try:
        calls = 0
        for deal_type in (BULK, BLOCK):
            for day in iter_months(start, end):
                if calls and calls % 40 == 0:
                    client.close()
                    client = _client()
                status = fetch_month(cache, deal_type, day, client)
                if status.startswith("missing"):
                    client.close()
                    time.sleep(1.5)
                    client = _client()
                    status = fetch_month(cache, deal_type, day, client)
                notes[deal_type].append({"month": day.isoformat()[:7], "status": status})
                calls += 1
                if calls % 12 == 0:
                    print(f"deals {deal_type} {day.isoformat()[:7]} {status}", flush=True)
                time.sleep(pause_seconds)
    finally:
        client.close()
    return notes


def load_deals(cache, start: date, end: date) -> tuple[list[dict], dict]:
    rows: list[dict] = []
    coverage = {}
    for deal_type in (BULK, BLOCK):
        months = 0
        failed = 0
        parsed_rows = 0
        first = None
        last = None
        for day in iter_months(start, end):
            path = month_path(cache, deal_type, day)
            months += 1
            if not path.exists() or not _looks_like_csv(path.read_bytes()[:300]):
                failed += 1
                continue
            parsed = parse_deals_csv(path.read_text(encoding="utf-8-sig", errors="replace"), deal_type)
            parsed_rows += len(parsed)
            for row in parsed:
                if start <= row["date"] <= end:
                    rows.append(row)
                    if first is None or row["date"] < first:
                        first = row["date"]
                    if last is None or row["date"] > last:
                        last = row["date"]
        coverage[deal_type] = {
            "months_requested": months,
            "months_missing": failed,
            "rows": parsed_rows,
            "first_date": None if first is None else first.isoformat(),
            "last_date": None if last is None else last.isoformat(),
        }
    return rows, coverage


def probe_bse(cache, start: date = date(2021, 1, 1), end: date = date(2021, 1, 8)) -> dict:
    """One short window. A 403 is the result. Rows are not invented."""
    folder = Path(cache) / "bse_bulk"
    folder.mkdir(parents=True, exist_ok=True)
    headers = {
        "User-Agent": _UA,
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.bseindia.com",
        "Referer": "https://www.bseindia.com/",
    }
    attempts = []
    urls = [
        (
            "https://api.bseindia.com/BseIndiaAPI/api/BulkDeal/w"
            f"?flag=1&fromdate={start.strftime('%Y%m%d')}&todate={end.strftime('%Y%m%d')}"
        ),
        (
            "https://api.bseindia.com/BseIndiaAPI/api/BulkDeal/w"
            f"?flag=1&fromdate={start.strftime('%d/%m/%Y')}&todate={end.strftime('%d/%m/%Y')}"
        ),
    ]
    with httpx.Client(headers=headers, timeout=40, follow_redirects=True) as client:
        try:
            home = client.get("https://www.bseindia.com/")
            attempts.append({"url": "https://www.bseindia.com/", "status": home.status_code, "bytes": len(home.content)})
        except httpx.HTTPError as exc:
            attempts.append({"url": "https://www.bseindia.com/", "error": exc.__class__.__name__})
        for url in urls:
            try:
                response = client.get(url)
            except httpx.HTTPError as exc:
                attempts.append({"url": url, "error": exc.__class__.__name__})
                continue
            body = response.content[:400]
            kind = "json" if body.lstrip().startswith((b"{", b"[")) else "other"
            attempts.append({"url": url, "status": response.status_code, "bytes": len(response.content), "kind": kind})
            if response.status_code == 200 and kind == "json":
                target = folder / f"{start.isoformat()}_{end.isoformat()}.json"
                target.write_bytes(response.content)
                break
            time.sleep(0.5)
    notes = {"attempts": attempts, "rows": 0}
    saved = list(folder.glob("*.json"))
    if saved:
        try:
            payload = json.loads(saved[0].read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = None
        notes["rows"] = _count_bse_rows(payload)
        notes["saved"] = saved[0].name
    (folder / "probe.json").write_text(json.dumps(notes, indent=2), encoding="utf-8")
    return notes


def _count_bse_rows(payload) -> int:
    if isinstance(payload, list):
        return len(payload)
    if isinstance(payload, dict):
        for key in ("Table", "data", "Data"):
            value = payload.get(key)
            if isinstance(value, list):
                return len(value)
    return 0
