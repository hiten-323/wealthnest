"""Uplift catalysts. Fixture arrays are not a market print."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from setu.jobs.daily_equity import CONFIRMATIONS, attach_uplift, screen_session
from setu.jobs.uplift_study import prior_trials
from setu.research.enablement import MIN_TRADES, load_enabled_candidates
from setu.strategy.candidates import TEST_START, trials
from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER
from setu.strategy.uplift import (
    BLOCKED,
    HOLD_SESSIONS,
    SINGLES,
    apply_screens,
    assert_panel_before_test,
    catalyst_weight,
    combination_ids,
    daily_score,
    high_breakout_signal,
    hold_path_ok,
    liquid_mask,
    ma_reclaim_signal,
    rs_rank_signal,
    scored_ids,
    volume_delivery_signal,
    weight_for,
)


def test_the_catalogue_counts_every_scored_catalyst_and_leaves_2022_alone():
    scored = scored_ids()
    assert len(scored) == len(set(scored)) == 16
    assert scored[:5] == SINGLES
    assert len(combination_ids()) == 11
    assert "all_five" in combination_ids()
    blocked = {row["id"] for row in BLOCKED}
    assert blocked.isdisjoint(scored)
    assert "earnings_beat" in blocked
    assert "buyback" in blocked
    assert "usfda" in blocked
    assert "index_inclusion" in blocked
    assert "news_sentiment" in blocked
    assert prior_trials() == 573
    assert prior_trials() + len(scored) == 589
    assert HOLD_SESSIONS == 5
    assert MIN_TRADES == 30
    assert trials() == 7
    assert load_enabled_candidates() == set()
    assert "uplift" not in CONFIRMATIONS
    assert len(CONFIRMATIONS) == 6
    assert_panel_before_test([date(2021, 12, 31)])
    with pytest.raises(RuntimeError):
        assert_panel_before_test([TEST_START])


def test_a_later_close_does_not_change_an_earlier_breakout():
    close = np.arange(1, 301, dtype=float)
    changed = close.copy()
    changed[-1] = 1.0
    original = high_breakout_signal(close)
    altered = high_breakout_signal(changed)
    assert np.array_equal(original[:-1], altered[:-1])
    assert not original[:252].any()
    flat = np.full(260, 10.0)
    flat[-1] = 10.0
    assert not high_breakout_signal(flat)[-1]
    flat[-1] = 10.01
    assert high_breakout_signal(flat)[-1]


def test_volume_and_delivery_ignore_a_later_bar_and_a_thin_delivery_print():
    volume = np.ones(30)
    volume[-1] = 10.0
    delivery = np.full(30, 60.0)
    close = np.linspace(100, 110, 30)
    prev = close - 0.2
    fired = volume_delivery_signal(volume, delivery, close, prev)
    quieter = volume.copy()
    quieter[-1] = 1.0
    assert np.array_equal(fired[:-1], volume_delivery_signal(quieter, delivery, close, prev)[:-1])
    assert fired[-1]
    thin = delivery.copy()
    thin[-1] = 49.0
    assert not volume_delivery_signal(volume, thin, close, prev)[-1]
    red = close.copy()
    red[-1] = prev[-1]
    assert not volume_delivery_signal(volume, delivery, red, prev)[-1]


def test_a_moving_average_reclaim_does_not_read_the_next_close():
    close = np.linspace(100, 80, 80)
    prev = np.roll(close, 1)
    prev[0] = np.nan
    signal = ma_reclaim_signal(close, prev)
    average = pd.Series(close).rolling(50).mean()
    manual = (close > average.to_numpy()) & (prev <= average.shift(1).to_numpy())
    manual = np.where(np.isfinite(average.to_numpy()) & np.isfinite(average.shift(1).to_numpy()), manual, False)
    assert np.array_equal(signal, manual)
    changed = close.copy()
    changed[-1] = 1_000.0
    assert np.array_equal(signal[:-1], ma_reclaim_signal(changed, prev)[:-1])


def test_relative_strength_rank_uses_that_row_and_only_the_stronger_name():
    rows = 25
    close = np.column_stack([np.linspace(100, 120, rows), np.full(rows, 100.0)])
    nifty = np.full(rows, 100.0)
    eligible = np.ones(close.shape, dtype=bool)
    signal = rs_rank_signal(close, nifty, eligible)
    assert signal[-1, 0]
    assert not signal[-1, 1]
    changed = close.copy()
    changed[-1, 0] = 50.0
    altered = rs_rank_signal(changed, nifty, eligible)
    assert np.array_equal(signal[:-1], altered[:-1])
    ineligible = eligible.copy()
    ineligible[:, 0] = False
    hidden = rs_rank_signal(close, nifty, ineligible)
    assert not hidden[:, 0].any()


def test_a_missing_print_is_not_used_as_a_price():
    opens = np.array([10.0, 11.0, 12.0, np.nan, 14.0])
    closes = np.array([10.5, 11.5, 12.5, 13.5, 14.5])
    assert hold_path_ok(opens, closes, 0, 2)
    assert not hold_path_ok(opens, closes, 1, 2)
    closes = closes.copy()
    closes[1] = np.nan
    assert not hold_path_ok(opens, closes, 0, 2)
    opens = opens.copy()
    opens[0] = 0.0
    closes[1] = 11.5
    assert not hold_path_ok(opens, closes, 0, 2)


def test_weights_are_the_single_catalysts_own_edge_and_the_screen_drops_illiquid_names():
    assert catalyst_weight(False, 100) == 0.0
    assert catalyst_weight(True, -5) == 0.0
    assert catalyst_weight(True, 0) == 0.0
    assert catalyst_weight(True, float("nan")) == 0.0
    assert catalyst_weight(True, None) == 0.0
    assert catalyst_weight(True, 10) == 10.0
    assert weight_for("all_five", True, 10) == 0.0
    assert weight_for("high_breakout__bulk_buyer", True, 10) == 0.0
    assert weight_for("bulk_buyer", True, 10) == 10.0
    assert daily_score({"high_breakout": True, "bulk_buyer": False}, {"high_breakout": 0.0, "bulk_buyer": 4.0}) == 0.0
    assert daily_score({"high_breakout": True, "bulk_buyer": True}, {"high_breakout": 0.0, "bulk_buyer": 4.0}) == 4.0
    turnover = np.array([MIN_MEDIAN_TURNOVER - 1, MIN_MEDIAN_TURNOVER, np.nan])
    assert list(liquid_mask(turnover)) == [False, True, False]
    signal = np.array([True, True, True])
    base_ok = np.array([True, False, True])
    assert list(apply_screens(signal, base_ok, turnover)) == [False, False, False]


def test_a_failed_or_uncomputable_catalyst_does_not_create_an_order(monkeypatch):
    def _shadow(root=None):
        return {
            "status": "attached",
            "enabled": ["high_breakout"],
            "passed": 1,
            "tried": 16,
            "trials": 589,
            "weights": {"high_breakout": 10.0},
            "blocked": list(BLOCKED),
            "variants": [{"id": "high_breakout", "kind": "single", "pass": True, "plain": "high_breakout: PASS."}],
        }

    monkeypatch.setattr("setu.jobs.daily_equity.load_uplift_shadow", _shadow)
    screened = screen_session(
        [
            {
                "symbol": "LIQUID",
                "exchange": "NSE",
                "series": "EQ",
                "close": 40.0,
                "turnover_inr": 5_000_000,
                "session": "2026-10-26",
                "stop": None,
            }
        ],
        gate={"cleared": False, "records": [], "note": "Stored combination failed."},
        session="2026-10-26",
    )
    assert screened["orders"] == []
    assert screened["decision"] == "NO_TRADE"
    assert screened["uplift_order"] is False
    assert screened["uplift"]["enabled"] == ["high_breakout"]
    assert "one day" in screened["uplift_pilot"]
    monkeypatch.setattr(
        "setu.jobs.daily_equity.load_uplift_shadow",
        lambda root=None: {
            "status": "attached",
            "enabled": [],
            "passed": 0,
            "tried": 16,
            "trials": 589,
            "weights": {},
            "blocked": list(BLOCKED),
            "variants": [],
        },
    )
    failed = attach_uplift({"orders": [], "decision": "NO_TRADE"})
    assert failed["orders"] == []
    assert failed["decision"] == "NO_TRADE"
    assert failed["uplift_order"] is False
    assert "shadow ranking" in failed["uplift_pilot"]
