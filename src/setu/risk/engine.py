from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class RiskLimits:
    """Versioned limits. Leverage and derivatives cannot be turned on in this build."""

    equity_risk_pct: float = 0.005
    max_daily_loss_pct: float = 0.01
    max_open_positions: int = 3
    max_capital_deployed_pct: float = 0.50
    max_position_pct: float = 0.20
    max_sector_pct: float = 0.30
    max_company_pct: float = 0.20
    max_correlation: float = 0.85
    max_turnover_pct: float = 0.50
    max_drawdown_pct: float = 0.10
    max_order_notional_pct: float = 0.15
    max_trades_per_session: int = 3
    max_order_pct_of_adtv: float = 0.02
    atr_stop_mult: float = 2.0
    max_entry_retries: int = 2
    max_chase_pct: float = 0.02
    max_hold_sessions: int = 15
    max_weekly_loss_pct: float = 1.0
    max_monthly_loss_pct: float = 1.0
    allow_leverage: bool = False
    allow_derivatives: bool = False

    def digest(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:16]


def validate_limits(limits: RiskLimits) -> None:
    if limits.allow_leverage:
        raise ValueError("Leverage is forbidden. This build will not start with allow_leverage enabled.")
    if limits.allow_derivatives:
        raise ValueError("Derivatives are forbidden. This build will not start with allow_derivatives enabled.")
    if not 0 < limits.equity_risk_pct <= 0.02:
        raise ValueError("equity_risk_pct must sit in (0, 2%].")
    if not 0 < limits.max_daily_loss_pct <= 0.05:
        raise ValueError("max_daily_loss_pct must sit in (0, 5%].")
    if limits.max_open_positions < 1:
        raise ValueError("max_open_positions must be at least 1.")
    if limits.atr_stop_mult <= 0:
        raise ValueError("atr_stop_mult must be positive.")
    if not 0 < limits.max_weekly_loss_pct <= 1:
        raise ValueError("max_weekly_loss_pct must sit in (0, 1].")
    if not 0 < limits.max_monthly_loss_pct <= 1:
        raise ValueError("max_monthly_loss_pct must sit in (0, 1].")


UNAFFORDABLE_REASONS = frozenset(
    {
        "unaffordable_share_price",
        "one_share_exceeds_risk_budget",
        "one_share_exceeds_notional_cap",
        "quantity_rounded_to_zero",
        "insufficient_cash",
        "participation_or_risk_cap",
        "fixed_costs_exceed_gross",
    }
)


def preservation_limits() -> RiskLimits:
    """Owner profile: smaller risk, week and month circuit breakers.

    These numbers are fixed. They were not searched against a backtest.
    0.25% equity risk, 1% day, 2% week, 3% month. The 15-session time stop stays.
    """
    return RiskLimits(
        equity_risk_pct=0.0025,
        max_daily_loss_pct=0.01,
        max_weekly_loss_pct=0.02,
        max_monthly_loss_pct=0.03,
    )


def small_account_limits() -> RiskLimits:
    """Two positions, a 60-session time stop, and a one-ATR initial stop.

    The preservation profile is unchanged. This factory is the small-account book
    used by the confluence search. It was fixed before that run.
    """
    return RiskLimits(
        equity_risk_pct=0.0025,
        max_daily_loss_pct=0.01,
        max_weekly_loss_pct=0.02,
        max_monthly_loss_pct=0.03,
        max_open_positions=2,
        max_hold_sessions=60,
        atr_stop_mult=1.0,
        max_trades_per_session=2,
    )


@dataclass
class PositionSnap:
    symbol: str
    company_id: str
    sector: str
    qty: int
    last_price: float


@dataclass
class Intent:
    symbol: str
    company_id: str
    sector: str
    side: str
    is_entry: bool
    instrument_type: str
    entry: float
    stop: float
    adtv_inr: float
    exchange: str = "NSE"
    correlation_to_book: float | None = None
    restricted: bool = False
    adverse_gap: float = 0.0


@dataclass
class Book:
    equity: float
    cash: float
    peak_equity: float
    day_start_equity: float
    positions: list[PositionSnap] = field(default_factory=list)
    pending_entry_notional: float = 0.0
    pending_entry_symbols: list[str] = field(default_factory=list)
    pending_entry_companies: list[str] = field(default_factory=list)
    pending_entry_sectors: dict[str, float] = field(default_factory=dict)
    trades_today: int = 0
    turnover_today: float = 0.0
    kill_switch: bool = False
    week_start_equity: float = 0.0
    month_start_equity: float = 0.0


@dataclass
class RiskDecision:
    authorised: bool
    quantity: int
    reasons: list[str]
    config_digest: str
    risk_budget_inr: float
    per_share_risk: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _floor_qty(amount: float, price: float) -> int:
    if price <= 0 or amount <= 0:
        return 0
    return max(0, int(math.floor(amount / price)))


