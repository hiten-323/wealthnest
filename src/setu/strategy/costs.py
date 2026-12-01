from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class CostSchedule:
    """Equity delivery charges.

    Statutory rates are the published cash-market figures used from 1 April 2026:
    STT 0.1% on delivery buy and sell, NSE transaction charge ₹306.99 per crore,
    IPFT ₹0.01 per crore (NSE/FA/73061, 27 February 2026), SEBI turnover fee
    ₹10 per crore, stamp duty 0.015% on the delivery buyer (uniform rate since
    1 July 2020). GST is 18% on brokerage, exchange transaction charges, SEBI
    fee and IPFT. BSE cash transaction charge is 0.00375% (broker tariff cards
    quoting the exchange schedule).

    Brokerage defaults to zero, which matches several discount-broker delivery
    tariffs and is not a statutory rate. `dp_charge_inr` is a depository debit
    assumption (₹13.50 plus 18% GST) charged once per sell, not a statutory rate.
    Replace both with the owner's actual broker and DP tariff before any live use.
    Spread and slippage are model assumptions, not exchange fees.
    """

    name: str = "india_equity_delivery_2026_04"
    stt_delivery: float = 0.001
    stt_on_buy: bool = True
    nse_exchange_txn: float = 0.000030699
    bse_exchange_txn: float = 0.0000375
    sebi_fee: float = 0.000001
    ipft: float = 0.000000001
    stamp_buy: float = 0.00015
    gst: float = 0.18
    brokerage_pct: float = 0.0
    brokerage_flat_inr: float = 0.0
    brokerage_cap_inr: float | None = None
    dp_charge_inr: float = 15.93
    half_spread_bps: float = 2.0
    slippage_bps: float = 5.0

    def exchange_txn_rate(self, exchange: str) -> float:
        key = exchange.upper()
        if key == "NSE":
            return self.nse_exchange_txn
        if key == "BSE":
            return self.bse_exchange_txn
        raise ValueError(f"Unsupported exchange for the cost model: {exchange}")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class CostBreakdown:
    stt: float
    exchange_txn: float
    sebi: float
    ipft: float
    stamp: float
    brokerage: float
    gst: float
    dp: float

    @property
    def total(self) -> float:
        return (
            self.stt
            + self.exchange_txn
            + self.sebi
            + self.ipft
            + self.stamp
            + self.brokerage
            + self.gst
            + self.dp
        )

    def to_dict(self) -> dict[str, float]:
        payload = asdict(self)
        payload["total"] = round(self.total, 4)
        return payload


def _brokerage(turnover: float, schedule: CostSchedule) -> float:
    variable = turnover * schedule.brokerage_pct
    flat = schedule.brokerage_flat_inr
    if schedule.brokerage_pct and schedule.brokerage_cap_inr is not None:
        amount = min(variable, schedule.brokerage_cap_inr)
    elif schedule.brokerage_pct and flat:
        amount = min(variable, flat)
    elif flat and not schedule.brokerage_pct:
        amount = flat
    else:
        amount = variable
    return amount


def trade_costs(side: str, turnover: float, exchange: str, schedule: CostSchedule | None = None) -> CostBreakdown:
    """Statutory and configured costs for one delivery-side fill. `turnover` is price times quantity."""
    if turnover < 0:
        raise ValueError("turnover cannot be negative")
    schedule = schedule or CostSchedule()
    side = side.upper()
    if side not in {"BUY", "SELL"}:
        raise ValueError(f"side must be BUY or SELL, got {side}")
    stt = 0.0 if side == "BUY" and not schedule.stt_on_buy else turnover * schedule.stt_delivery
    exchange_txn = turnover * schedule.exchange_txn_rate(exchange)
    sebi = turnover * schedule.sebi_fee
    ipft = turnover * schedule.ipft
    stamp = turnover * schedule.stamp_buy if side == "BUY" else 0.0
    brokerage = _brokerage(turnover, schedule)
    gst = schedule.gst * (brokerage + exchange_txn + sebi + ipft)
    dp = schedule.dp_charge_inr if side == "SELL" else 0.0
    return CostBreakdown(
        stt=stt,
        exchange_txn=exchange_txn,
        sebi=sebi,
        ipft=ipft,
        stamp=stamp,
        brokerage=brokerage,
        gst=gst,
        dp=dp,
    )


