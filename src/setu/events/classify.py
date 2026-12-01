from __future__ import annotations

import re
from dataclasses import dataclass


# First match wins. Severe and specific categories come before broad ones.
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("insolvency", re.compile(r"\b(insolvency|cirp|nclt|liquidation|bankruptcy|ibc)\b", re.I)),
    ("auditor_resignation", re.compile(r"auditor.{0,40}resign|resignation of.{0,30}auditor", re.I)),
    ("auditor_change", re.compile(r"(appointment|change).{0,40}auditor|statutory auditor", re.I)),
    ("pledge", re.compile(r"\b(pledge|encumbrance of shares|creation of encumbrance)\b", re.I)),
    ("buyback", re.compile(r"buy[\s-]?back", re.I)),
    ("bonus", re.compile(r"bonus (issue|shares|equity)", re.I)),
    ("split", re.compile(r"stock split|sub-?division|split of (the )?face value", re.I)),
    ("dividend", re.compile(r"\bdividend\b", re.I)),
    (
        "order_win",
        re.compile(
            r"letter of (award|intent)|received (an |a )?(order|contract)|order worth|contract worth|bagged",
            re.I,
        ),
    ),
    (
        "results",
        re.compile(r"financial results|unaudited|integrated filing[\s-]*financial|quarterly results", re.I),
    ),
    ("ceo_change", re.compile(r"\bceo\b|chief executive|managing director", re.I)),
    ("cfo_change", re.compile(r"\bcfo\b|chief financial", re.I)),
    ("board_change", re.compile(r"board of directors|appointment of director|resignation of director|cessation of director", re.I)),
    ("acquisition", re.compile(r"\bacquisition\b|scheme of amalgamation|merger", re.I)),
    ("regulatory", re.compile(r"\bsebi\b|show[\s-]?cause|penalty|order passed|governance", re.I)),
    ("credit_rating", re.compile(r"credit rating", re.I)),
)

_DESC_MAP = {
    "integrated filing- financial": "results",
    "financial result updates": "results",
    "financial results": "results",
    "outcome of board meeting": "board_outcome",
    "copy of newspaper publication": "newspaper",
    "analysts/institutional investor meet/con. call updates": "analyst_meet",
    "trading window": "trading_window",
    "shareholders meeting": "shareholder_meeting",
    "press release": "press_release",
    "investor presentation": "presentation",
    "credit rating": "credit_rating",
    "acquisition": "acquisition",
    "action(s) taken or orders passed": "regulatory",
    "monitoring agency report": "regulatory",
    "statement of deviation(s) or variation(s) under reg. 32": "regulatory",
    "sale or disposal": "disposal",
    "other restructuring": "restructuring",
    "news verification": "clarification",
    "appointment": "board_change",
}

_MONEY = re.compile(
    r"(?:(?:rs\.?|inr|₹)\s*)?([\d]+(?:,\d{2,3})*(?:\.\d+)?)\s*(crore|cr\.?|lakh|lacs?|million|mn)\b",
    re.I,
)
_UNIT = {
    "crore": 1e7,
    "cr": 1e7,
    "cr.": 1e7,
    "lakh": 1e5,
    "lac": 1e5,
    "lacs": 1e5,
    "million": 1e6,
    "mn": 1e6,
}


@dataclass(frozen=True)
class Classification:
    event_type: str
    order_value_inr: float | None


def classify_text(title: str, body: str = "", subject: str = "") -> Classification:
    """Classify from the text we actually hold. Embedded instructions are just more text."""
    blob = " ".join(part for part in (subject, title, body) if part)
    for event_type, pattern in _RULES:
        if pattern.search(blob):
            return Classification(event_type, _order_value(blob))
    mapped = _DESC_MAP.get(subject.strip().lower())
    if mapped:
        return Classification(mapped, _order_value(blob))
    return Classification("general_update", _order_value(blob))


def _order_value(blob: str) -> float | None:
    # Prefer an amount attached to order/contract language. Otherwise return None
    # rather than treating an unrelated rupee figure as an order.
    window = re.compile(r".{0,40}(order|contract|award).{0,40}", re.I)
    for match in _MONEY.finditer(blob):
        around = blob[max(0, match.start() - 40) : match.end() + 40]
        if not window.search(around):
            continue
        number = float(match.group(1).replace(",", ""))
        unit = match.group(2).lower()
        return number * _UNIT[unit]
    return None
