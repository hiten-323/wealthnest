"""Owner-approved direct-plan rule. Not an extra research trial.

Nifty close above its 200-day average holds HDFC Nifty 50 Index Direct (119063).
Otherwise it holds Quantum Liquid Direct (103734). Equality holds the liquid fund.
Missing or non-positive inputs fail closed.

The stock gate is unchanged. This module does not add a candidate to that budget.
"""

from __future__ import annotations

import math
from datetime import date

STRATEGY_ID = "mf_nifty_trend"
INDEX_SCHEME = 119063
LIQUID_SCHEME = 103734
INDEX_NAME = "HDFC Nifty 50 Index Fund Direct Plan Growth"
LIQUID_NAME = "Quantum Liquid Fund Direct Plan Growth"
# Spec v2 hard cap. A start above this is refused. Compounded equity may exceed it.
MAX_PAPER_CAPITAL = 500.0
# Purchase stamp duty from 1 July 2020. The same rate the direct-plan study used.
STAMP_DUTY_FROM = date(2020, 7, 1)
STAMP_DUTY_RATE = 0.00005
# Absolute relative step |nav / previous - 1|. A liquid fund that moves 0.5% in one
# print, or an index fund that moves 15%, is treated as a bad NAV and trading stops.
MAX_LIQUID_NAV_STEP = 0.005
MAX_INDEX_NAV_STEP = 0.15
MAX_LIQUID_NAV_AGE_DAYS = 4
MAX_INDEX_NAV_AGE_DAYS = 5


class SignalError(ValueError):
    pass


def _positive(value: object) -> bool:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and number > 0


def trend_signal(close: float, dma200: float) -> str:
    """`index` only when the close is strictly above the 200-day average."""
    if not _positive(close) or not _positive(dma200):
        raise SignalError("signal_inputs_invalid")
    if float(close) > float(dma200):
        return "index"
    return "liquid"


def scheme_for(signal: str) -> int:
    if signal == "index":
        return INDEX_SCHEME
    if signal == "liquid":
        return LIQUID_SCHEME
    raise SignalError(signal)


def scheme_name(scheme: int) -> str:
    if scheme == INDEX_SCHEME:
        return INDEX_NAME
    if scheme == LIQUID_SCHEME:
        return LIQUID_NAME
    return str(scheme)


def check_mf_capital(amount: float) -> list[str]:
    """Paper book band. Stock research capital is not passed through here."""
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return ["capital_outside_band"]
    if not math.isfinite(value) or value <= 0 or value > MAX_PAPER_CAPITAL:
        return ["capital_outside_band"]
    return []
