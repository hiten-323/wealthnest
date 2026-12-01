"""Compare vendor closes with an NSE equity bhavcopy. A failed download is a failed check."""

from __future__ import annotations

import io
import zipfile
from datetime import date

import httpx
import pandas as pd

_BROWSER = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.nseindia.com/",
}


def equity_bhavcopy_urls(day: date) -> list[str]:
    month = day.strftime("%b").upper()
    stamp = day.strftime("%d%b%Y").upper()
    compact = day.strftime("%d%m%Y")
    root = "https://nsearchives.nseindia.com/content/historical/EQUITIES"
    return [
        f"{root}/{day.year}/{month}/cm{stamp}bhav.csv.zip",
        f"{root}/{day.year}/{month}/sec_bhavdata_full_{compact}.csv",
    ]


def futures_bhavcopy_urls(day: date) -> list[str]:
    month = day.strftime("%b").upper()
    stamp = day.strftime("%d%b%Y").upper()
    root = "https://nsearchives.nseindia.com/content/historical/DERIVATIVES"
    return [f"{root}/{day.year}/{month}/fo{stamp}bhav.csv.zip"]


def fetch_equity_closes(day: date, timeout: float = 30.0) -> tuple[dict[str, float], str]:
    """Return EQ-series closes and the URL that worked. An empty dict means nothing was read."""
    ohlc, url = fetch_equity_ohlc(day, timeout=timeout)
    return {symbol: row["close"] for symbol, row in ohlc.items()}, url


def fetch_equity_ohlc(day: date, timeout: float = 30.0) -> tuple[dict[str, dict[str, float]], str]:
    """Return EQ-series open, high, low, and close. An empty dict means nothing was read."""
    errors: list[str] = []
    for url in equity_bhavcopy_urls(day):
        try:
            response = httpx.get(url, headers=_BROWSER, timeout=timeout, follow_redirects=True)
        except httpx.HTTPError as exc:
            errors.append(f"{url} {exc.__class__.__name__}")
            continue
        if response.status_code != 200:
            errors.append(f"{url} http_{response.status_code}")
            continue
        frame = _frame_from_bytes(response.content, url)
        if frame is None:
            errors.append(f"{url} unreadable")
            continue
        rows = _eq_ohlc(frame)
        if rows:
            return rows, url
        errors.append(f"{url} no_eq_rows")
    return {}, "; ".join(errors)


def compare_closes(vendor: dict[str, float], official: dict[str, float], tolerance: float = 0.005) -> dict[str, object]:
    compared = 0
    mismatches = []
    for symbol, official_close in official.items():
        if symbol not in vendor or official_close <= 0:
            continue
        compared += 1
        gap = abs(vendor[symbol] - official_close) / official_close
        if gap > tolerance:
            mismatches.append({"symbol": symbol, "vendor": vendor[symbol], "bhavcopy": official_close, "gap": gap})
    return {"compared": compared, "mismatches": mismatches}


def _frame_from_bytes(content: bytes, url: str) -> pd.DataFrame | None:
    try:
        if url.endswith(".zip") or content[:2] == b"PK":
            archive = zipfile.ZipFile(io.BytesIO(content))
            name = archive.namelist()[0]
            content = archive.read(name)
        text = content.decode("utf-8", errors="replace")
        return pd.read_csv(io.StringIO(text))
    except Exception:
        return None


def _eq_ohlc(frame: pd.DataFrame) -> dict[str, dict[str, float]]:
    columns = {column.strip().upper(): column for column in frame.columns}
    symbol_col = columns.get("SYMBOL")
    close_col = columns.get("CLOSE") or columns.get("CLOSE_PRICE")
    if symbol_col is None or close_col is None:
        return {}
    open_col = columns.get("OPEN") or columns.get("OPEN_PRICE")
    high_col = columns.get("HIGH") or columns.get("HIGH_PRICE")
    low_col = columns.get("LOW") or columns.get("LOW_PRICE")
    series_col = columns.get("SERIES")
    rows: dict[str, dict[str, float]] = {}
    for _, row in frame.iterrows():
        if series_col is not None and str(row[series_col]).strip().upper() not in {"EQ", "NAN"}:
            continue
        symbol = str(row[symbol_col]).strip().upper()
        try:
            close = float(row[close_col])
        except (TypeError, ValueError):
            continue
        def _field(column, fallback):
            if column is None:
                return fallback
            try:
                value = float(row[column])
            except (TypeError, ValueError):
                return fallback
            return value if value > 0 else fallback
        rows[symbol] = {
            "open": _field(open_col, close),
            "high": _field(high_col, close),
            "low": _field(low_col, close),
            "close": close,
        }
    return rows


