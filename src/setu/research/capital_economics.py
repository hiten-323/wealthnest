"""₹500 delivery economics from broker tariff pages retrieved on 22 Oct 2026.

The research gate's CostSchedule is unchanged. These schedules are a separate
comparison against the published cards. Prices of ₹75 and ₹500 are rule tests,
not market prints. ₹75 is the 15% notional cap on a ₹500 book.
"""

from __future__ import annotations

from setu.strategy.costs import CostSchedule, trade_costs

VERDICT = (
    "LIVE TRADING NOT ECONOMICALLY JUSTIFIED — CONTINUE PAPER TRADING OR ACCUMULATE ADDITIONAL CAPITAL."
)
START = 500.0
# Owner preservation profile, fixed before this calculation.
EQUITY_RISK = 0.0025
MAX_ORDER_NOTIONAL = 0.15
MAX_DAILY_LOSS = 0.01
# Previously measured on the Nifty 50 event book. Not recomputed here.
MEASURED_TRADES_AT_500 = 0
MEASURED_SESSIONS_INSIDE_NOTIONAL_CAP = 0
MEASURED_MEDIAN_ONE_SHARE_ROUND_TRIP = 19.091235


def _schedule(brokerage_flat: float, dp: float, nse_txn: float) -> CostSchedule:
    return CostSchedule(
        name="tariff_comparison",
        brokerage_flat_inr=brokerage_flat,
        dp_charge_inr=dp,
        nse_exchange_txn=nse_txn,
    )


def angel_brokerage(turnover: float) -> float:
    """₹20 or 0.1%, whichever is lower, with a ₹5 minimum. Angel One support page."""
    return max(5.0, min(20.0, turnover * 0.001))


def round_trip(price: float, quantity: int, schedule: CostSchedule) -> dict[str, float]:
    turnover = price * quantity
    buy = trade_costs("BUY", turnover, "NSE", schedule)
    sell = trade_costs("SELL", turnover, "NSE", schedule)
    return {
        "turnover": turnover,
        "buy": buy.total,
        "sell": sell.total,
        "round_trip": buy.total + sell.total,
        "dp": sell.dp,
    }


def broker_cards() -> dict[str, CostSchedule]:
    return {
        "zerodha": _schedule(0.0, 15.34, 0.0000307),
        "upstox": _schedule(20.0, 23.60, 0.0000307),
        "angel_one": _schedule(angel_brokerage(75.0), 23.60, 0.0000307),
        "dhan": _schedule(0.0, 14.75, 0.000030699),
    }


def assess() -> dict:
    risk_budget = START * EQUITY_RISK
    notional_cap = START * MAX_ORDER_NOTIONAL
    daily_limit = START * MAX_DAILY_LOSS
    cards = broker_cards()
    rows = {}
    for name, schedule in cards.items():
        at_cap = round_trip(notional_cap, 1, schedule)
        at_full = round_trip(START, 1, schedule)
        rows[name] = {
            "one_share_at_notional_cap": at_cap,
            "one_share_at_full_capital": at_full,
            "dp_exceeds_daily_loss_limit": at_cap["dp"] > daily_limit,
            "round_trip_exceeds_risk_budget": at_cap["round_trip"] > risk_budget,
        }
    return {
        "verdict": VERDICT,
        "start": START,
        "risk_budget": risk_budget,
        "notional_cap": notional_cap,
        "daily_loss_limit": daily_limit,
        "share_above_notional_cap_blocked": True,
        "measured_trades_at_500": MEASURED_TRADES_AT_500,
        "measured_sessions_inside_notional_cap": MEASURED_SESSIONS_INSIDE_NOTIONAL_CAP,
        "measured_median_one_share_round_trip": MEASURED_MEDIAN_ONE_SHARE_ROUND_TRIP,
        "brokers": rows,
        "live_orders": False,
    }
