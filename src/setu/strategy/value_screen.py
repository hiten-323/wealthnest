"""Quality and value screen. Thresholds were fixed and were not searched.

Not a gate candidate and not paper-enabled. A ratings feed is not on this machine.
Governance is used only when the caller passes filing flags already in hand.
"""

from __future__ import annotations

from setu.strategy.quality import FinancialView

EARNINGS_YIELD_MIN = 0.04
DEBT_TO_OPERATING_PROFIT_MAX = 3.0
_AUDITOR = frozenset({"auditor_resignation", "auditor_change"})


def value_screen(
    view: FinancialView | None,
    price: float | None,
    governance: list[str] | None,
) -> dict[str, object]:
    """Pass only when profit, cash flow, debt, earnings yield, and governance all clear.

    Missing debt, a missing price, or a missing governance list fails closed.
    """
    reasons: list[str] = []
    earnings_yield = None
    if view is None:
        reasons.append("financials_missing")
    else:
        if view.net_profit is None or view.net_profit <= 0:
            reasons.append("net_profit_not_positive")
        if view.operating_profit is None or view.operating_profit <= 0:
            reasons.append("operating_profit_not_positive")
        if view.operating_cash_flow is None or view.operating_cash_flow <= 0:
            reasons.append("operating_cash_flow_not_positive")
        if view.debt is None:
            reasons.append("debt_not_in_filing")
        elif view.operating_profit is not None and view.operating_profit > 0:
            if view.debt > DEBT_TO_OPERATING_PROFIT_MAX * view.operating_profit:
                reasons.append("debt_above_limit")
        if price is None or price <= 0 or view.eps is None or view.eps <= 0:
            reasons.append("earnings_yield_unavailable")
        else:
            earnings_yield = view.eps / float(price)
            if earnings_yield < EARNINGS_YIELD_MIN:
                reasons.append("earnings_yield_below_4pct")
    if governance is None:
        reasons.append("governance_not_supplied")
    else:
        flags = {item.strip().lower() for item in governance}
        if "pledge" in flags:
            reasons.append("pledge_disclosed")
        if flags & _AUDITOR:
            reasons.append("auditor_event")
    return {
        "pass": not reasons,
        "paper_enabled": False,
        "earnings_yield": earnings_yield,
        "reasons": reasons,
        "ratings_feed": "absent",
        "thresholds": {
            "earnings_yield_min": EARNINGS_YIELD_MIN,
            "debt_to_operating_profit_max": DEBT_TO_OPERATING_PROFIT_MAX,
        },
    }
