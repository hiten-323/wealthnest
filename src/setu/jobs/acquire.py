from __future__ import annotations

import json
import logging
import time
from datetime import date, timedelta
from pathlib import Path

logger = logging.getLogger("setu.acquire")

import pandas as pd

from setu.backtest.engine import BTEvent, SymbolMeta
from setu.data.feeds import BseAnnouncementSource, NseAnnouncementSource, RawAnnouncement
from setu.data.market import YFinanceProvider
from setu.data.universe import Listing, load_nifty50
from setu.events.classify import classify_text
from setu.events.dedupe import DetectedEvent, dedupe
from setu.paths import data_dir
from setu.quant.adjust import CorporateAction
from setu.timeutil import IST, utcnow


def symbol_meta(listings: list[Listing] | None = None) -> dict[str, SymbolMeta]:
    rows = listings if listings is not None else load_nifty50()
    return {row.symbol: SymbolMeta(row.symbol, row.isin, row.sector, row.name) for row in rows}


def cache_dir() -> Path:
    path = data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_prices(start: date, end: date, refresh: bool = False) -> dict:
    """Download Yahoo daily bars. Cached locally after a successful fetch. Not an exchange file."""
    listings = load_nifty50()
    tickers = [row.yfinance_symbol for row in listings]
    index = ["^NSEI", "^CNXIT", "^CNXAUTO", "^CNXFMCG", "^CNXMETAL", "^CNXENERGY"]
    path = cache_dir() / f"prices_{start.isoformat()}_{end.isoformat()}.pkl"
    if path.exists() and not refresh:
        payload = pd.read_pickle(path)
        payload["notes"] = list(payload.get("notes", [])) + [f"Loaded cached Yahoo bars from {path.name}."]
        return payload
    provider = YFinanceProvider()
    fetched = provider.fetch(tickers + index, start, end)
    by_yahoo = fetched.bars
    bars: dict[str, pd.DataFrame] = {}
    actions: dict[str, list[CorporateAction]] = {}
    for row in listings:
        frame = by_yahoo.get(row.yfinance_symbol)
        if frame is not None:
            bars[row.symbol] = frame
            actions[row.symbol] = [
                CorporateAction(ex_date=action.ex_date, factor=action.factor, kind=action.kind, symbol=row.symbol)
                for action in fetched.actions.get(row.yfinance_symbol, [])
            ]
    notes = [
        "Prices are Yahoo Finance daily bars (vendor), fetched "
        f"{fetched.fetched_at.isoformat()} from {fetched.source_url}. They are not NSE settlement files.",
        "The instrument file is the Nifty 50 list retrieved 2026-10-19 from nsearchives.nseindia.com. It is current membership, so a backtest has survivorship bias.",
    ]
    notes.extend(fetched.errors)
    payload = {
        "bars": bars,
        "actions": actions,
        "benchmark": by_yahoo.get("^NSEI", pd.DataFrame()),
        "sector_bars": {
            "Information Technology": by_yahoo.get("^CNXIT"),
            "Automobile and Auto Components": by_yahoo.get("^CNXAUTO"),
            "Fast Moving Consumer Goods": by_yahoo.get("^CNXFMCG"),
            "Metals & Mining": by_yahoo.get("^CNXMETAL"),
            "Oil Gas & Consumable Fuels": by_yahoo.get("^CNXENERGY"),
        },
        "meta": symbol_meta(listings),
        "listings": listings,
        "notes": notes,
        "errors": fetched.errors,
    }
    if bars and not payload["benchmark"].empty:
        pd.to_pickle(payload, path)
    return payload


