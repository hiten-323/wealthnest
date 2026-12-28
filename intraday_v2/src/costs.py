"""NSE intraday cash-equity cost model (zero leverage, same-day square-off)."""
from __future__ import annotations
from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class IntradayCostSchedule:
    name: str
    brokerage_pct: float        # e.g. 0.0003 (0.03%) per order
    brokerage_cap_inr: float    # e.g. 20.0 per order
    stt_sell: float = 0.00025   # 0.025% on sell side only (intraday equity)
    nse_txn: float = 0.000030699  # ₹306.99/cr per side
    sebi_fee: float = 0.000001  # ₹10/cr per side
    ipft: float = 0.000000001   # ₹0.01/cr per side
    stamp_buy: float = 0.00003  # 0.003% on buy side only (intraday equity)
    gst: float = 0.18           # 18% on brokerage + exchange txn + SEBI + IPFT
    dp_charge_inr: float = 0.0  # ₹0 for same-day square-off
    half_spread_bps: float = 2.0
    slippage_bps: float = 5.0

    @property
    def side_drag_rate(self) -> float:
        return (self.half_spread_bps + self.slippage_bps) / 10_000.0


REALISTIC_INTRADAY = IntradayCostSchedule(
    name="india_intraday_discount_broker",
    brokerage_pct=0.0003,
    brokerage_cap_inr=20.0,
)

ZERO_BROKERAGE_INTRADAY = IntradayCostSchedule(
    name="india_intraday_zero_brokerage",
    brokerage_pct=0.0,
    brokerage_cap_inr=0.0,
)

GROSS_ZERO_COST = IntradayCostSchedule(
    name="gross_zero_cost_zero_slippage",
    brokerage_pct=0.0,
    brokerage_cap_inr=0.0,
    stt_sell=0.0,
    nse_txn=0.0,
    sebi_fee=0.0,
    ipft=0.0,
    stamp_buy=0.0,
    gst=0.0,
    dp_charge_inr=0.0,
    half_spread_bps=0.0,
    slippage_bps=0.0,
)


def one_side_fees(side: str, turnover: float, sched: IntradayCostSchedule) -> float:
    if turnover <= 0:
        return 0.0
    brok = min(turnover * sched.brokerage_pct, sched.brokerage_cap_inr) if sched.brokerage_pct > 0 else 0.0
    stt = turnover * sched.stt_sell if side == "SELL" else 0.0
    exch = turnover * sched.nse_txn
    sebi = turnover * sched.sebi_fee
    ipft = turnover * sched.ipft
    stamp = turnover * sched.stamp_buy if side == "BUY" else 0.0
    gst = sched.gst * (brok + exch + sebi + ipft)
    return brok + stt + exch + sebi + ipft + stamp + gst


def round_trip_pnl(
    raw_entry: float,
    raw_exit: float,
    qty: int,
    sched: IntradayCostSchedule = REALISTIC_INTRADAY,
) -> dict[str, float]:
    """Compute realistic after-cost PnL for a long intraday cash equity trade."""
    drag = sched.side_drag_rate
    fill_entry = raw_entry * (1.0 + drag)
    fill_exit = raw_exit * (1.0 - drag)
    buy_turnover = fill_entry * qty
    sell_turnover = fill_exit * qty
    buy_fees = one_side_fees("BUY", buy_turnover, sched)
    sell_fees = one_side_fees("SELL", sell_turnover, sched)
    gross_pnl = (raw_exit - raw_entry) * qty
    slippage_cost = (fill_entry - raw_entry) * qty + (raw_exit - fill_exit) * qty
    statutory_and_brok = buy_fees + sell_fees
    total_cost = slippage_cost + statutory_and_brok
    net_pnl = (fill_exit - fill_entry) * qty - statutory_and_brok
    return {
        "fill_entry": fill_entry,
        "fill_exit": fill_exit,
        "gross_pnl": gross_pnl,
        "slippage_cost": slippage_cost,
        "fees": statutory_and_brok,
        "total_cost": total_cost,
        "net_pnl": net_pnl,
    }


def flat_round_trip_cost(notional: float, sched: IntradayCostSchedule = REALISTIC_INTRADAY) -> float:
    r = round_trip_pnl(100.0, 100.0, 1, sched)
    # Exact calculation at notional:
    buy_f = one_side_fees("BUY", notional, sched)
    sell_f = one_side_fees("SELL", notional, sched)
    drag_cost = 2.0 * sched.side_drag_rate * notional
    return buy_f + sell_f + drag_cost


if __name__ == "__main__":
    print(f"Realistic RT @ 25,000: INR {flat_round_trip_cost(25000.0, REALISTIC_INTRADAY):.2f}")
    print(f"Zero-brok RT @ 25,000: INR {flat_round_trip_cost(25000.0, ZERO_BROKERAGE_INTRADAY):.2f}")
