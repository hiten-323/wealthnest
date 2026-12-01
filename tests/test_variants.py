"""Each new signal stays behind the close that produced it. Fixture prices are not a market print."""

from datetime import date, timedelta

import numpy as np

from setu.strategy.candidates import TEST_START, trials
from setu.strategy.costs import CostSchedule, execution_drag_rate, trade_costs
from setu.strategy.variants import (
    TRUE_PRIOR_TRIALS,
    beta_bucket_mask,
    blocked_specs,
    gap_volume_signal,
    is_near_miss,
    mean_reversion_signal,
    round_trip_pnl,
    rs_signal,
    tight_breakout_signal,
    trial_count,
    variant_specs,
)
from setu.research.enablement import load_enabled_candidates


def _days(count: int) -> list[date]:
    found = []
    cursor = date(2016, 1, 4)
    while len(found) < count:
        if cursor.weekday() < 5:
            found.append(cursor)
        cursor += timedelta(days=1)
    return found


def test_the_grid_counts_every_scored_variant_and_leaves_missing_sources_out():
    specs = variant_specs()
    ids = [row.id for row in specs]
    assert len(ids) == len(set(ids))
    assert len(specs) >= 60
    lookbacks = {row.lookback for row in specs if row.family == "relative_strength"}
    holds = {row.hold for row in specs}
    assert {3, 5, 10, 20} <= lookbacks
    assert {0, 1, 3, 5, 10} <= holds
    assert any(row.delivery == "minimum" and row.delivery_min == 60 for row in specs)
    assert any(row.beta_high == 0 and row.beta_catalyst for row in specs)
    assert any(row.family == "gap_volume" for row in specs)
    assert any(row.family == "breakout" for row in specs)
    assert any(row.family == "bulk_follow" for row in specs)
    assert any(row.family == "liquid_mean_reversion" for row in specs)
    assert any(row.family == "combination" for row in specs)
    blocked = {row["id"] for row in blocked_specs()}
    assert blocked.isdisjoint(ids)
    assert "post_results_drift" in blocked
    assert "mf_portfolio_additions" in blocked
    assert "index_inclusion_candidates" in blocked
    assert "sector_filter" in blocked
    assert "intraday_tick" in blocked
    assert trial_count(len(specs)) == TRUE_PRIOR_TRIALS + len(specs)
    assert all(row.hold != -1 for row in specs)
    assert trials() == 7
    assert load_enabled_candidates() == set()
    assert date(2022, 1, 1) == TEST_START


def test_relative_strength_does_not_read_a_later_close_and_needs_the_delivery_cutoff():
    days = 30
    stock = np.full(days, 0.01)
    market = np.full(days, 0.01)
    market[20:25] = -0.02
    delivery = np.arange(days, dtype=float)
    eligible = np.ones(days, dtype=bool)
    eligible[:20] = False
    before, _score = rs_signal(stock, market, delivery, eligible, 5, "green_or_beat", 0.0, "rising", 0.0)
    stock_future = stock.copy()
    stock_future[26:] = -0.5
    after, _score = rs_signal(stock_future, market, delivery, eligible, 5, "green_or_beat", 0.0, "rising", 0.0)
    assert np.array_equal(before[:25], after[:25])
    assert before[24]
    flat = delivery.copy()
    flat[20:25] = 10
    no_rise, _score = rs_signal(stock, market, flat, eligible, 5, "green_or_beat", 0.0, "rising", 0.0)
    assert not no_rise[24]
    low, _score = rs_signal(stock, market, delivery, eligible, 5, "green_or_beat", 0.0, "minimum", 1_000.0)
    assert not low[24]
    high, _score = rs_signal(stock, market, delivery, eligible, 5, "green_or_beat", 0.0, "minimum", 20.0)
    assert high[24]


def test_beta_buckets_are_closed_on_the_stated_side():
    beta = np.array([-0.2, 0.0, 0.2, 0.5, 1.0, 1.4, np.nan])
    assert list(beta_bucket_mask(beta, float("-inf"), 0.0)) == [True, True, False, False, False, False, False]
    assert list(beta_bucket_mask(beta, 0.0, 0.5)) == [False, False, True, True, False, False, False]
    assert list(beta_bucket_mask(beta, 1.0, float("inf"))) == [False, False, False, False, False, True, False]