def load_announcements(start: date, end: date, refresh: bool = False, pause: float = 0.25) -> dict:
    """Fetch NSE filings per constituent. BSE is attempted once and recorded if the CDN refuses."""
    listings = load_nifty50()
    folder = cache_dir() / "nse_announcements"
    folder.mkdir(parents=True, exist_ok=True)
    source = NseAnnouncementSource()
    rows: list[RawAnnouncement] = []
    errors: list[str] = []
    start_dt = pd.Timestamp(start, tz=IST).to_pydatetime()
    end_dt = pd.Timestamp(end, tz=IST).to_pydatetime()
    for listing in listings:
        cache = folder / f"{listing.symbol}.json"
        if cache.exists() and not refresh:
            payload = json.loads(cache.read_text())
            rows.extend(_in_window(_from_cache(payload), start_dt, end_dt))
            continue
        logger.info("nse announcements %s", listing.symbol)
        result = source.fetch(listing.symbol, start_dt, end_dt)
        if not result.ok:
            errors.append(f"nse:{listing.symbol}:{result.error}")
            time.sleep(pause)
            continue
        cache.write_text(json.dumps([_dump(row) for row in result.announcements]), encoding="utf-8")
        rows.extend(_in_window(result.announcements, start_dt, end_dt))
        time.sleep(pause)
    bse = BseAnnouncementSource().fetch(None, start_dt, end_dt, scrip_code="")
    bse_note = "BSE announcement fetch succeeded." if bse.ok else f"BSE announcement fetch failed ({bse.error}). No BSE filings were invented."
    by_symbol = {row.symbol: row for row in listings}
    by_isin = {row.isin: row.symbol for row in listings}
    detected = []
    for row in rows:
        if row.published_at is None:
            continue
        listing = by_symbol.get(row.symbol) if row.symbol in by_symbol else None
        if listing is None and row.isin in by_isin:
            listing = by_symbol[by_isin[row.isin]]
        if listing is None:
            continue
        classification = classify_text(row.title, row.body, row.title)
        detected.append(
            DetectedEvent(
                company_key=listing.isin,
                symbol=listing.symbol,
                isin=listing.isin,
                event_type=classification.event_type,
                title=row.title,
                body=row.body,
                published_at=row.published_at,
                source=row.source,
                source_rank=row.source_rank,
                source_url=row.source_url,
                source_id=row.source_id,
                exchange="NSE",
                order_value_inr=classification.order_value_inr,
                raw=row.raw,
            )
        )
    outcomes = dedupe(detected)
    bt_events = [
        BTEvent(
            symbol=item.event.symbol or "",
            event_type=item.event.event_type,
            published_at=item.event.published_at,
            source_rank=item.event.source_rank,
            source_url=item.event.source_url,
            fingerprint=item.fingerprint,
            title=item.event.title,
            order_value_inr=item.event.order_value_inr,
            sufficient_source=True,
            social_only=False,
        )
        for item in outcomes
        if item.signals and item.event.published_at is not None
    ]
    return {
        "detected": detected,
        "events": bt_events,
        "errors": errors,
        "notes": [
            f"NSE announcements requested {start.isoformat()} to {end.isoformat()} for {len(listings)} symbols. Rows held: {len(rows)}.",
            "Announcement text is the exchange description and attachment blurb, not a parsed PDF.",
            bse_note,
            f"Fetched at {utcnow().isoformat()}.",
        ],
        "bse_ok": bse.ok,
    }


def _in_window(rows: list[RawAnnouncement], start: object, end: object) -> list[RawAnnouncement]:
    kept = []
    for row in rows:
        if row.published_at is None:
            continue
        if row.published_at >= start and row.published_at <= end:
            kept.append(row)
    return kept


def _dump(row: RawAnnouncement) -> dict:
    return {
        "source": row.source,
        "source_rank": row.source_rank,
        "source_url": row.source_url,
        "source_id": row.source_id,
        "symbol": row.symbol,
        "isin": row.isin,
        "company_name": row.company_name,
        "exchange": row.exchange,
        "published_at": None if row.published_at is None else row.published_at.isoformat(),
        "title": row.title,
        "body": row.body,
        "raw": row.raw,
        "label": row.label,
    }


def _from_cache(payload: list[dict]) -> list[RawAnnouncement]:
    rows = []
    for item in payload:
        published = item.get("published_at")
        rows.append(
            RawAnnouncement(
                source=item["source"],
                source_rank=item["source_rank"],
                source_url=item["source_url"],
                source_id=item["source_id"],
                symbol=item.get("symbol"),
                isin=item.get("isin"),
                company_name=item.get("company_name"),
                exchange=item.get("exchange") or "NSE",
                published_at=None if not published else pd.Timestamp(published).to_pydatetime(),
                title=item.get("title") or "",
                body=item.get("body") or "",
                raw=item.get("raw") or {},
                label=item.get("label") or "MARKET",
            )
        )
    return rows


def default_window(years: int = 2) -> tuple[date, date]:
    end = date.today() + timedelta(days=1)
    start = date(end.year - years, 1, 1)
    return start, end
