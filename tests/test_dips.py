"""Dip rules stay behind the next open. The gate hurdles stay put."""

from datetime import date

import numpy as np
import pytest

from setu.jobs.dip_study import dip_trial_count
from setu.research.enablement import (
    MAX_DRAWDOWN,
    MIN_DEFLATED_SHARPE,
    MIN_PROFIT_FACTOR,
    MIN_TRADES,
    MIN_WALK_FORWARD_POSITIVE_FRACTION,
    MIN_WALK_FORWARD_WINDOWS,
)
from setu.strategy.dips import (
    CAPITALS,
    ENTRIES,
    EXITS,
    bracket_exit,
    plan_trades,
    signals,
    stcg_rate,
    stcg_tax,
    rule_ids,
)


def test_a_later_close_does_not_change_an_earlier_dip():
    close = np.linspace(100.0, 180.0, 260)
    high = close + 2.0
    low = close - 2.0
    original = signals(close, high, low)
    changed = close.copy()
    changed[-1] = 40.0
    again = signals(changed, high, low)
    for name in ENTRIES:
        assert np.array_equal(original[name][:-1], again[name][:-1])


def test_the_fill_is_the_next_open_and_a_same_bar_stop_wins():
    close = np.full(40, 100.0)
    open_ = np.full(40, 100.0)
    high = np.full(40, 101.0)
    low = np.full(40, 99.0)
    prev = np.full(40, 100.0)
    turnover = np.full(40, 2_000_000.0)
    signal = np.zeros(40, dtype=bool)
    signal[25] = True
    trades, set_aside = plan_trades(signal, open_, high, low, close, prev, turnover, "hold_5")
    assert set_aside == 0
    assert len(trades) == 1
    assert trades[0]["signal_index"] == 25
    assert trades[0]["entry_index"] == 26
    assert trades[0]["exit_index"] == 30
    assert trades[0]["raw_entry"] == 100.0
    stopped = bracket_exit(open_, np.array([120.0] + [101.0] * 39), np.array([90.0] + [99.0] * 39), close, 0, 100.0)
    assert stopped[0] == 0
    assert stopped[1] == pytest.approx(96.0)
    assert stopped[2] == "stop"
    gapped = bracket_exit(np.array([90.0] + [100.0] * 39), high, low, close, 0, 100.0)
    assert gapped[0] == 0
    assert gapped[1] == pytest.approx(90.0)
    assert gapped[2] == "gap_stop"


def test_tax_follows_the_rate_in_force_and_a_loss_is_not_taxed():
    assert stcg_rate(date(2017, 6, 1)) == pytest.approx(0.15 * 1.03)
    assert stcg_rate(date(2018, 4, 1)) == pytest.approx(0.15 * 1.04)
    assert stcg_rate(date(2024, 7, 22)) == pytest.approx(0.15 * 1.04)
    assert stcg_rate(date(2024, 7, 23)) == pytest.approx(0.20 * 1.04)
    assert stcg_tax(100.0, date(2020, 1, 2)) == pytest.approx(15.6)
    assert stcg_tax(-25.0, date(2025, 1, 2)) == 0.0


def test_the_menu_is_fixed_and_the_gate_is_unchanged():
    assert rule_ids() == tuple(f"{entry}_{exit_name}" for entry in ENTRIES for exit_name in EXITS)
    assert len(rule_ids()) == 20
    assert CAPITALS == (500.0, 25_000.0)
    assert dip_trial_count() == 737 + len(rule_ids()) * len(CAPITALS)
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25
    assert MIN_WALK_FORWARD_WINDOWS == 4
    assert MIN_WALK_FORWARD_POSITIVE_FRACTION == 0.60
