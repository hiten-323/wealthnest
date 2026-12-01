from __future__ import annotations

REGIMES = ("strong_up", "weak_up", "range", "weak_down", "high_vol")

# Model parameters, not exchange definitions. They are part of the versioned strategy.
HIGH_VOL_HV20 = 0.22
STRONG_UP_RET60 = 0.04


def classify_regime(close: float, dma200: float, slope60: float, ret60: float, hv20: float) -> str:
    """Classify the benchmark session. High realised vol takes precedence."""
    if _bad(hv20) or _bad(close):
        return "range"
    if hv20 > HIGH_VOL_HV20:
        return "high_vol"
    if _bad(dma200) or _bad(slope60):
        return "range"
    if close > dma200 and slope60 > 0 and not _bad(ret60) and ret60 > STRONG_UP_RET60:
        return "strong_up"
    if close > dma200 and slope60 > 0:
        return "weak_up"
    if close < dma200 and slope60 < 0:
        return "weak_down"
    return "range"


def entries_allowed(regime: str) -> bool:
    return regime in {"strong_up", "weak_up", "range"}


def _bad(value: float) -> bool:
    return value is None or value != value
