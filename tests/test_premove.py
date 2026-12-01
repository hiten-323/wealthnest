"""Pre-move features stay behind the next open. The gate hurdles stay put."""

from datetime import date, datetime

import numpy as np

from setu.jobs.ema_study import ema_trial_count
from setu.jobs.premove_study import _to_entry, premove_trial_count
from setu.research.enablement import (
    MAX_DRAWDOWN,
    MIN_DEFLATED_SHARPE,
    MIN_PROFIT_FACTOR,
    MIN_TRADES,
    MIN_WALK_FORWARD_POSITIVE_FRACTION,
    MIN_WALK_FORWARD_WINDOWS,
)
from setu.strategy.premove import (
    BLOCKED,
    EXITS,
    FEATURES,
    announcement_kind,
    delivery_spike,
    first_entry_session,
    gainer_day,
    prior_gap_flag,
    recent_bulk,
    relative_strength_20,
    relative_strength_prior,
    rule_ids,
    volume_build,
)


def test_announcement_clock_uses_the_next_open_after_the_print():
    sessions = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 6)]
    assert first_entry_session(sessions, datetime(2020, 1, 2, 8, 0)) == date(2020, 1, 2)
    assert first_entry_session(sessions, datetime(2020, 1, 2, 9, 15)) == date(2020, 1, 3)
    assert first_entry_session(sessions, datetime(2020, 1, 2, 14, 0)) == date(2020, 1, 3)
    assert first_entry_session(sessions, datetime(2020, 1, 2, 18, 0)) == date(2020, 1, 3)
    assert first_entry_session(sessions, datetime(2020, 1, 4, 8, 0)) == date(2020, 1, 6)
    assert announcement_kind("Financial Result Updates") == "results"
    assert announcement_kind("Board Meeting intimation") == "board"
    assert announcement_kind("Disclosure under SEBI Takeover Regulations") == "other"


def test_delivery_and_volume_medians_exclude_today_and_ignore_a_later_bar():
    delivery = np.array([10.0] * 20 + [100.0])
    assert not delivery_spike(delivery[:-1])[-1]
    assert bool(delivery_spike(delivery)[-1])
    changed = delivery.copy()
    changed[-1] = 0.0
    assert np.array_equal(delivery_spike(delivery)[:-1], delivery_spike(changed)[:-1])
    volume = np.array([5.0] * 20 + [20.0])
    assert not volume_build(volume[:-1])[-1]
    assert bool(volume_build(volume)[-1])
    quieter = volume.copy()
    quieter[-1] = 1.0
    assert np.array_equal(volume_build(volume)[:-1], volume_build(quieter)[:-1])


def test_a_later_bar_does_not_change_gap_strength_or_bulk():
    open_ = np.array([10.0, 10.2, 11.0, 10.0])
    prev = np.array([10.0, 10.0, 10.0, 10.0])
    gap = prior_gap_flag(open_, prev)
    assert list(gap) == [False, True, True, False]
    moved = open_.copy()
    moved[-1] = 50.0
    assert np.array_equal(gap[:-1], prior_gap_flag(moved, prev)[:-1])
    close = np.array([10.0, 11.0, 11.0, 12.0])
    nifty = np.array([100.0, 100.0, 110.0, 110.0])
    strength = relative_strength_prior(close, prev, nifty)
    assert list(strength) == [False, True, False, True]
    altered = close.copy()
    altered[-1] = 1.0
    assert np.array_equal(strength[:-1], relative_strength_prior(altered, prev, nifty)[:-1])
    path = np.arange(1, 30, dtype=float)
    market = path.copy()
    long_strength = relative_strength_20(path, market)
    assert not long_strength.any()
    jumped = path.copy()
    jumped[-1] = 1000.0
    again = relative_strength_20(jumped, market)
    assert np.array_equal(long_strength[:-1], again[:-1])
    assert bool(again[-1])
    deal = np.zeros(10, dtype=bool)
    deal[3] = True
    window = recent_bulk(deal, 5)
    later = deal.copy()
    later[-1] = True
    assert np.array_equal(window[:-1], recent_bulk(later, 5)[:-1])
    assert not gainer_day(np.array(25.0), np.array(25.0), np.array(24.0), np.array(10.0))


def test_the_same_open_gap_and_sector_are_not_trials_and_the_gate_is_unchanged():
    blocked = {row["id"] for row in BLOCKED}
    assert {"sector_momentum", "corporate_action_calendar", "same_open_gap"} <= blocked
    identities = rule_ids(True)
    assert identities == tuple(f"{feature}_{exit_name}" for feature in FEATURES for exit_name in EXITS)
    assert "bulk_5d_close" in identities
    assert "same_open_gap" not in identities
    assert "sector_momentum" not in identities
    assert len(rule_ids(False)) == len(identities) - len(EXITS)
    assert ema_trial_count() == 719
    assert premove_trial_count(True) == 719 + len(identities)
    assert premove_trial_count(False) == 719 + len(rule_ids(False))
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25
    assert MIN_WALK_FORWARD_WINDOWS == 4
    assert MIN_WALK_FORWARD_POSITIVE_FRACTION == 0.60
    flag = np.array([[False, True], [True, False], [False, False]])
    shifted = _to_entry(flag)
    assert shifted[0].sum() == 0
    assert np.array_equal(shifted[1], flag[0])
    assert np.array_equal(shifted[2], flag[1])
