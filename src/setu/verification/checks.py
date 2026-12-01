from __future__ import annotations

from dataclasses import dataclass


# Lower is better. Social is never enough on its own.
SOURCE_RANK = {
    "exchange_filing": 1,
    "company_ir": 2,
    "licensed_data": 3,
    "reputable_media": 4,
    "social": 5,
}


@dataclass(frozen=True)
class Verification:
    best_source: str | None
    rank: int | None
    sufficient: bool
    social_only: bool
    issues: tuple[str, ...]
    materiality_ratio: float | None
    materiality_note: str


def verify(sources: list[str], order_value_inr: float | None, annual_revenue_inr: float | None) -> Verification:
    issues: list[str] = []
    known = [source for source in sources if source in SOURCE_RANK]
    unknown = [source for source in sources if source not in SOURCE_RANK]
    if unknown:
        issues.append("unknown_source")
    if not known:
        return Verification(None, None, False, False, tuple(issues + ["no_source"]), None, "no source")
    best = min(known, key=lambda source: SOURCE_RANK[source])
    rank = SOURCE_RANK[best]
    social_only = rank >= SOURCE_RANK["social"]
    sufficient = rank <= SOURCE_RANK["reputable_media"] and not social_only
    if social_only:
        issues.append("social_not_sufficient")
    ratio, note = materiality(order_value_inr, annual_revenue_inr)
    if ratio is None and order_value_inr is not None:
        issues.append("revenue_unavailable")
    return Verification(best, rank, sufficient, social_only, tuple(issues), ratio, note)


def materiality(order_value_inr: float | None, annual_revenue_inr: float | None) -> tuple[float | None, str]:
    """Order value over annual revenue. An initial indicator only, and only when both numbers are supplied."""
    if order_value_inr is None:
        return None, "order value not present in the text held"
    if annual_revenue_inr is None or annual_revenue_inr <= 0:
        return None, "annual revenue not available; materiality ratio not computed"
    return order_value_inr / annual_revenue_inr, "order value / annual revenue"


def listing_issues(symbol: str | None, isin: str | None, known_isins: dict[str, str]) -> list[str]:
    """`known_isins` maps ISIN to the canonical symbol in the instrument master."""
    issues: list[str] = []
    if not symbol and not isin:
        issues.append("no_listing_identifier")
        return issues
    if isin and isin not in known_isins:
        issues.append("isin_not_in_master")
    if isin and symbol and isin in known_isins and known_isins[isin] != symbol:
        issues.append("symbol_isin_mismatch")
    return issues
