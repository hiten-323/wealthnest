"""The opening print is not a fill after the opening window."""

import pytest

from setu.jobs.intraday_rescore import intraday_trial_count
from setu.jobs.open_signal_study import run_open_signal_study
from setu.research.enablement import MAX_DRAWDOWN, MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.strategy.open_signals import BLOCKED, fill_after_window, gap_flag, illustrate_session, opening_gap


def test_a_later_close_does_not_change_the_gap_and_nothing_is_filled():
    assert opening_gap(110.0, 100.0) == pytest.approx(0.1)
    assert gap_flag(100.5, 100.0) is False
    assert gap_flag(101.0, 100.0) is True
    assert fill_after_window(None)["fill"] is None
    assert fill_after_window(None)["auto_trade"] is False
    assert fill_after_window(105.0)["auto_trade"] is False


def test_blocked_open_signals_do_not_add_trials_or_loosen_the_gate(tmp_path, monkeypatch):
    monkeypatch.setattr("setu.jobs.open_signal_study.artifact_dir", lambda: tmp_path)
    payload = run_open_signal_study()
    assert payload["tried"] == 0
    assert payload["passed"] == 0
    assert payload["enabled"] == []
    assert payload["new_trials"] == 0
    assert payload["trials"] == intraday_trial_count() == 717
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25
    blocked = {row["id"] for row in BLOCKED}
    assert "opening_range_5" in blocked
    assert "preopen_auction" in blocked
    assert "morning_announcements" in blocked
    assert payload["cheapest_source"]["subscribed"] is False


def test_today_is_an_illustration_and_not_an_order():
    rows = [
        {"symbol": "POONAWALLA", "exchange": "NSE", "prev_close": 380.0, "open": 400.0, "close": 441.5, "series": "EQ"},
        {"symbol": "MONEYVIEW", "exchange": "NSE", "prev_close": 50.0, "open": 49.65, "close": 52.64, "series": "EQ"},
        {"symbol": "OTHER", "exchange": "BSE", "prev_close": 10.0, "open": 12.0, "close": 13.0, "series": "A"},
    ]
    picture = illustrate_session(rows)
    assert picture["label"] == "ILLUSTRATION_NOT_EVIDENCE"
    assert picture["auto_trade"] is False
    assert picture["would_have_ordered"] == []
    by_symbol = {row["symbol"]: row for row in picture["names"]}
    assert by_symbol["POONAWALLA"]["gap_flag"] is True
    assert by_symbol["POONAWALLA"]["fill"] is None
    assert "MONEYVIEW" in by_symbol
    assert "OTHER" not in by_symbol