def authorise(
    intent: Intent,
    book: Book,
    limits: RiskLimits,
    buy_variable_rate: float,
    fixed_buy_cost: float = 0.0,
) -> RiskDecision:
    """Size and authorise one order. Quantity is zero unless every check passes.

    Exits of an existing long are risk-reducing. The kill switch blocks new entries
    and does not invent liquidation orders.
    """
    validate_limits(limits)
    reasons: list[str] = []
    digest = limits.digest()
    risk_budget = book.equity * limits.equity_risk_pct
    stop_distance = intent.entry - intent.stop if intent.side.upper() == "BUY" else intent.stop - intent.entry
    # A gap through the stop can lose more than the stop distance. Size on the worse of the two.
    per_share = max(stop_distance, intent.adverse_gap)

    if intent.instrument_type.upper() != "EQ":
        return RiskDecision(False, 0, ["derivatives_or_non_equity_forbidden"], digest, risk_budget, per_share)
    if intent.restricted:
        return RiskDecision(False, 0, ["instrument_restricted"], digest, risk_budget, per_share)
    if intent.entry <= 0 or intent.stop <= 0:
        return RiskDecision(False, 0, ["non_positive_price"], digest, risk_budget, per_share)

    if not intent.is_entry:
        if intent.side.upper() != "SELL":
            return RiskDecision(False, 0, ["short_sales_forbidden"], digest, risk_budget, per_share)
        held = next((p for p in book.positions if p.symbol == intent.symbol and p.qty > 0), None)
        if held is None:
            return RiskDecision(False, 0, ["no_position_to_sell"], digest, risk_budget, per_share)
        return RiskDecision(True, held.qty, ["exit_authorised"], digest, risk_budget, per_share)

    if intent.side.upper() != "BUY":
        return RiskDecision(False, 0, ["entries_are_buys_only"], digest, risk_budget, per_share)
    if book.kill_switch:
        reasons.append("kill_switch")
    if per_share <= 0:
        reasons.append("non_positive_risk_per_share")
    if book.day_start_equity > 0:
        day_pnl = (book.equity - book.day_start_equity) / book.day_start_equity
        if day_pnl <= -limits.max_daily_loss_pct:
            reasons.append("daily_loss_limit")
    if book.week_start_equity > 0:
        week_pnl = (book.equity - book.week_start_equity) / book.week_start_equity
        if week_pnl <= -limits.max_weekly_loss_pct:
            reasons.append("weekly_loss_limit")
    if book.month_start_equity > 0:
        month_pnl = (book.equity - book.month_start_equity) / book.month_start_equity
        if month_pnl <= -limits.max_monthly_loss_pct:
            reasons.append("monthly_loss_limit")
    if book.peak_equity > 0:
        drawdown = (book.peak_equity - book.equity) / book.peak_equity
        if drawdown >= limits.max_drawdown_pct:
            reasons.append("drawdown_limit")
    open_symbols = {p.symbol for p in book.positions if p.qty > 0}
    open_symbols.update(book.pending_entry_symbols)
    if intent.symbol not in open_symbols and len(open_symbols) >= limits.max_open_positions:
        reasons.append("max_open_positions")
    if any(p.symbol == intent.symbol and p.qty > 0 for p in book.positions):
        reasons.append("averaging_down")
    if any(p.company_id == intent.company_id and p.qty > 0 for p in book.positions):
        reasons.append("company_already_open")
    if intent.company_id in book.pending_entry_companies:
        reasons.append("company_order_already_pending")
    if book.trades_today >= limits.max_trades_per_session:
        reasons.append("max_trades_per_session")
    if len(book.positions) > 0 or book.pending_entry_symbols:
        if intent.correlation_to_book is None:
            reasons.append("correlation_unavailable")
        elif intent.correlation_to_book > limits.max_correlation:
            reasons.append("correlation_limit")
    if reasons:
        return RiskDecision(False, 0, reasons, digest, risk_budget, max(per_share, 0.0))

    qty = int(math.floor(risk_budget / per_share))
    deployed = sum(p.qty * p.last_price for p in book.positions) + book.pending_entry_notional
    sector_deployed = sum(
        p.qty * p.last_price for p in book.positions if p.sector == intent.sector
    ) + book.pending_entry_sectors.get(intent.sector, 0.0)
    company_deployed = sum(
        p.qty * p.last_price for p in book.positions if p.company_id == intent.company_id
    )

    caps = [
        _floor_qty(book.equity * limits.max_position_pct - company_deployed, intent.entry),
        _floor_qty(book.equity * limits.max_sector_pct - sector_deployed, intent.entry),
        _floor_qty(book.equity * limits.max_capital_deployed_pct - deployed, intent.entry),
        _floor_qty(book.equity * limits.max_order_notional_pct, intent.entry),
        _floor_qty(book.equity * limits.max_turnover_pct - book.turnover_today, intent.entry),
    ]
    if intent.adtv_inr > 0:
        caps.append(_floor_qty(intent.adtv_inr * limits.max_order_pct_of_adtv, intent.entry))
    else:
        return RiskDecision(False, 0, ["liquidity_unknown"], digest, risk_budget, per_share)

    spendable = book.cash - fixed_buy_cost
    if spendable <= 0:
        caps.append(0)
    else:
        caps.append(_floor_qty(spendable / (1.0 + max(buy_variable_rate, 0.0)), intent.entry))
    qty = min([qty, *caps])
    if qty < 1:
        detail: list[str] = []
        if intent.entry > book.cash:
            detail.append("unaffordable_share_price")
        if per_share > 0 and math.floor(risk_budget / per_share) < 1:
            detail.append("one_share_exceeds_risk_budget")
        if _floor_qty(book.equity * limits.max_order_notional_pct, intent.entry) < 1:
            detail.append("one_share_exceeds_notional_cap")
        if not detail:
            detail.append("quantity_rounded_to_zero")
        return RiskDecision(False, 0, detail, digest, risk_budget, per_share)
    notional = qty * intent.entry
    if notional > book.cash:
        return RiskDecision(False, 0, ["insufficient_cash"], digest, risk_budget, per_share)
    return RiskDecision(True, qty, ["authorised"], digest, risk_budget, per_share)
