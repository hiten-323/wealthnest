from datetime import date

import pandas as pd
import pytest

from setu.config import Settings
from setu.research.capital import affordability_delta, drag_delta, first_net_positive, thousand_versus_five_hundred
from setu.risk.engine import Book, Intent, authorise, preservation_limits
from setu.strategy.costs import CostSchedule, round_trip_cost


def _book(equity: float) -> Book:
    return Book(
        equity=equity,
        cash=equity,
        peak_equity=equity,
        day_start_equity=equity,
        week_start_equity=equity,
        month_start_equity=equity,
    )


def _intent(**kwargs) -> Intent:
    base = dict(
        symbol="CHEAP",
        company_id="INE-TEST",
        sector="Test",
        side="BUY",
        is_entry=True,
        instrument_type="EQ",
        entry=40.0,
        stop=39.0,
        adtv_inr=500_000_000,
    )
    base.update(kwargs)
    return Intent(**base)


def test_default_capital_is_five_hundred():
    assert Settings().starting_equity == 500.0


def test_share_above_both_balances_is_unaffordable():
    limits = preservation_limits()
    for capital in (500.0, 1_000.0):
        decision = authorise(_intent(entry=1_200.0, stop=1_150.0), _book(capital), limits, buy_variable_rate=0.002)
        assert not decision.authorised
        assert "unaffordable_share_price" in decision.reasons


def test_one_thousand_still_cannot_fund_one_share_of_risk():
    limits = preservation_limits()
    # 0.25% of 500 is ₹1.25. 0.25% of 1,000 is ₹2.50. The stop is ₹4 away.
    low = authorise(_intent(entry=80.0, stop=76.0), _book(500.0), limits, buy_variable_rate=0.002)
    high = authorise(_intent(entry=80.0, stop=76.0), _book(1_000.0), limits, buy_variable_rate=0.002)
    assert "one_share_exceeds_risk_budget" in low.reasons
    assert "one_share_exceeds_risk_budget" in high.reasons
    assert low.quantity == 0
    assert high.quantity == 0


def test_one_thousand_buys_a_second_share_when_the_stop_fits():
    limits = preservation_limits()
    # Per-share risk is ₹1. Budget at 500 is ₹1.25, so one share. At 1,000 it is ₹2.50, so two.
    # Notional cap is 15%: ₹75 at 500 and ₹150 at 1,000. The ₹40 share fits both.
    low = authorise(_intent(entry=40.0, stop=39.0), _book(500.0), limits, buy_variable_rate=0.0)
    high = authorise(_intent(entry=40.0, stop=39.0), _book(1_000.0), limits, buy_variable_rate=0.0)
    assert low.authorised and low.quantity == 1
    assert high.authorised and high.quantity == 2
    assert high.risk_budget_inr == pytest.approx(2.5)
    assert low.risk_budget_inr == pytest.approx(1.25)


def test_next_close_is_the_next_risk_budget():
    limits = preservation_limits()
    opened = authorise(_intent(entry=40.0, stop=39.0), _book(500.0), limits, buy_variable_rate=0.0)
    compounded = authorise(_intent(entry=40.0, stop=39.0), _book(520.0), limits, buy_variable_rate=0.0)
    assert opened.quantity == 1
    assert compounded.risk_budget_inr == pytest.approx(1.30)
    assert compounded.quantity == 1


def test_flat_dp_is_a_larger_fraction_of_five_hundred():
    schedule = CostSchedule()
    # One share at ₹40. The sell carries the flat DP debit.
    cost = round_trip_cost(40.0, "NSE", schedule)
    assert cost > schedule.dp_charge_inr
    assert cost / 500.0 > cost / 1_000.0
    assert schedule.dp_charge_inr / 500.0 == pytest.approx(0.03186)
    assert schedule.dp_charge_inr / 1_000.0 == pytest.approx(0.01593)


def test_thousand_statement_follows_the_measured_delta():
    same = {
        "price_affordable_symbol_days": 0,
        "notional_affordable_symbol_days": 0,
        "risk_affordable_symbol_days": 0,
        "authorised_symbol_days": 0,
        "symbols_price_affordable": 0,
        "symbols_authorised": 0,
    }
    text = " ".join(thousand_versus_five_hundred(same, {"cost_drag_pct_of_start": 0.0, "trades": 0, "unaffordable_signals": 0, "costs": 0.0}))
    assert "same number of symbol-sessions" in text
    moved = dict(same)
    moved["authorised_symbol_days"] = 4
    moved["symbols_authorised"] = 1
    moved_text = " ".join(
        thousand_versus_five_hundred(moved, {"cost_drag_pct_of_start": 0.01, "trades": 1, "unaffordable_signals": -2, "costs": 10.0})
    )
    assert "4" in moved_text
    assert "0.010000" in moved_text


def test_net_positive_is_the_smallest_tested_capital():
    rows = [
        {"starting_equity": 500.0, "net_positive": False},
        {"starting_equity": 1_000.0, "net_positive": False},
        {"starting_equity": 10_000.0, "net_positive": True},
    ]
    assert first_net_positive(rows) == 10_000.0
    assert first_net_positive([{"starting_equity": 500.0, "net_positive": False}]) is None


def test_delta_is_high_minus_low():
    low = {"price_affordable_symbol_days": 1, "notional_affordable_symbol_days": 0, "risk_affordable_symbol_days": 0, "authorised_symbol_days": 0, "symbols_price_affordable": 1, "symbols_authorised": 0}
    high = {"price_affordable_symbol_days": 3, "notional_affordable_symbol_days": 1, "risk_affordable_symbol_days": 0, "authorised_symbol_days": 0, "symbols_price_affordable": 2, "symbols_authorised": 0}
    assert affordability_delta(low, high)["price_affordable_symbol_days"] == 2
    assert drag_delta({"cost_drag_pct_of_start": 0.02, "costs": 10, "trades": 1, "unaffordable_signals": 5}, {"cost_drag_pct_of_start": 0.01, "costs": 100, "trades": 4, "unaffordable_signals": 2})["trades"] == 3


def test_census_counts_a_cheap_name_and_skips_an_expensive_one():
    from setu.backtest.engine import SymbolMeta
    from setu.research.capital import census_affordability

    days = pd.bdate_range("2024-01-02", periods=30)
    cheap = _frame(days, 40.0)
    dear = _frame(days, 2_000.0)
    meta = {
        "CHEAP": SymbolMeta("CHEAP", "C1", "Test", "Cheap"),
        "DEAR": SymbolMeta("DEAR", "C2", "Test", "Dear"),
    }
    # ATR needs a few bars. The last sessions are enough for a count, not a market claim.
    found = census_affordability(
        {"CHEAP": cheap, "DEAR": dear},
        meta,
        preservation_limits(),
        CostSchedule(),
        (500.0, 1_000.0),
        start=date(2024, 1, 1),
        end=date(2024, 12, 31),
    )
    assert found[500.0]["symbols_price_affordable"] == 1
    assert found[1_000.0]["symbols_price_affordable"] == 1
    assert "DEAR" not in found[1_000.0]["authorised_symbols"]


def _frame(days, price: float) -> pd.DataFrame:
    rows = []
    value = price
    for _day in days:
        value *= 1.001
        rows.append({"open": value * 0.999, "high": value * 1.002, "low": value * 0.998, "close": value, "volume": 2_000_000})
    return pd.DataFrame(rows, index=[day.date() for day in days])
