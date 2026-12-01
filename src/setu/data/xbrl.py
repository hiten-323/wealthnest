"""Read figures from an NSE/BSE results XBRL instance. Missing tags stay missing."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class XbrlFigures:
    revenue: float | None
    operating_profit: float | None
    operating_profit_line: str
    net_profit: float | None
    eps: float | None
    debt: float | None
    operating_cash_flow: float | None
    period_start: date | None
    period_end: date | None


_REVENUE = ("RevenueFromOperations", "InterestEarned")
_OPERATING = (
    ("ProfitBeforeExceptionalItemsAndTax", "profit_before_exceptional_items_and_tax"),
    ("OperatingProfitBeforeProvisionAndContingencies", "operating_profit_before_provisions"),
    ("ProfitBeforeTax", "profit_before_tax"),
)
_NET = ("ProfitLossForPeriod", "ProfitLossForThePeriod")
_EPS = ("BasicEarningsLossPerShareFromContinuingOperations", "BasicEarningsPerShareBeforeExtraordinaryItems")
_DEBT = ("Borrowings", "BorrowingsNoncurrent", "NoncurrentBorrowings", "BorrowingsCurrent", "CurrentBorrowings")
_CASH = ("CashFlowsFromUsedInOperatingActivities", "CashFlowsFromUsedInOperations")


def parse_xbrl(xml_text: str, period_start: date | None = None, period_end: date | None = None) -> XbrlFigures | None:
    """Use the context that matches the filing period. Year-to-date contexts are not the quarter."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    contexts = _contexts(root)
    chosen = _choose_context(contexts, period_start, period_end)
    if chosen is None:
        return None
    start, end = contexts[chosen]

    def value(names: tuple[str, ...]) -> float | None:
        for name in names:
            found = _fact(root, name, chosen)
            if found is not None:
                return found
        return None

    operating = None
    operating_line = ""
    for name, label in _OPERATING:
        operating = _fact(root, name, chosen)
        if operating is not None:
            operating_line = label
            break
    debt_parts = [part for name in _DEBT if (part := _fact(root, name, chosen)) is not None]
    return XbrlFigures(
        revenue=value(_REVENUE),
        operating_profit=operating,
        operating_profit_line=operating_line,
        net_profit=value(_NET),
        eps=value(_EPS),
        debt=sum(debt_parts) if debt_parts else None,
        operating_cash_flow=value(_CASH),
        period_start=start,
        period_end=end,
    )


def _contexts(root: ET.Element) -> dict[str, tuple[date | None, date | None]]:
    found: dict[str, tuple[date | None, date | None]] = {}
    for element in root.iter():
        if _local(element.tag) != "context":
            continue
        identifier = element.attrib.get("id")
        if not identifier or _has_scenario(element):
            continue
        start = end = None
        for child in element.iter():
            name = _local(child.tag)
            if name == "startDate" and child.text:
                start = _date(child.text)
            elif name == "endDate" and child.text:
                end = _date(child.text)
            elif name == "instant" and child.text and end is None:
                end = _date(child.text)
        found[identifier] = (start, end)
    _attach_primary_periods(root, found)
    return found


def _has_scenario(element: ET.Element) -> bool:
    """Dimensional breakdowns repeat the quarter dates and do not hold the statement totals."""
    for child in element.iter():
        if _local(child.tag) in {"scenario", "explicitMember"}:
            return True
    return False


def _attach_primary_periods(root: ET.Element, found: dict) -> None:
    """NSE result instances cite OneD and FourD without defining those contexts.

    The reporting dates are stored as facts on those same context ids.
    """
    for context_id, start_name in (("OneD", "DateOfStartOfReportingPeriod"), ("FourD", "DateOfStartOfFinancialYear")):
        current = found.get(context_id)
        if current and current[0] and current[1]:
            continue
        start = _date(_text(root, start_name, context_id) or "")
        end = _date(_text(root, "DateOfEndOfReportingPeriod", context_id) or "")
        if start and end:
            found[context_id] = (start, end)


def _choose_context(contexts: dict, period_start: date | None, period_end: date | None) -> str | None:
    if period_start and period_end:
        matches = [identifier for identifier, (start, end) in contexts.items() if start == period_start and end == period_end]
        if "OneD" in matches:
            return "OneD"
        if matches:
            return matches[0]
        return None
    if "OneD" in contexts and _duration_days(contexts["OneD"]) <= 120:
        return "OneD"
    quarterly = [
        (identifier, bounds)
        for identifier, bounds in contexts.items()
        if _duration_days(bounds) <= 120 and bounds[0] is not None and bounds[1] is not None
    ]
    if not quarterly:
        return None
    quarterly.sort(key=lambda item: item[1][1])
    return quarterly[-1][0]


def _text(root: ET.Element, name: str, context: str) -> str | None:
    for element in root.iter():
        if _local(element.tag) != name or element.attrib.get("contextRef") != context:
            continue
        if element.text and element.text.strip():
            return element.text.strip()
    return None


def _fact(root: ET.Element, name: str, context: str) -> float | None:
    for element in root.iter():
        if _local(element.tag) != name:
            continue
        if element.attrib.get("contextRef") != context:
            continue
        if not element.text:
            continue
        try:
            return float(element.text.replace(",", ""))
        except ValueError:
            continue
    return None


def _duration_days(bounds: tuple[date | None, date | None]) -> int:
    start, end = bounds
    if start is None or end is None:
        return 10_000
    return (end - start).days


def _date(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag
