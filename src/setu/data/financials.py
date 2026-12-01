"""Point-in-time financial statements. A figure is usable only after it was published."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from setu.strategy.quality import FinancialView
from setu.timeutil import as_ist


@dataclass(frozen=True)
class QuarterFact:
    symbol: str
    published_at: datetime
    period_start: date
    period_end: date
    consolidated: bool
    revenue: float | None
    operating_profit: float | None
    operating_profit_line: str
    net_profit: float | None
    eps: float | None
    debt: float | None
    operating_cash_flow: float | None
    source_url: str


class FinancialBook:
    def __init__(self, rows: list[QuarterFact]) -> None:
        self.rows = sorted(rows, key=lambda row: as_ist(row.published_at))
        self._by_symbol: dict[str, list[QuarterFact]] = {}
        for row in self.rows:
            self._by_symbol.setdefault(row.symbol, []).append(row)

    def view(self, symbol: str, asof: datetime) -> FinancialView | None:
        """Latest consolidated quarter published at or before `asof`, plus a TTM only when four quarters are known."""
        known = [row for row in self._by_symbol.get(symbol, []) if as_ist(row.published_at) <= as_ist(asof)]
        consolidated = [row for row in known if row.consolidated]
        pool = consolidated or known
        quarterly = _distinct_quarters(pool)
        if not quarterly:
            return None
        latest = quarterly[-1]
        ttm = None
        if len(quarterly) >= 4 and all(row.revenue is not None for row in quarterly[-4:]):
            ttm = float(sum(row.revenue or 0.0 for row in quarterly[-4:]))
        growth = _growth(quarterly, latest)
        return FinancialView(
            net_profit=latest.net_profit,
            operating_profit=latest.operating_profit,
            revenue_growth=growth,
            eps=latest.eps,
            operating_cash_flow=latest.operating_cash_flow,
            ttm_revenue=ttm,
            debt=latest.debt,
            published_at=as_ist(latest.published_at).isoformat(),
            source_url=latest.source_url,
            operating_profit_line=latest.operating_profit_line,
        )

    def coverage(self) -> dict[str, object]:
        if not self.rows:
            return {"statements": 0, "first_published": None, "last_published": None, "symbols": 0}
        return {
            "statements": len(self.rows),
            "first_published": as_ist(self.rows[0].published_at).isoformat(),
            "last_published": as_ist(self.rows[-1].published_at).isoformat(),
            "symbols": len(self._by_symbol),
            "with_revenue": sum(1 for row in self.rows if row.revenue is not None),
            "with_debt": sum(1 for row in self.rows if row.debt is not None),
            "with_cash_flow": sum(1 for row in self.rows if row.operating_cash_flow is not None),
        }


def _distinct_quarters(rows: list[QuarterFact]) -> list[QuarterFact]:
    chosen: dict[date, QuarterFact] = {}
    for row in rows:
        if (row.period_end - row.period_start) > timedelta(days=120):
            continue
        # A later publication of the same quarter replaces an earlier one. It does not add a second quarter.
        chosen[row.period_end] = row
    return [chosen[key] for key in sorted(chosen)]


def _growth(quarters: list[QuarterFact], latest: QuarterFact) -> float | None:
    if latest.revenue is None or latest.revenue == 0:
        return None
    target = latest.period_end - timedelta(days=365)
    prior = None
    for row in quarters:
        if row.period_end == latest.period_end or row.revenue is None:
            continue
        if abs((row.period_end - target).days) <= 45:
            prior = row
    if prior is None or not prior.revenue:
        return None
    return latest.revenue / prior.revenue - 1.0