def variable_cost_rate(side: str, exchange: str, schedule: CostSchedule | None = None) -> float:
    """Cost fraction that scales with turnover. Flat DP and flat brokerage are excluded."""
    schedule = schedule or CostSchedule()
    probe = CostSchedule(
        name=schedule.name,
        stt_delivery=schedule.stt_delivery,
        stt_on_buy=schedule.stt_on_buy,
        nse_exchange_txn=schedule.nse_exchange_txn,
        bse_exchange_txn=schedule.bse_exchange_txn,
        sebi_fee=schedule.sebi_fee,
        ipft=schedule.ipft,
        stamp_buy=schedule.stamp_buy,
        gst=schedule.gst,
        brokerage_pct=schedule.brokerage_pct,
        brokerage_flat_inr=0.0,
        brokerage_cap_inr=None,
        dp_charge_inr=0.0,
        half_spread_bps=schedule.half_spread_bps,
        slippage_bps=schedule.slippage_bps,
    )
    return trade_costs(side, 1.0, exchange, probe).total


def round_trip_variable_rate(exchange: str, schedule: CostSchedule | None = None) -> float:
    schedule = schedule or CostSchedule()
    return variable_cost_rate("BUY", exchange, schedule) + variable_cost_rate("SELL", exchange, schedule)


def round_trip_cost(notional: float, exchange: str, schedule: CostSchedule | None = None) -> float:
    """Buy plus sell, including the flat DP debit on the sell."""
    schedule = schedule or CostSchedule()
    return trade_costs("BUY", notional, exchange, schedule).total + trade_costs("SELL", notional, exchange, schedule).total


def gross_two_r(entry: float, stop: float, qty: int) -> float:
    """Rupee gain if price travels two times the initial risk. Not a forecast."""
    if qty < 1 or entry <= stop:
        return 0.0
    return (entry - stop) * 2.0 * qty


def intraday_schedule() -> CostSchedule:
    """Same-day equity square-off. No DP charge and no leverage.

    STT is 0.025% on the sell. Stamp is 0.003% on the buy. Exchange transaction
    charges, the SEBI fee, IPFT, and GST stay on the same bases as the delivery
    schedule. Brokerage is the configured non-statutory rate, which is zero:
    this book did not switch on a per-order broker tariff. Position size is
    limited to cash. There is no MIS margin multiplier and no F&O.
    """
    return CostSchedule(
        name="india_equity_intraday_2026_04",
        stt_delivery=0.00025,
        stt_on_buy=False,
        stamp_buy=0.00003,
        dp_charge_inr=0.0,
        brokerage_pct=0.0,
        brokerage_flat_inr=0.0,
    )


def intraday_flat_round_trip(notional: float, daily_loss_pct: float = 0.01) -> dict:
    """Cost of buying and selling the same notional, plus the spread and slippage drag."""
    schedule = intraday_schedule()
    statutory = round_trip_cost(notional, "NSE", schedule)
    drag = 2.0 * execution_drag_rate(schedule) * float(notional)
    total = statutory + drag
    limit = float(notional) * daily_loss_pct
    return {
        "name": schedule.name,
        "notional": float(notional),
        "brokerage_inr": 0.0,
        "dp_inr": 0.0,
        "statutory_round_trip": statutory,
        "drag": drag,
        "flat_round_trip": total,
        "daily_loss_limit": limit,
        "exceeds_daily_loss_limit": total > limit,
    }


def execution_drag_rate(schedule: CostSchedule | None = None) -> float:
    """Assumed half-spread plus slippage, applied on each side, as a fraction of price."""
    schedule = schedule or CostSchedule()
    return (schedule.half_spread_bps + schedule.slippage_bps) / 10_000.0
