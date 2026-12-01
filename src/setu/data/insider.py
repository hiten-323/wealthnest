"""NSE PIT and SAST disclosures through the validation window.

The PIT JSON is the exchange table. When a row links an XBRL file, that file is
read and its transaction blocks replace the table economics. SAST Reg 29 rows
carry share counts; the sample form did not carry a rupee amount, so value is
share count times the previous raw close and the PDF is opened for rows that
clear the materiality screen.
"""

from __future__ import annotations

import io
import json
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path

import httpx

from setu.timeutil import IST, parse_ist

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nseindia.com/",
}
PIT_URL = "https://www.nseindia.com/api/corporates-pit"
SAST_URL = "https://www.nseindia.com/api/corporate-sast-reg29"
PUBLISHED_THROUGH = date(2021, 12, 31)


def pit_dir(cache) -> Path:
    path = Path(cache) / "nse_pit"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sast_dir(cache) -> Path:
    path = Path(cache) / "nse_sast_reg29"
    path.mkdir(parents=True, exist_ok=True)
    return path


def xbrl_dir(cache) -> Path:
    path = Path(cache) / "nse_pit_xbrl"
    path.mkdir(parents=True, exist_ok=True)
    return path


def fetch_disclosure_tables(cache, years: range) -> dict:
    """Download year files that are not already on disk. A failed year is recorded."""
    notes = {"pit": [], "sast": []}
    with httpx.Client(headers=_HEADERS, timeout=httpx.Timeout(180, connect=20), follow_redirects=True) as client:
        try:
            client.get("https://www.nseindia.com/companies-listing/corporate-filings-insider-trading")
        except httpx.HTTPError:
            pass
        for year in years:
            for kind, url, folder in (
                ("pit", PIT_URL, pit_dir(cache)),
                ("sast", SAST_URL, sast_dir(cache)),
            ):
                target = folder / f"{year}.json"
                if target.exists() and target.stat().st_size > 50:
                    notes[kind].append({"year": year, "cached": True, "bytes": target.stat().st_size})
                    continue
                start = date(year, 1, 1)
                end = date(year, 12, 31)
                if end > PUBLISHED_THROUGH:
                    end = PUBLISHED_THROUGH
                if start > PUBLISHED_THROUGH:
                    continue
                query = (
                    f"{url}?index=equities&from_date={start.strftime('%d-%m-%Y')}"
                    f"&to_date={end.strftime('%d-%m-%Y')}"
                )
                try:
                    response = client.get(query)
                except httpx.HTTPError as exc:
                    notes[kind].append({"year": year, "error": exc.__class__.__name__})
                    continue
                if response.status_code != 200 or "json" not in response.headers.get("content-type", ""):
                    notes[kind].append({"year": year, "status": response.status_code, "bytes": len(response.content)})
                    continue
                target.write_bytes(response.content)
                rows = response.json().get("data") or []
                notes[kind].append({"year": year, "rows": len(rows), "bytes": target.stat().st_size})
                print(f"{kind} {year} {len(rows)}", flush=True)
    return notes


