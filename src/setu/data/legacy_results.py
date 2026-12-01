"""Parse the pre-XBRL NSE financial-results HTML pages.

Figures stay None when the page does not label them. The unit line decides the
scale. A missing unit is a rejected page, not a guess.
"""

from __future__ import annotations

import re
from datetime import date, datetime

_CELL = re.compile(r"<td[^>]*>([\s\S]*?)</td>", re.I)
_SCRIPT = re.compile(r"<script[\s\S]*?</script>", re.I)
_TAG = re.compile(r"<[^>]+>")
_NUMBER = re.compile(r"^-?\d+(?:,\d{3})*(?:\.\d+)?$")
_UNIT = re.compile(r"amount\s*\(\s*rs\.?\s*in\s+([a-z]+)\s*\)", re.I)

_REVENUE = (
    "total income from operations (net) ( a + b)",
    "total income from operations (net) (a + b)",
    "total income from operations (net)",
    "net sales/income from operations",
    "net sales/income from operation",
    "net sales / income from operations",
    "net income from sales / services",
    "(a) net sales/income from operations (net of excise duty)",
    "revenue from operations",
    "total income",
)
_PROFIT = (
    "consolidated net profit (+) / loss (-) for the period",
    "net profit / (loss) after taxes, minority interest and share of profit / (loss) of associates",
    "net profit (+) / loss (-) for the period",
    "net profit / (loss) for the period",
    "net profit / (loss) from ordinary activities after tax",
    "net profit(+)/loss(-) from ordinary activities after tax",
)
_EPS = (
    "basic eps after extraordinary items (in rs.)",
    "basic eps after extraordinary items",
)
_SCALE = {
    "lakh": 100_000.0,
    "lakhs": 100_000.0,
    "lac": 100_000.0,
    "lacs": 100_000.0,
    "crore": 10_000_000.0,
    "crores": 10_000_000.0,
    "million": 1_000_000.0,
    "millions": 1_000_000.0,
}


def parse_legacy_results(html: str) -> dict | None:
    cells = _cells(html)
    if not cells:
        return None
    unit = _unit(cells)
    if unit is None:
        return None
    values = _label_values(cells)
    revenue = _first(values, _REVENUE)
    profit = _first(values, _PROFIT)
    if revenue is None and profit is None:
        return None
    scale = _SCALE[unit]
    return {
        "unit": unit,
        "scale": scale,
        "revenue": None if revenue is None else revenue * scale,
        "net_profit": None if profit is None else profit * scale,
        "eps": _first(values, _EPS),
        "period_ended": _period_ended(cells),
    }


def _cells(html: str) -> list[str]:
    text = _SCRIPT.sub("", html)
    cells = []
    for raw in _CELL.findall(text):
        cleaned = _TAG.sub(" ", raw)
        cleaned = re.sub(r"\s+", " ", cleaned).replace("\xa0", " ").strip()
        if cleaned:
            cells.append(cleaned)
    return cells


def _unit(cells: list[str]) -> str | None:
    for cell in cells:
        match = _UNIT.search(cell)
        if match:
            unit = match.group(1).lower()
            if unit in _SCALE:
                return unit
    return None


def _label_values(cells: list[str]) -> dict[str, float | None]:
    values: dict[str, float | None] = {}
    label = None
    for cell in cells:
        number = _number(cell)
        if number is not None or cell in {"-", "—"}:
            if label and label not in values:
                values[label] = number
            label = None
            continue
        label = _norm(cell)
    return values


def _first(values: dict[str, float | None], labels: tuple[str, ...]) -> float | None:
    for label in labels:
        if label in values and values[label] is not None:
            return values[label]
    return None


def _number(cell: str) -> float | None:
    text = cell.replace(",", "").strip()
    if not _NUMBER.match(text):
        return None
    value = float(text)
    if value == -999:
        return None
    return value


def _norm(cell: str) -> str:
    return re.sub(r"\s+", " ", cell).strip().lower()


def _period_ended(cells: list[str]) -> date | None:
    for index, cell in enumerate(cells[:-1]):
        if _norm(cell) == "period ended":
            return _date(cells[index + 1])
    return None


def _date(value: str) -> date | None:
    try:
        return datetime.strptime(value.strip()[:11], "%d-%b-%Y").date()
    except ValueError:
        return None
