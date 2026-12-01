"""Structured facts from filing text. The document is untrusted data."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from setu.events.classify import Classification, classify_text

_PARENT_EVENTS = {
    "insolvency",
    "auditor_resignation",
    "auditor_change",
    "ceo_change",
    "cfo_change",
    "board_change",
    "pledge",
}
_SUBSIDIARY = re.compile(
    r"\b(wholly[- ]owned subsidiary|step-down subsidiary|material subsidiary|subsidiary|joint venture)\b",
    re.I,
)
_ADVERSE = re.compile(r"\b(insolvency|cirp|liquidation|bankruptcy|ibc|auditor)\b", re.I)
_CUSTOMER = re.compile(
    r"(?:received from|awarded by|order from|contract from|customer[: ]+)\s+([A-Z][A-Za-z0-9&.,()' -]{2,80})",
)
_DURATION = re.compile(
    r"(?:for a period of|over|duration of)\s+(\d+\s+(?:days|months|years|year|month))",
    re.I,
)
_BONUS = re.compile(
    r"(\d+)\s*(?:equity )?shares?\s+(?:of\b.{0,40}?)?for every\s+(\d+)\s*(?:equity )?shares?",
    re.I,
)
_SPLIT = re.compile(
    r"(?:face value|equity share).{0,40}?from\s+(?:rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)\s*(?:/-)?\s*to\s+(?:rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)",
    re.I,
)
_RECORD = re.compile(r"record date[:\s]+([0-9]{1,2}\s+[A-Za-z]+\s+[0-9]{4}|[0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{4})", re.I)
_EX = re.compile(r"ex[- ]date[:\s]+([0-9]{1,2}\s+[A-Za-z]+\s+[0-9]{4}|[0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{4})", re.I)
_REASON = re.compile(r"(?:due to|on account of|reason(?:\s+being)?[: ])\s+([^.]{8,160})", re.I)
_RESULTS_DATE = re.compile(
    r"(?:financial results|unaudited results|approved the results).{0,120}?(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
    re.I,
)
_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


@dataclass(frozen=True)
class FilingFacts:
    order_value_inr: float | None = None
    customer: str | None = None
    duration: str | None = None
    bonus_new: int | None = None
    bonus_old: int | None = None
    split_factor: float | None = None
    record_date: date | None = None
    ex_date: date | None = None
    management_reason: str | None = None
    results_date: date | None = None
    subject_scope: str = "listed_company"


def interpret_filing(title: str, body: str = "", subject: str = "", company_name: str = "") -> tuple[Classification, FilingFacts]:
    """Classify and extract facts. Instructions inside the document do not change the result."""
    blob = " ".join(part for part in (subject, title, body) if part)
    classification = classify_text(title, body, subject)
    scope = _scope(blob, company_name)
    facts = FilingFacts(
        order_value_inr=classification.order_value_inr,
        customer=_clean(_first(_CUSTOMER, blob)),
        duration=_first(_DURATION, blob),
        bonus_new=_pair(_BONUS, blob)[0],
        bonus_old=_pair(_BONUS, blob)[1],
        split_factor=_split_factor(blob),
        record_date=_parse_date(_first(_RECORD, blob)),
        ex_date=_parse_date(_first(_EX, blob)),
        management_reason=_clean(_first(_REASON, blob)),
        results_date=_parse_date(_first(_RESULTS_DATE, blob)),
        subject_scope=scope,
    )
    if scope == "subsidiary" and classification.event_type in _PARENT_EVENTS:
        classification = Classification("subsidiary_notice", classification.order_value_inr)
    return classification, facts


def _scope(blob: str, company_name: str) -> str:
    sentences = re.split(r"(?<=[.])\s+", blob)
    for sentence in sentences:
        if not _SUBSIDIARY.search(sentence):
            continue
        if _ADVERSE.search(sentence) or re.search(r"\b(order|contract|award)\b", sentence, re.I):
            # The listed company saying "the Company has received" in the same sentence stays with the parent.
            if company_name and company_name.lower() in sentence.lower() and re.search(r"\bthe company has received\b", sentence, re.I):
                continue
            return "subsidiary"
    return "listed_company"


def _split_factor(blob: str) -> float | None:
    match = _SPLIT.search(blob)
    if not match:
        return None
    old = float(match.group(1))
    new = float(match.group(2))
    if old <= 0 or new <= 0 or new >= old:
        return None
    return old / new


def _pair(pattern: re.Pattern[str], blob: str) -> tuple[int | None, int | None]:
    match = pattern.search(blob)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))


def _first(pattern: re.Pattern[str], blob: str) -> str | None:
    match = pattern.search(blob)
    if not match:
        return None
    return match.group(1).strip()


def _clean(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"\s+", " ", value).strip(" .,-")


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    text = value.strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    parts = text.replace(",", " ").split()
    if len(parts) == 3 and parts[1].lower() in _MONTHS:
        try:
            return date(int(parts[2]), _MONTHS[parts[1].lower()], int(parts[0]))
        except ValueError:
            return None
    return None
