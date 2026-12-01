"""The near-high flag uses that bar only. The gate hurdles stay put."""

import numpy as np

from setu.jobs.close_near_high_study import close_near_high_trial_count
from setu.research.enablement import MAX_DRAWDOWN, MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES, MIN_WALK_FORWARD_POSITIVE_FRACTION, MIN_WALK_FORWARD_WINDOWS
from setu.strategy.close_near_high import CLOSE_NEAR_HIGH, close_near_high


def test_a_later_high_does_not_change_an_earlier_flag():
    close = np.array([10.0, 10.0, 9.0])
    high = np.array([10.0, 11.0, 12.0])
    original = close_near_high(close, high)
    changed = high.copy()
    changed[-1] = 100.0
    assert np.array_equal(original[:-1], close_near_high(close, changed)[:-1])
    assert bool(original[0])
    assert not bool(original[1])
    assert CLOSE_NEAR_HIGH == 0.95


def test_the_new_trial_is_one_and_the_gate_is_unchanged():
    assert close_near_high_trial_count() == 778
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25
    assert MIN_WALK_FORWARD_WINDOWS == 4
    assert MIN_WALK_FORWARD_POSITIVE_FRACTION == 0.60
