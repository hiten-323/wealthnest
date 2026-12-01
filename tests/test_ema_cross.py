"""The EMA cross is known at the close. A later close is not an input."""

import numpy as np

from setu.jobs.ema_study import ema_trial_count
from setu.research.enablement import MAX_DRAWDOWN, MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.strategy.ema_cross import ema_cross_signals
from setu.strategy.tradingagents_review import ASSESSMENT


def test_a_later_close_does_not_change_an_earlier_cross():
    close = np.array([10, 10, 10, 10, 11, 12, 13, 14, 15, 16, 17, 18, 16, 14, 12, 10, 9, 8, 7, 6, 5, 4, 3, 8, 12], dtype=float)
    up, down = ema_cross_signals(close)
    changed = close.copy()
    changed[-1] = 1.0
    up2, down2 = ema_cross_signals(changed)
    assert np.array_equal(up[:-1], up2[:-1])
    assert np.array_equal(down[:-1], down2[:-1])
    assert not (up & down).any()


def test_the_new_trials_are_the_two_daily_cost_variants_and_the_gate_is_unchanged():
    assert ema_trial_count() == 719
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25


def test_tradingagents_is_not_run_and_holds_no_key():
    assert ASSESSMENT["licence"] == "Apache-2.0"
    assert ASSESSMENT["gated"] is False
    assert ASSESSMENT["enabled"] is False
    assert ASSESSMENT["paid_key_added"] is False
    assert ASSESSMENT["orders_sent"] is False
    assert "RELIANCE.NS" in ASSESSMENT["nse"]
    assert "not point-in-time-safe" in ASSESSMENT["point_in_time"]
