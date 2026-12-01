"""Rules that were fixed before the evidence search."""

from datetime import date

from setu.research.enablement import MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.risk.engine import preservation_limits, small_account_limits
from setu.strategy.confluence import (
    blocked_entry,
    confluence_count,
    delivery_spike,
    earnings_consistent,
    evidence_trials,
    institution_buyer,
    is_equity_buyback,
    low_vol_threshold,
    upper_median,
)
from setu.strategy.lowprice import PRICE_CAP


def test_trial_budget_is_the_idea_tuple():
    assert evidence_trials() == 18


def test_gate_hurdles_are_unchanged():
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert preservation_limits().max_hold_sessions == 15
    assert preservation_limits().atr_stop_mult == 2.0
    assert small_account_limits().max_open_positions == 2
    assert small_account_limits().max_hold_sessions == 60
    assert small_account_limits().atr_stop_mult == 1.0


def test_institution_names_match_funds_and_not_operating_companies():
    assert institution_buyer("SBI MUTUAL FUND")
    assert institution_buyer("PPFAS MUTUAL FUND")
    assert institution_buyer("PARAG PARIKH FLEXI CAP")
    assert institution_buyer("HDFC MF")
    assert institution_buyer("NIPPON LIFE INDIA TRUSTEE LTD")
    assert institution_buyer("SOME FPI LTD")
    assert not institution_buyer("HDFC BANK LTD")
    assert not institution_buyer("RELIANCE INDUSTRIES")
    assert not institution_buyer("CLICK")
    assert not institution_buyer("AFFILIATED CORP")
    assert not institution_buyer("")


def test_delivery_spike_needs_price_up_and_quantity():
    assert delivery_spike(70, 12, 10, 150, 100)
    assert not delivery_spike(59.9, 12, 10, 150, 100)
    assert not delivery_spike(70, 10, 10, 150, 100)
    assert not delivery_spike(70, 12, 10, 149, 100)
    assert not delivery_spike(None, 12, 10, 150, 100)


def test_missing_evidence_does_not_add_a_point():
    assert confluence_count({}) == 0
    assert confluence_count({"delivery": True, "earnings": False, "pledge": True}) == 1


def test_four_rising_positive_quarters_are_required():
    assert earnings_consistent([1, 2, 3, 4])
    assert not earnings_consistent([1, 2, 3])
    assert not earnings_consistent([1, 2, 2, 3])
    assert not earnings_consistent([-1, 2, 3, 4])
    assert not earnings_consistent([1, 2, None, 4])


def test_buyback_blurbs_exclude_debentures():
    assert is_equity_buyback("Public Announcement - Buyback of Shares", "buyback of equity")
    assert not is_equity_buyback("Buyback", "Buy-Back of Non-Convertible Debentures")
    assert not is_equity_buyback("Updates", "buyback mentioned only in the body")


def test_calendar_blocks_only_the_declared_days():
    assert blocked_entry(date(2019, 5, 23))
    assert blocked_entry(date(2019, 7, 5))
    assert not blocked_entry(date(2019, 5, 22))


def test_low_vol_needs_enough_names():
    assert low_vol_threshold([0.1] * 29) is None
    threshold = low_vol_threshold(list(range(30)))
    assert threshold == 7


def test_price_cap_constant_stays_put():
    assert PRICE_CAP == 50


def test_upper_median_matches_the_liquidity_order_statistic():
    values = [float(value) for value in range(20)]
    assert upper_median(values) == sorted(values)[len(values) // 2]
