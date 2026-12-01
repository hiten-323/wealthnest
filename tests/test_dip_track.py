"""The ₹25,000 dip book is paper tracking. It is not a passed strategy."""

from datetime import date

from setu.jobs.dip_study import dip_trial_count
from setu.jobs.dip_track import _bag, choose_signals, decide_fill, parse_index_closes, track_label
from setu.research.enablement import MAX_DRAWDOWN, MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.strategy.costs import CostSchedule


def test_one_name_takes_the_stricter_dip_and_the_gate_stays_shut():
    chosen = choose_signals({"ICICIBANK": {"dip_3", "dip_5", "pullback_50"}, "BHARTIARTL": {"pullback_50"}})
    assert chosen == [
        {"symbol": "BHARTIARTL", "rule": "pullback_50_hold_20", "entry": "pullback_50"},
        {"symbol": "ICICIBANK", "rule": "dip_5_hold_20", "entry": "dip_5"},
    ]
    label = track_label()
    assert label["gate_passed"] is False
    assert label["strategy_passed"] is False
    assert label["live_order_sent"] is False
    assert label["new_trials"] == 0
    assert label["starting_balance"] == 25_000.0
    assert dip_trial_count() == 777
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25


def test_a_missing_open_is_not_filled_and_a_jump_is_set_aside():
    schedule = CostSchedule()
    signal = {"symbol": "ICICIBANK", "rule": "dip_3_hold_20"}
    status, position = decide_fill(signal, None, 25_000.0, set(), schedule, date(2026, 11, 16))
    assert status == "official_open_missing"
    assert position is None
    status, position = decide_fill(
        signal,
        {"open": 130.0, "prev": 100.0},
        25_000.0,
        set(),
        schedule,
        date(2026, 11, 16),
    )
    assert status == "set_aside_jump"
    assert position is None
    status, position = decide_fill(
        signal,
        {"open": 100.0, "prev": 99.0},
        25_000.0,
        {"ICICIBANK"},
        schedule,
        date(2026, 11, 16),
    )
    assert status == "already_open"
    status, position = decide_fill(
        signal,
        {"open": 100.0, "prev": 99.0},
        25_000.0,
        set(),
        schedule,
        date(2026, 11, 16),
    )
    assert status == "filled_paper"
    assert position["position"]["qty"] >= 1
    assert position["position"]["live_order_sent"] is False
    assert position["outlay"] <= 25_000.0


def test_a_remembered_print_covers_a_missing_zip():
    remembered = {
        "1999-01-04": {
            "ICICIBANK": {"open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5, "prev": 10.0, "turnover": 2_000_000.0}
        }
    }
    bag = _bag(date(1999, 1, 4), remembered)
    assert bag["ICICIBANK"]["close"] == 10.5


def test_sector_levels_come_only_from_named_index_rows():
    text = "Index Name,Date,Open,High,Low,Close\nNifty Bank,16-11-2026,1,2,3,100\nNifty IT,16-11-2026,1,2,3,50\nSOMETHING,16-11-2026,1,2,3,9\n"
    parsed = parse_index_closes(text)
    assert parsed == {"Nifty Bank": 100.0, "Nifty IT": 50.0}
    assert "SOMETHING" not in parsed
