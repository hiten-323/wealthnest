"""Material open-market insider buys. The threshold was fixed before the run."""

from __future__ import annotations

from setu.strategy.round3 import BUYER_CATEGORIES, MATERIAL_MARKET_CAP_FRACTION


def market_cap(raw_close: float | None, shares_after: float | None, percent_after: float | None) -> float | None:
    if raw_close is None or shares_after is None or percent_after is None:
        return None
    if raw_close <= 0 or shares_after <= 0 or percent_after <= 0:
        return None
    return shares_after / (percent_after / 100.0) * raw_close


def qualifies(category: str | None, mode: str | None, side: str | None, instrument: str | None, value: float | None, cap: float | None) -> bool:
    if (category or "").strip().lower() not in BUYER_CATEGORIES:
        return False
    if "market purchase" not in (mode or "").strip().lower() and (mode or "").strip().lower() != "open market":
        return False
    if (side or "").strip().lower() not in {"buy", "acquisition"}:
        return False
    lowered = (instrument or "").lower()
    if "equity" not in lowered and "share" not in lowered:
        return False
    if any(word in lowered for word in ("warrant", "debenture", "derivative", "convertible", "preference")):
        return False
    if value is None or value <= 0 or cap is None or cap <= 0:
        return False
    return value / cap >= MATERIAL_MARKET_CAP_FRACTION