def udiff_cash_url(day: date, exchange: str) -> str:
    """Current cash-market bhavcopy. The older EQUITIES zip is not published for 2026 sessions."""
    stamp = day.strftime("%Y%m%d")
    if exchange == "NSE":
        return f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{stamp}_F_0000.csv.zip"
    if exchange == "BSE":
        return f"https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{stamp}_F_0000.CSV"
    raise ValueError(f"Unsupported exchange: {exchange}")


def parse_udiff_cash(frame: pd.DataFrame, exchange: str) -> list[dict]:
    """One row per instrument on a UDiFF cash bhavcopy. Prices are the file's own prints."""
    columns = {str(column).strip(): column for column in frame.columns}

    def pick(*names: str):
        for name in names:
            if name in columns:
                return columns[name]
        return None

    symbol_c = pick("TckrSymb", "SYMBOL")
    close_c = pick("ClsPric", "CLOSE", "CLOSE_PRICE")
    if symbol_c is None or close_c is None:
        return []
    open_c = pick("OpnPric", "OPEN", "OPEN_PRICE")
    high_c = pick("HghPric", "HIGH", "HIGH_PRICE")
    low_c = pick("LwPric", "LOW", "LOW_PRICE")
    prev_c = pick("PrvsClsgPric", "PREVCLOSE", "PREV_CLOSE")
    series_c = pick("SctySrs", "SERIES")
    turnover_c = pick("TtlTrfVal", "TOTTRDVAL", "TURNOVER_LACS")
    volume_c = pick("TtlTradgVol", "TOTTRDQTY", "TTL_TRD_QNTY")
    kind_c = pick("FinInstrmTp")
    day_c = pick("TradDt", "TIMESTAMP", "DATE1")
    turnover_is_lacs = turnover_c is not None and str(turnover_c).strip().upper() == "TURNOVER_LACS"
    rows: list[dict] = []
    for record in frame.to_dict("records"):
        symbol = str(record.get(symbol_c) or "").strip().upper()
        if not symbol or symbol == "NAN":
            continue
        close = _num(record.get(close_c))
        if close is None or close <= 0:
            continue
        kind = str(record.get(kind_c) or "").strip().upper() if kind_c else ""
        if kind and kind != "STK":
            continue
        turnover = _num(record.get(turnover_c)) if turnover_c else None
        if turnover is not None and turnover_is_lacs:
            turnover *= 100_000.0
        stamp = record.get(day_c) if day_c else None
        session = str(stamp)[:10] if stamp is not None and str(stamp) not in {"", "nan", "NaT"} else None
        rows.append(
            {
                "symbol": symbol,
                "exchange": exchange,
                "series": str(record.get(series_c) or "").strip().upper() if series_c else "",
                "instrument_type": kind or "STK",
                "open": _num(record.get(open_c)) or close,
                "high": _num(record.get(high_c)) or close,
                "low": _num(record.get(low_c)) or close,
                "close": close,
                "prev_close": _num(record.get(prev_c)),
                "volume": _num(record.get(volume_c)) if volume_c else None,
                "turnover_inr": turnover,
                "session": session,
            }
        )
    return rows


def fetch_udiff_cash(day: date, exchange: str, timeout: float = 40.0) -> dict:
    """Download one official cash bhavcopy. A failure returns zero rows and the HTTP status.

    A 200 response is sometimes an HTML page. One repeat is attempted before that page is treated as unreadable.
    """
    first = _fetch_udiff_once(day, exchange, timeout)
    if first["rows"] or first.get("status") != 200:
        return first
    return _fetch_udiff_once(day, exchange, timeout)


def _fetch_udiff_once(day: date, exchange: str, timeout: float) -> dict:
    url = udiff_cash_url(day, exchange)
    referer = "https://www.nseindia.com/" if exchange == "NSE" else "https://www.bseindia.com/"
    headers = {**_BROWSER, "Referer": referer}
    try:
        response = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)
    except httpx.HTTPError as exc:
        return {"exchange": exchange, "url": url, "status": None, "error": exc.__class__.__name__, "rows": []}
    if response.status_code != 200:
        return {"exchange": exchange, "url": url, "status": response.status_code, "error": f"http_{response.status_code}", "rows": []}
    frame = _frame_from_bytes(response.content, url)
    if frame is None:
        return {"exchange": exchange, "url": url, "status": response.status_code, "error": "unreadable", "rows": []}
    rows = parse_udiff_cash(frame, exchange)
    if not rows:
        return {"exchange": exchange, "url": url, "status": response.status_code, "error": "no_rows", "rows": []}
    return {"exchange": exchange, "url": url, "status": response.status_code, "error": "", "rows": rows}


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number
