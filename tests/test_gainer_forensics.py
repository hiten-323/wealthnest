"""Gainer features stay behind the prior close. Fixture prices are not a market print."""

import numpy as np
import pytest

from setu.jobs.gainer_study import trial_budget
from setu.jobs.intraday_rescore import intraday_trial_count
from setu.research.enablement import MAX_DRAWDOWN, MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.strategy.candidates import TEST_START, trials
from setu.strategy.gainer_forensics import (
    BLOCKED,
    RULES,
    attach_prior,
    build_daily_gainers,
    conjunction_members,
    is_stable,
    near_high_feature,
    prior_return_feature,
    session_gainers,
)
from setu.strategy.uplift import assert_panel_before_test


def test_the_menu_is_fixed_and_the_gate_is_unchanged():
    assert len(RULES) == len(set(RULES)) == 10
    blocked = {row["id"] for row in BLOCKED}
    assert blocked.isdisjoint(RULES)
    assert "market_cap" in blocked
    assert "gap_entry" in blocked
    assert "sector_peer" in blocked
    assert trial_budget(False) == 599
    assert trial_budget(True) == 600
    from setu.strategy.event_engine import category_ids, mappings
    from setu.strategy.variants import variant_specs

    assert intraday_trial_count() == 599 + len(variant_specs()) + 16 + 10 + 3 + len(mappings()) + len(category_ids())
    assert trials() == 7
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25
    assert_panel_before_test([TEST_START.replace(year=TEST_START.year - 1)])


def test_a_later_close_does_not_change_the_prior_feature():
    close = np.arange(1, 301, dtype=float)
    prev = close - 0.5
    original = prior_return_feature(close, prev)
    changed = close.copy()
    changed[-1] = 1.0
    assert np.allclose(original[:-1], prior_return_feature(changed, prev)[:-1], equal_nan=True)
    high = near_high_feature(close)
    altered = near_high_feature(changed)
    assert np.array_equal(high[:-1], altered[:-1])
    assert not high[:252].any()


def test_a_jump_past_20_percent_is_not_called_a_gainer_and_today_is_not_the_prior_feature():
    rows = [
        _row("JUMP", 25.0, prev=10.0, open_=10.0),
        _row("REAL", 12.0, prev=10.0, open_=11.2, high=12.0, low=11.2),
        _row("FLAT", 10.0, prev=10.0, open_=10.0),
    ]
    ranked = session_gainers(rows)
    assert ranked["set_aside_large_jumps"] == 1
    assert [row["symbol"] for row in ranked["close_to_close"]] == ["REAL"]
    detailed = attach_prior(ranked["close_to_close"], [_row("REAL", 11.0, prev=10.0, open_=10.0)])
    assert detailed[0]["prior_return"] == pytest.approx(0.1)
    assert detailed[0]["close_vs_prev"] == pytest.approx(0.2)
    assert is_stable(0.20, 0.10, {str(year): 1.2 for year in range(2016, 2021)})
    assert not is_stable(0.20, 0.10, {str(year): 1.2 for year in range(2016, 2020)})
    assert not is_stable(0.04, 0.01, {str(year): 2.0 for year in range(2016, 2022)})
    assert conjunction_members(["price_under_100", "price_100_to_500", "prior_green"]) == ()
    assert conjunction_members(["prior_green", "volume_surge", "price_under_100"]) == ("prior_green", "volume_surge")


def test_no_enabled_rule_means_a_gainer_is_not_flagged():
    today = [_row("REAL", 12.0, prev=10.0, open_=11.2, high=12.0, low=11.2)]
    prior = [_row("REAL", 11.0, prev=10.0, open_=10.0)]
    section = build_daily_gainers(today, prior, session="2026-10-28", prior_session="2026-10-27", enabled_rules=[])
    assert section["flagged_in_advance"] == []
    assert section["close_to_close"][0]["symbol"] == "REAL"
    assert section["shared"]["prior_green"] == 1.0
    assert "volume_surge" in section["blocked_today"]
    assert "market_cap" in section["blocked_today"]


def _row(symbol, close, prev, open_, turnover=1_000_000, high=None, low=None):
    return {
        "symbol": symbol,
        "exchange": "NSE",
        "series": "EQ",
        "close": close,
        "prev_close": prev,
        "open": open_,
        "high": close if high is None else high,
        "low": open_ if low is None else low,
        "turnover_inr": turnover,
        "session": "2026-10-28",
    }