def test_gap_volume_and_breakout_use_only_the_prior_window():
    volume = np.array([10.0] * 25)
    volume[24] = 1_000.0
    open_ = np.array([100.0] * 25)
    prev = np.array([100.0] * 25)
    open_[23] = 102.0
    prev[23] = 100.0
    volume[23] = 30.0
    signal = gap_volume_signal(open_, prev, volume, gap=0.01, multiple=2.0)
    assert signal[23]
    assert not signal[22]
    open_future = open_.copy()
    open_future[24] = 200.0
    again = gap_volume_signal(open_future, prev, volume, gap=0.01, multiple=2.0)
    assert np.array_equal(signal[:24], again[:24])
    high = np.array([10.0] * 15)
    low = np.array([9.6] * 15)
    close = np.array([9.8] * 15)
    close[14] = 10.2
    high[14] = 20.0
    broken = tight_breakout_signal(high, low, close, lookback=10, max_width=0.08)
    assert broken[14]
    close_future = close.copy()
    close_future[14] = 9.0
    quiet = tight_breakout_signal(high, low, close_future, lookback=10, max_width=0.08)
    assert np.array_equal(broken[:14], quiet[:14])
    assert not quiet[14]


def test_mean_reversion_uses_the_five_session_return_already_printed():
    close = np.linspace(100, 110, 20)
    close[10] = 90
    signal = mean_reversion_signal(close, drop=-0.03)
    close_future = close.copy()
    close_future[-1] = 1.0
    again = mean_reversion_signal(close_future, drop=-0.03)
    assert np.array_equal(signal[:-1], again[:-1])
    assert signal[10] or signal[11]


def test_round_trip_cost_matches_the_delivery_schedule_on_both_legs():
    schedule = CostSchedule()
    qty = 10
    result = round_trip_pnl(100.0, 100.0, qty, schedule)
    drag = execution_drag_rate(schedule)
    buy_px = 100.0 * (1.0 + drag)
    sell_px = 100.0 * (1.0 - drag)
    buy = trade_costs("BUY", buy_px * qty, "NSE", schedule).total
    sell = trade_costs("SELL", sell_px * qty, "NSE", schedule).total
    assert result["costs"] == buy + sell
    assert result["pnl"] == sell_px * qty - sell - (buy_px * qty + buy)
    assert result["pnl"] < 0
    assert sell > buy


def test_same_session_hold_sells_that_close_and_a_one_day_hold_sells_the_next_open():
    from setu.jobs.variant_study import _book
    from setu.strategy.variants import Variant

    sessions = _days(4)
    chosen = np.array([-1, 0, -1, -1])
    close = np.array([[100.0], [110.0], [40.0], [40.0]])
    open_ = np.array([[100.0], [100.0], [50.0], [50.0]])
    high = np.array([[101.0], [112.0], [51.0], [51.0]])
    low = np.array([[99.0], [99.0], [49.0], [49.0]])
    prev = np.array([[100.0], [100.0], [110.0], [40.0]])
    atr = np.array([[2.0], [2.0], [2.0], [2.0]])
    features = {
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "prev": prev,
        "atr": atr,
        "nifty_close": np.array([100.0, 100.0, 100.0, 100.0]),
        "symbols": ["AAA"],
    }
    empty = __import__("pandas").Series(dtype="float64")
    spec = Variant(id="same", family="relative_strength", description="same", hold=0, liquidity=1.0, stop_atr=None, stop_pct=0.5, target_r=20.0)
    same = _book(spec, sessions, chosen, features, empty, 0, 100_000.0)
    overnight = _book(spec.__class__(**{**spec.__dict__, "id": "next", "hold": 1}), sessions, chosen, features, empty, 0, 100_000.0)
    assert same["metrics"]["trades"] == 1
    assert same["metrics"]["avg_trade_pnl"] > 0
    assert overnight["metrics"]["trades"] == 1
    assert overnight["metrics"]["avg_trade_pnl"] < same["metrics"]["avg_trade_pnl"]


def test_a_near_miss_needs_a_profit_factor_and_a_winning_average_trade():
    assert is_near_miss(40, 1.1, 10.0, False)
    assert not is_near_miss(40, 1.1, 10.0, True)
    assert not is_near_miss(29, 1.4, 10.0, False)
    assert not is_near_miss(40, 0.9, 10.0, False)
    assert not is_near_miss(40, 1.2, -1.0, False)


def test_a_failed_variant_search_does_not_create_an_order(monkeypatch):
    from setu.jobs.daily_equity import screen_session

    monkeypatch.setattr(
        "setu.jobs.daily_equity.load_variant_shadow",
        lambda root=None: {
            "status": "attached",
            "enabled": [],
            "tried": 70,
            "passed": 0,
            "trials": 114,
            "top10": [{"plain": "example: FAIL. Trades 10."}],
            "near_misses": [],
            "blocked": [],
            "note": "shadow",
        },
    )
    screened = screen_session(
        [{"symbol": "ABC", "exchange": "NSE", "series": "EQ", "close": 40.0, "turnover_inr": 1_000_000.0, "session": "2026-10-26"}],
        gate={"cleared": False, "records": [], "note": "closed"},
        session="2026-10-26",
    )
    assert screened["orders"] == []
    assert screened["decision"] == "NO_TRADE"
    assert screened["variants"]["passed"] == 0
    assert screened["variants"]["enabled"] == []
