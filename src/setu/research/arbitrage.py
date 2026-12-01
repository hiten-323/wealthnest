"""Cash-futures basis research. This module cannot submit an order.

Derivatives stay disabled in the risk config. A quote that was not supplied is not filled in.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class CashFutureQuote:
    symbol: str
    trade_date: date
    expiry: date
    spot: float
    future: float
    source: str


def basis_study(quotes: list[CashFutureQuote], annual_rate: float | None, round_trip_cost_rate: float, margin_fraction: float) -> dict[str, object]:
    """Gross basis versus a financing rate, net of a stated cost rate.

    Dividends inside the future are not estimated. When `annual_rate` is missing, the
    comparison to a deposit rate is left empty.
    """
    if margin_fraction <= 0 or margin_fraction > 1:
        raise ValueError("margin_fraction must sit in (0, 1].")
    rows = []
    for quote in quotes:
        days = (quote.expiry - quote.trade_date).days
        if days <= 0 or quote.spot <= 0 or quote.future <= 0:
            continue
        basis = (quote.future - quote.spot) / quote.spot
        fair = None if annual_rate is None else annual_rate * days / 365.0
        gross = None if fair is None else basis - fair
        # Long cash and short the future when the future is rich. Cash uses full notional.
        # Margin is an additional cash lock, so its financing cost is margin_fraction * fair.
        net = None
        if gross is not None and fair is not None:
            net = gross - round_trip_cost_rate - margin_fraction * fair
        rows.append(
            {
                "symbol": quote.symbol,
                "trade_date": quote.trade_date.isoformat(),
                "expiry": quote.expiry.isoformat(),
                "days": days,
                "basis": basis,
                "fair_financing": fair,
                "gross_minus_fair": gross,
                "net_after_costs_and_margin": net,
                "source": quote.source,
            }
        )
    nets = [row["net_after_costs_and_margin"] for row in rows if row["net_after_costs_and_margin"] is not None]
    return {
        "quotes_used": len(rows),
        "quotes_supplied": len(quotes),
        "annual_rate": annual_rate,
        "dividends": "not_modelled",
        "execution": "not_run",
        "derivatives_orders": 0,
        "mean_net": None if not nets else sum(nets) / len(nets),
        "positive_net": sum(1 for value in nets if value > 0),
        "rows": rows,
    }
