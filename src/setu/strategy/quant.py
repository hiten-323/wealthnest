"""One pre-registered price-only book. It does not use filings and it does not search parameters."""

from __future__ import annotations

QUANT_VERSION = "preservation-quant-v1"


def quant_entry_allowed(close: float, dma20: float | None, dma50: float | None, dma200: float | None, slope60: float | None, rs60: float | None, adtv: float | None, regime: str, min_adtv: float = 50_000_000.0) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if regime in {"weak_down", "high_vol"}:
        reasons.append(f"regime_{regime}")
    if dma200 is None or close <= dma200:
        reasons.append("below_dma200")
    if dma20 is None or dma50 is None or dma20 <= dma50:
        reasons.append("dma20_not_above_dma50")
    if slope60 is None or slope60 <= 0:
        reasons.append("slope_not_positive")
    if rs60 is None or rs60 <= 0:
        reasons.append("rs_not_positive")
    if adtv is None or adtv < min_adtv:
        reasons.append("adtv_below_floor")
    return not reasons, reasons