def load_table(folder: Path) -> list[dict]:
    rows = []
    if not folder.exists():
        return rows
    for path in sorted(folder.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        rows.extend(payload.get("data") or [])
    return rows


def parse_insider_xbrl(xml_text: str) -> list[dict]:
    """One dict per transaction context. Company-level facts are copied onto each."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    grouped: dict[str, dict[str, str]] = {}
    for element in root.iter():
        context = element.attrib.get("contextRef")
        if not context or element.text is None or not str(element.text).strip():
            continue
        grouped.setdefault(context, {})[element.tag.split("}")[-1]] = element.text.strip()
    shared = {}
    transactions = []
    for facts in grouped.values():
        if "SecuritiesAcquiredOrDisposedTransactionType" in facts or "ModeOfAcquisitionOrDisposal" in facts:
            transactions.append(facts)
        else:
            shared.update(facts)
    for facts in transactions:
        for key, value in shared.items():
            facts.setdefault(key, value)
    return transactions


def fetch_xbrl(cache, url: str, client: httpx.Client | None = None) -> str | None:
    if not url or not str(url).startswith("http"):
        return None
    name = str(url).rstrip("/").split("/")[-1]
    target = xbrl_dir(cache) / name
    if target.exists() and target.stat().st_size > 100:
        return target.read_text(encoding="utf-8", errors="replace")
    own = client is None
    http = client or httpx.Client(headers=_HEADERS, timeout=30, follow_redirects=True)
    try:
        response = http.get(url)
    except httpx.HTTPError:
        return None
    finally:
        if own:
            http.close()
    if response.status_code != 200 or b"<" not in response.content[:200]:
        return None
    target.write_bytes(response.content)
    return response.text


def fetch_xbrl_many(cache, urls: list[str], workers: int = 8) -> dict:
    """Download XBRL URLs that are not already cached. A failed file stays missing."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    unique: list[str] = []
    seen: set[str] = set()
    collisions = 0
    names: dict[str, str] = {}
    for url in urls:
        if not url or not str(url).startswith("http"):
            continue
        text = str(url).split("?")[0]
        name = text.rstrip("/").split("/")[-1]
        if not name or "/" in name or name in {".", ".."}:
            continue
        prior = names.get(name)
        if prior is not None and prior != text:
            collisions += 1
            continue
        names[name] = text
        if text not in seen:
            seen.add(text)
            unique.append(text)
    folder = xbrl_dir(cache)
    pending = []
    cached = 0
    for url in unique:
        name = url.rstrip("/").split("/")[-1]
        target = folder / name
        if target.exists() and target.stat().st_size > 100:
            cached += 1
        else:
            pending.append(url)
    counts = {"unique": len(unique), "cached": cached, "downloaded": 0, "failed": 0, "name_collisions": collisions}

    def one(url: str) -> bool:
        with httpx.Client(headers=_HEADERS, timeout=40, follow_redirects=True) as client:
            return fetch_xbrl(cache, url, client) is not None

    if not pending:
        return counts
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, url) for url in pending]
        for future in as_completed(futures):
            done += 1
            try:
                ok = bool(future.result())
            except Exception:
                ok = False
            if ok:
                counts["downloaded"] += 1
            else:
                counts["failed"] += 1
            if done % 250 == 0:
                print(
                    f"xbrl {done}/{len(pending)} downloaded {counts['downloaded']} failed {counts['failed']}",
                    flush=True,
                )
    return counts


def pdf_text_from_zip(content: bytes) -> str | None:
    if content[:4] == b"%PDF":
        return _pdf_bytes(content)
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        return None
    parts = []
    for name in archive.namelist():
        if not name.lower().endswith(".pdf"):
            continue
        try:
            text = _pdf_bytes(archive.read(name))
        except Exception:
            continue
        if text:
            parts.append(text)
    text = "\n".join(parts).strip()
    return text or None


def _pdf_bytes(content: bytes) -> str | None:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception:
        return None
    parts = [page.extract_text() or "" for page in reader.pages]
    text = "\n".join(parts).strip()
    return text or None


def share_count_in_text(text: str, shares: float) -> bool:
    """True when the disclosed share count appears as its own number."""
    import re

    if shares is None or shares <= 0 or abs(shares - round(shares)) > 1e-6:
        return False
    token = str(int(round(shares)))
    # Commas are grouping marks. Spaces stay, so a following percent does not glue onto the count.
    stripped = text.replace(",", "")
    return re.search(rf"(?<!\d){re.escape(token)}(?!\d)", stripped) is not None


def broadcast_time(text: str | None) -> datetime | None:
    if not text:
        return None
    cleaned = text.replace(",", " ").replace("  ", " ").strip()
    parsed = parse_ist(cleaned)
    if parsed is not None:
        return parsed
    # "31-Jan-2020 19-30"
    try:
        naive = datetime.strptime(cleaned, "%d-%b-%Y %H-%M")
    except ValueError:
        return None
    return naive.replace(tzinfo=IST)


def _num(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if text in {"", "-", "NA", "NIL", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _is_equity(text: str | None) -> bool:
    lowered = (text or "").lower()
    if "equity" not in lowered and "share" not in lowered:
        return False
    if any(word in lowered for word in ("warrant", "debenture", "derivative", "convertible", "preference")):
        return False
    return True
