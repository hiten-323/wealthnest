import pytest

from setu.risk.engine import Book, Intent, PositionSnap, RiskLimits, authorise, validate_limits
from setu.strategy.costs import CostSchedule, variable_cost_rate


def _book(**kwargs) -> Book:
    base = dict(equity=1_000_000, cash=1_000_000, peak_equity=1_000_000, day_start_equity=1_000_000)
    base.update(kwargs)
    return Book(**base)


def _buy(**kwargs) -> Intent:
    base = dict(
        symbol="RELIANCE",
        company_id="INE002A01018",
        sector="Oil Gas & Consumable Fuels",
        side="BUY",
        is_entry=True,
        instrument_type="EQ",
        entry=100.0,
        stop=95.0,
        adtv_inr=500_000_000,
    )
    base.update(kwargs)
    return Intent(**base)


def test_quantity_is_risk_budget_over_stop_distance():
    decision = authorise(_buy(), _book(), RiskLimits(), buy_variable_rate=0.002)
    assert decision.authorised
    assert decision.quantity == 1000  # 1_000_000 * 0.5% / 5


def test_cash_and_notional_caps_bind():
    decision = authorise(_buy(), _book(cash=50_000), RiskLimits(), buy_variable_rate=variable_cost_rate("BUY", "NSE"))
    assert decision.authorised
    assert decision.quantity < 1000
    assert decision.quantity >= 1


def test_zero_quantity_rejects():
    decision = authorise(_buy(adtv_inr=1_000), _book(), RiskLimits(), buy_variable_rate=0.002)
    assert not decision.authorised
    assert decision.quantity == 0
    assert "quantity_rounded_to_zero" in decision.reasons


def test_flat_stop_rejects():
    decision = authorise(_buy(stop=100), _book(), RiskLimits(), buy_variable_rate=0)
    assert not decision.authorised
    assert "non_positive_risk_per_share" in decision.reasons


def test_daily_loss_blocks_entries():
    book = _book(equity=990_000, day_start_equity=1_000_000, cash=990_000)
    decision = authorise(_buy(), book, RiskLimits(), buy_variable_rate=0)
    assert "daily_loss_limit" in decision.reasons


def test_kill_switch_blocks_entries_not_exits():
    book = _book(kill_switch=True, positions=[PositionSnap("RELIANCE", "INE002A01018", "Oil", 10, 100)])
    assert "kill_switch" in authorise(_buy(), book, RiskLimits(), 0).reasons
    exit_decision = authorise(
        _buy(side="SELL", is_entry=False, entry=100, stop=90),
        book,
        RiskLimits(),
        0,
    )
    assert exit_decision.authorised
    assert exit_decision.quantity == 10


def test_derivatives_and_leverage_cannot_be_enabled():
    assert not authorise(_buy(instrument_type="FUT"), _book(), RiskLimits(), 0).authorised
    with pytest.raises(ValueError):
        validate_limits(RiskLimits(allow_leverage=True))
    with pytest.raises(ValueError):
        authorise(_buy(), _book(), RiskLimits(allow_derivatives=True), 0)


def test_second_name_needs_a_correlation():
    book = _book(positions=[PositionSnap("TCS", "INE467B01029", "Information Technology", 10, 100)], cash=900_000)
    missing = authorise(_buy(), book, RiskLimits(), 0)
    assert "correlation_unavailable" in missing.reasons
    high = authorise(_buy(correlation_to_book=0.9), book, RiskLimits(), 0)
    assert "correlation_limit" in high.reasons


def test_costs_are_in_the_cash_cap():
    schedule = CostSchedule()
    rate = variable_cost_rate("BUY", "NSE", schedule)
    decision = authorise(_buy(), _book(), RiskLimits(), buy_variable_rate=rate, fixed_buy_cost=schedule.brokerage_flat_inr)
    notional = decision.quantity * 100
    assert notional * (1 + rate) <= 1_000_000
