from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from urllib.parse import urlencode

import httpx

from setu.timeutil import parse_ist, utcnow

_BROWSER = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en;q=0.9",
}


@dataclass
class RawAnnouncement:
    source: str
    source_rank: str
    source_url: str
    source_id: str
    symbol: str | None
    isin: str | None
    company_name: str | None
    exchange: str
    published_at: datetime | None
    title: str
    body: str
    raw: dict
    label: str = "MARKET"


@dataclass
class FetchResult:
    source: str
    ok: bool
    error: str | None
    announcements: list[RawAnnouncement] = field(default_factory=list)
    fetched_at: datetime = field(default_factory=utcnow)
    endpoint: str = ""


class EventSource(Protocol):
    name: str

    def fetch(self, symbol: str | None, start: datetime, end: datetime) -> FetchResult: ...


class NseAnnouncementSource:
    """Official NSE corporate-announcements JSON.

    Homepage requests from this environment often receive HTTP 403 from the CDN,
    while the announcements endpoint responds to a normal browser User-Agent.
    A non-JSON or blocked response is returned as a failed fetch, never as filings.
    """

    name = "nse"
    endpoint = "https://www.nseindia.com/api/corporate-announcements"

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def fetch(self, symbol: str | None, start: datetime, end: datetime) -> FetchResult:
        params = {
            "index": "equities",
            "from_date": start.strftime("%d-%m-%Y"),
            "to_date": end.strftime("%d-%m-%Y"),
        }
        if symbol:
            params["symbol"] = symbol
        url = f"{self.endpoint}?{urlencode(params)}"
        headers = {**_BROWSER, "Referer": "https://www.nseindia.com/"}
        try:
            response = httpx.get(url, headers=headers, timeout=self.timeout, follow_redirects=True)
        except httpx.HTTPError as exc:
            return FetchResult(self.name, False, f"http_error:{exc.__class__.__name__}", endpoint=url)
        if response.status_code != 200:
            return FetchResult(self.name, False, f"http_{response.status_code}", endpoint=url)
        try:
            payload = response.json()
        except json.JSONDecodeError:
            return FetchResult(self.name, False, "non_json_response", endpoint=url)
        rows = _nse_rows(payload)
        if rows is None:
            return FetchResult(self.name, False, "unexpected_payload", endpoint=url)
        announcements = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            published = parse_ist(str(row.get("sort_date") or row.get("an_dt") or ""))
            seq = str(row.get("seq_id") or "")
            sym = row.get("symbol")
            announcements.append(
                RawAnnouncement(
                    source="nse",
                    source_rank="exchange_filing",
                    source_url=str(row.get("attchmntFile") or url),
                    source_id=f"nse:{seq}" if seq else f"nse:{sym}:{row.get('sort_date')}:{row.get('desc')}",
                    symbol=str(sym) if sym else None,
                    isin=str(row["sm_isin"]) if row.get("sm_isin") else None,
                    company_name=str(row["sm_name"]) if row.get("sm_name") else None,
                    exchange="NSE",
                    published_at=published,
                    title=str(row.get("desc") or row.get("subject") or "Announcement"),
                    body=str(row.get("attchmntText") or ""),
                    raw={k: row.get(k) for k in ("desc", "attchmntText", "sort_date", "seq_id", "symbol", "sm_isin")},
                )
            )
        return FetchResult(self.name, True, None, announcements, endpoint=url)


class BseAnnouncementSource:
    """BSE AnnGetData / AnnSubCategoryGetData.

    As of 19 October 2026, api.bseindia.com answered HTTP 403 from this environment.
    The parser is still the live path: a blocked response is an error, and fixture
    records are never substituted inside this method.
    """

    name = "bse"
    endpoint = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def fetch(self, symbol: str | None, start: datetime, end: datetime, scrip_code: str = "") -> FetchResult:
        # BSE's parameter is a numeric scrip code. A symbol is not guessed into one.
        params = {
            "pageno": 1,
            "strCat": "-1",
            "strPrevDate": start.strftime("%Y%m%d"),
            "strScrip": scrip_code,
            "strSearch": "P",
            "strToDate": end.strftime("%Y%m%d"),
            "strType": "C",
            "subcategory": "-1",
        }
        url = f"{self.endpoint}?{urlencode(params)}"
        headers = {**_BROWSER, "Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com"}
        try:
            response = httpx.get(url, headers=headers, timeout=self.timeout, follow_redirects=True)
        except httpx.HTTPError as exc:
            return FetchResult(self.name, False, f"http_error:{exc.__class__.__name__}", endpoint=url)
        if response.status_code != 200:
            return FetchResult(self.name, False, f"http_{response.status_code}", endpoint=url)
        try:
            payload = response.json()
        except json.JSONDecodeError:
            return FetchResult(self.name, False, "non_json_response", endpoint=url)
        return FetchResult(self.name, True, None, parse_bse_payload(payload, url), endpoint=url)


def parse_bse_payload(payload: object, endpoint: str) -> list[RawAnnouncement]:
    """Parse the Table/Table1 shape used by BSE's announcement API."""
    if isinstance(payload, dict):
        rows = payload.get("Table") or payload.get("Table1") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        return []
    announcements: list[RawAnnouncement] = []
    for row in rows:
        if not isinstance(row, dict) or "NEWSSUB" not in row and "HEADLINE" not in row and "NEWSID" not in row:
            continue
        published = parse_ist(str(row.get("DT_TM") or row.get("NEWS_DT") or ""))
        news_id = str(row.get("NEWSID") or "")
        attachment = str(row.get("ATTACHMENTNAME") or "")
        url = str(row.get("NSURL") or "")
        if not url and attachment:
            url = f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{attachment}"
        announcements.append(
            RawAnnouncement(
                source="bse",
                source_rank="exchange_filing",
                source_url=url or endpoint,
                source_id=f"bse:{news_id}" if news_id else f"bse:{row.get('SCRIP_CD')}:{row.get('DT_TM')}",
                symbol=str(row["SCRIP_CD"]) if row.get("SCRIP_CD") else None,
                isin=str(row["ISIN"]) if row.get("ISIN") else None,
                company_name=None,
                exchange="BSE",
                published_at=published,
                title=str(row.get("NEWSSUB") or row.get("HEADLINE") or "Announcement"),
                body=str(row.get("HEADLINE") or row.get("MORE") or ""),
                raw={k: row.get(k) for k in ("NEWSID", "SCRIP_CD", "NEWSSUB", "HEADLINE", "DT_TM", "ISIN")},
            )
        )
    return announcements


def _nse_rows(payload: object) -> list | None:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        if isinstance(payload.get("data"), list):
            return payload["data"]
        nifty = payload.get("NIFTY")
        if isinstance(nifty, dict) and isinstance(nifty.get("data"), list):
            return nifty["data"]
    return None
