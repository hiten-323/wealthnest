"""What this machine holds, and what it does not. Status is not a licence grant."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Feed:
    feed_id: str
    source: str
    frequency: str
    delay: str
    licence: str
    coverage: str
    status: str
    blocker: str


FEEDS: tuple[Feed, ...] = (
    Feed("nse_bhavcopy", "nsearchives.nseindia.com equity bhavcopy", "daily", "end_of_day", "public_archive", "2014-07-01 to 2021-12-31, 1845 zip files, 114 weekdays absent", "held", ""),
    Feed(
        "nse_delivery",
        "nsearchives.nseindia.com equities MTO",
        "daily",
        "end_of_day",
        "public_archive",
        "2014-07-01 to 2021-12-31, 1850 files, 109 weekdays absent",
        "held",
        "",
    ),
    Feed(
        "nse_announcements",
        "www.nseindia.com/api/corporate-announcements",
        "daily",
        "exchange_timestamp",
        "public_exchange_json",
        "2016-01 through 2026-11, 1329218 subject rows, 0 failed months",
        "held",
        "",
    ),
    Feed("nse_pit_sast", "NSE PIT and SAST JSON, XBRL, PDF", "event", "delayed", "public_filing", "2015-2021", "held", ""),
    Feed("nse_bulk_block", "NSE report-detail bulk and block CSV", "monthly", "delayed", "public_archive", "2010-01 to 2021-12", "held", ""),
    Feed("amfi_nav", "AMFI NAV history and NAVAll", "daily", "published_after_close", "public_nav", "direct plans 119063, 103734, and overnight 119110", "held", ""),
    Feed("yahoo_daily", "Yahoo Finance via yfinance", "daily", "vendor", "vendor_terms_not_an_exchange_licence", "cropped through 2021-12-31 for the gate", "held", ""),
    Feed("sbi_ppfas_portfolios", "SBI portfolio API and PPFAS disclosure files", "monthly", "disclosure_modelled_as_the_10th", "public_workbook", "SBI and PPFAS with the gaps in the institutional report", "held", ""),
    Feed("bse_announcements", "api.bseindia.com AnnGetData and AnnSubCategoryGetData", "unknown", "unknown", "public_exchange_json", "none", "blocked", "HTTP 403 Access Denied, including after www.bseindia.com returned 200 and set cookies. Zero rows stored."),
    Feed("bse_bulk", "api.bseindia.com BulkDeal", "unknown", "unknown", "public_exchange_json", "none", "blocked", "HTTP 403 Access Denied. Zero rows stored."),
    Feed("angelone_smartapi", "Angel One SmartAPI", "intraday_quotes_and_historical_candles", "live_stream_and_api", "broker_account_api_terms_pending_verification", "NSE cash-equity/index market data; user-owned account only", "blocked", "Provider selected; API app credentials and owner-authorised connection test are still required. No data has been fetched."),
    Feed("intraday", "none", "intraday", "real_time", "no_licence", "none", "blocked", "No verified intraday subscription has been connected. No paid provider has been authorised."),
    Feed("index_membership_before_2017_11_13", "NSE index archives", "daily", "delayed", "not_retrieved", "earliest local file 2017-11-13", "blocked", "Earlier constituent files were not published to this machine."),
    Feed("amc_equity_books_other", "AMC monthly portfolio pages", "monthly", "unknown", "not_retrieved", "zero parsed equity rows", "blocked", "ICICI Pru, HDFC, Nippon, Kotak, Axis, Aditya Birla, UTI, Mirae, Franklin, Motilal, Tata, and Edelweiss did not yield a parseable equity history."),
    Feed("ratings_pledge_vendor", "none", "unknown", "unknown", "no_licence", "none", "blocked", "No ratings, pledge, or auditor vendor was purchased."),
    Feed("broker_market_data", "Zerodha Kite Connect and Upstox", "real_time", "real_time", "not_subscribed", "dry-run adapters only", "blocked", "Dry-run adapters send no order. Kite Connect at ₹500 a month was not subscribed. No broker session was opened."),
)


def held_feeds() -> tuple[Feed, ...]:
    return tuple(feed for feed in FEEDS if feed.status == "held")


def blocked_feeds() -> tuple[Feed, ...]:
    return tuple(feed for feed in FEEDS if feed.status == "blocked")


def catalogue_problems() -> list[str]:
    """A held feed needs a source, a clock, and a licence note. A blocked feed needs a blocker."""
    problems: list[str] = []
    for feed in FEEDS:
        if not feed.source or not feed.frequency or not feed.delay or not feed.licence:
            problems.append(f"{feed.feed_id}:missing_attribution")
        if feed.status == "held" and feed.blocker:
            problems.append(f"{feed.feed_id}:held_feed_has_a_blocker")
        if feed.status == "blocked" and not feed.blocker:
            problems.append(f"{feed.feed_id}:blocked_without_reason")
        if feed.status not in {"held", "blocked"}:
            problems.append(f"{feed.feed_id}:unknown_status")
    return problems
