"""Point-in-time financial score. Weights are fixed and were not searched."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FinancialView:
    net_profit: float | None
    operating_profit: float | None
    revenue_growth: float | None
    eps: float | None
    operating_cash_flow: float | None
    ttm_revenue: float | None
    debt: float | None
    published_at: str
    source_url: str
    operating_profit_line: str = ""


def financial_component(view: FinancialView | None) -> tuple[float, list[str]]:
    """Score 0-100 from a statement already published. Missing data stays at a neutral 50."""
    if view is None:
        return 50.0, ["financials_not_point_in_time"]
    reasons: list[str] = [f"financials_asof={view.published_at}"]
    score = 0.0
    if view.net_profit is None:
        reasons.append("net_profit_missing")
    elif view.net_profit > 0:
        score += 30
    if view.operating_profit is None:
        reasons.append("operating_profit_missing")
    elif view.operating_profit > 0:
        score += 25
    if view.revenue_growth is None:
        reasons.append("revenue_growth_unavailable")
    else:
        score += 25 if view.revenue_growth > 0 else 5
    if view.eps is not None and view.eps > 0:
        score += 10
    else:
        reasons.append("eps_missing_or_not_positive")
    if view.operating_cash_flow is None:
        reasons.append("cash_flow_not_in_filing")
    elif view.operating_cash_flow > 0:
        score += 10
    if view.debt is None:
        reasons.append("debt_not_in_filing")
    return float(min(100.0, score)), reasons
