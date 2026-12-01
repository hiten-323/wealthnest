"""Monthly portfolio files from AMC sites.

A holding is stored only when a workbook was downloaded and an ISIN was read.
Company names are not matched to symbols. A page that returns no spreadsheet
link is a gap.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
import pandas as pd

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Index pages only. File URLs are taken from the HTML that comes back.
AMC_PAGES: dict[str, tuple[str, ...]] = {
    "sbi": (
        "https://www.sbimf.com/en-us/portfolios",
        "https://www.sbimf.com/monthly-portfolio",
    ),
    "icici_pru": (
        "https://www.icicipruamc.com/downloads/monthly-portfolio-disclosure",
        "https://www.icicipruamc.com/downloads",
    ),
    "hdfc": (
        "https://www.hdfcfund.com/statutory-disclosure/portfolio/monthly-portfolio",
        "https://www.hdfcfund.com/statutory-disclosure/monthly-portfolio",
    ),
    "nippon": (
        "https://mf.nipponindiaim.com/investor-service/downloads/monthly-portfolio",
        "https://mf.nipponindiaim.com/FundsAndPerformance/Pages/Monthly-Portfolio.aspx",
    ),
    "kotak": (
        "https://www.kotakmf.com/Information/forms-and-downloads",
        "https://www.kotakmf.com/information/statutory-disclosures",
    ),
    "axis": (
        "https://www.axismf.com/statutory-disclosures",
        "https://www.axismf.com/downloads",
    ),
    "aditya_birla": (
        "https://mutualfund.adityabirlacapital.com/forms-and-downloads/portfolio",
        "https://mutualfund.adityabirlacapital.com/forms-and-downloads",
    ),
    "uti": (
        "https://www.utimf.com/downloads/portfolio",
        "https://www.utimf.com/forms-and-downloads",
    ),
    "mirae": (
        "https://www.miraeassetmf.co.in/downloads/portfolio",
        "https://www.miraeassetmf.co.in/downloads/portfolio-disclosure",
    ),
    "dsp": (
        "https://www.dspim.com/mandatory-disclosures/portfolio-disclosures",
        "https://www.dspim.com/downloads",
    ),
    "tata": (
        "https://www.tatamutualfund.com/statutory-disclosures",
        "https://www.tatamutualfund.com/downloads/monthly-portfolio",
    ),
    "franklin": (
        "https://www.franklintempletonindia.com/investor/reports/portfolio-disclosure",
        "https://www.franklintempletonindia.com/downloads",
    ),
    "edelweiss": (
        "https://www.edelweissmf.com/statutory-disclosures/monthly-portfolio",
        "https://www.edelweissmf.com/statutory",
    ),
    "motilal": (
        "https://www.motilaloswalmf.com/download/month-end-portfolio",
        "https://www.motilaloswalmf.com/downloads/month-end-portfolio",
    ),
    "ppfas": (
        "https://amc.ppfas.com/statutory-disclosures/monthly-portfolio/",
        "https://amc.ppfas.com/downloads/portfolio-disclosure/",
    ),
}

_AS_ON = re.compile(
    r"(?:as\s+on|as\s+at|as\s+of)\s*:?\s*(\d{1,2})[./\-\s]+([A-Za-z]{3}|\d{1,2})[./\-\s]+(\d{4})",
    re.I,
)
_AS_ON_ISO = re.compile(
    r"(?:as\s+on|as\s+at|as\s+of)\s*:?\s*(\d{4})-(\d{2})-(\d{2})",
    re.I,
)
_FILE_MONTH = re.compile(
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
    r"sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)[\s_\-]*(\d{4})",
    re.I,
)
_ISO_MONTH = re.compile(r"(20\d{2})[\s_\-]?(0[1-9]|1[0-2])")
_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_SPREADSHEET = (".xls", ".xlsx", ".xlsb")
_ISIN = re.compile(r"INE[A-Z0-9]{9,}")
_SKIP_SHEETS = {"index", "template", "tamplate", "cover"}


def portfolio_dir(cache) -> Path:
    path = Path(cache) / "amc_portfolios"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _month_token(text: str) -> int | None:
    key = str(text or "").strip().lower()[:3]
    return _MONTHS.get(key)


def parse_as_on(text: str) -> date | None:
    match = _AS_ON_ISO.search(str(text or ""))
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    match = _AS_ON.search(str(text or ""))
    if not match:
        return None
    day = int(match.group(1))
    month = _month_token(match.group(2))
    if month is None:
        try:
            month = int(match.group(2))
        except ValueError:
            return None
    try:
        return date(int(match.group(3)), month, day)
    except ValueError:
        return None


def month_from_filename(name: str) -> date | None:
    match = _FILE_MONTH.search(name)
    if match:
        month = _month_token(match.group(1))
        if month is not None:
            return date(int(match.group(2)), month, 1)
    match = _ISO_MONTH.search(name)
    if match:
        return date(int(match.group(1)), int(match.group(2)), 1)
    return None


def spreadsheet_links(html: str, base_url: str) -> list[str]:
    found = []
    seen = set()
    for href in re.findall(r"""href\s*=\s*["']([^"']+)["']""", html, flags=re.I):
        absolute = urljoin(base_url, href.strip())
        path = urlparse(absolute).path.lower()
        if not path.endswith(_SPREADSHEET):
            continue
        if absolute not in seen:
            seen.add(absolute)
            found.append(absolute)
    return found


def _cell(value) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return ""
    return str(value).strip()


def _header_map(header: list[str]) -> dict[str, int]:
    found = {}
    for index, cell in enumerate(header):
        lowered = cell.lower()
        if "isin" in lowered and "isin" not in found:
            found["isin"] = index
        elif ("quantity" in lowered or lowered in {"qty", "qty."} or "no. of shares" in lowered or "no of shares" in lowered) and "quantity" not in found:
            found["quantity"] = index
        elif "scheme" in lowered and "scheme" not in found:
            found["scheme"] = index
    return found


def _quantity(text: str) -> float | None:
    cleaned = text.replace(",", "").replace(" ", "")
    if cleaned in {"", "-", "NA", "NIL"}:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if value != value or value <= 0:
        return None
    return value


def _engine(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".xls":
        return "xlrd"
    if suffix == ".xlsb":
        return "pyxlsb"
    return "openpyxl"


def _normalize_isin(text: str) -> str:
    match = _ISIN.search(str(text or "").upper().replace(" ", ""))
    return match.group(0) if match else ""


def _holding(line: list[str], columns: dict[str, int]) -> tuple[str, float] | None:
    """ISIN and share quantity. A shifted data row still counts when the ISIN cell is visible."""
    isin = ""
    if "isin" in columns and columns["isin"] < len(line):
        isin = _normalize_isin(line[columns["isin"]])
    if not isin:
        for cell in line:
            isin = _normalize_isin(cell)
            if isin:
                break
    if not isin:
        return None
    quantity = None
    if "quantity" in columns and columns["quantity"] < len(line):
        quantity = _quantity(line[columns["quantity"]])
    if quantity is None:
        seen = False
        for cell in line:
            if not seen:
                if _normalize_isin(cell) == isin:
                    seen = True
                continue
            quantity = _quantity(cell)
            if quantity is not None:
                break
    if quantity is None:
        return None
    return isin, quantity


def parse_workbook(path: Path, amc: str) -> tuple[list[dict], dict]:
    """ISIN rows with a positive quantity. Equity ISINs start with INE."""
    notes = {"file": path.name, "amc": amc, "rows": 0, "error": None, "portfolio_day": None}
    try:
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object, engine=_engine(path))
    except Exception as exc:
        notes["error"] = exc.__class__.__name__
        return [], notes
    portfolio_day = month_from_filename(path.name)
    rows: list[dict] = []
    for sheet_name, frame in sheets.items():
        if str(sheet_name).strip().lower() in _SKIP_SHEETS or frame is None or frame.empty:
            continue
        matrix = [[_cell(value) for value in record] for record in frame.itertuples(index=False, name=None)]
        blob = " ".join(cell for line in matrix[:25] for cell in line)
        stated = parse_as_on(blob)
        if stated is not None:
            portfolio_day = stated
        header_rows = [index for index, line in enumerate(matrix) if any("isin" in cell.lower() for cell in line)]
        for position, start in enumerate(header_rows):
            end = header_rows[position + 1] if position + 1 < len(header_rows) else len(matrix)
            columns = _header_map(matrix[start])
            if "isin" not in columns:
                continue
            scheme = _scheme_name(matrix, start, str(sheet_name))
            for line in matrix[start + 1 : end]:
                holding = _holding(line, columns)
                if holding is None:
                    continue
                isin, quantity = holding
                rows.append(
                    {
                        "amc": amc,
                        "scheme": scheme or str(sheet_name),
                        "isin": isin,
                        "shares": quantity,
                        "portfolio_day": portfolio_day,
                        "source": path.name,
                    }
                )
    if portfolio_day is None:
        notes["error"] = "portfolio_month_unknown"
        return [], notes
    notes["portfolio_day"] = portfolio_day.isoformat()
    notes["rows"] = len(rows)
    return rows, notes


def _scheme_name(matrix: list[list[str]], header_row: int, sheet_name: str) -> str:
    for index in range(header_row - 1, max(-1, header_row - 8), -1):
        text = " ".join(cell for cell in matrix[index] if cell).strip()
        if "scheme" not in text.lower():
            continue
        cleaned = re.sub(r"(?i)^.*scheme\s*(name)?\s*:\s*", "", text).strip(" :-")
        if len(cleaned) > 3:
            return cleaned[:180]
    return str(sheet_name)


def aggregate_schemes(rows: list[dict]) -> tuple[dict[tuple[date, str], dict], set[date]]:
    """Per portfolio month and ISIN: scheme count and total shares.

    The same scheme and ISIN in one month keeps the larger share count.
    `months_with_files` is every month that produced at least one ISIN row.
    """
    shares: dict[tuple[date, str, str], float] = {}
    months: set[date] = set()
    for row in rows:
        day = row.get("portfolio_day")
        if not isinstance(day, date):
            continue
        month = date(day.year, day.month, 1)
        months.add(month)
        key = (month, row["isin"], str(row["scheme"]))
        prior = shares.get(key)
        if prior is None or row["shares"] > prior:
            shares[key] = float(row["shares"])
    grouped: dict[tuple[date, str], dict] = {}
    schemes: dict[tuple[date, str], set[str]] = {}
    totals: dict[tuple[date, str], float] = {}
    for (month, isin, scheme), quantity in shares.items():
        schemes.setdefault((month, isin), set()).add(scheme)
        totals[(month, isin)] = totals.get((month, isin), 0.0) + quantity
    for key, names in schemes.items():
        grouped[key] = {"schemes": len(names), "shares": totals[key]}
    return grouped, months
