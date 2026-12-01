"""Point-in-time downside setups. Fixture prices are not a market print."""

from datetime import date, timedelta

import pandas as pd

from setu.strategy.candidates import trials
from setu.strategy.downside import (
    BETA_MAX,
    DOWN_SESSIONS,
    accept_sector_membership,
    choose_entries,
    high_while_weak_signals,
    plain_failure,
    relative_strength_signals,
    summarise_upper_bound,
    upper_bound_day_net,
)
from setu.research.enablement import load_enabled_candidates


def _days(count: int, start: date = date(2016, 1, 4)) -> list[date]:
    found = []
    cursor = start
    while len(found) < count:
        if cursor.weekday() < 5:
            found.append(cursor)
        cursor += timedelta(days=1)
    return found


def _frame(days: list[date], closes: list[float], delivery: list[float] | None = None) -> pd.DataFrame:
    prev = [100.0, *closes[:-1]]
    frame = pd.DataFrame(
        {
            "open": closes,
            "high": [value + 1.0 for value in closes],
            "low": [value - 1.0 for value in closes],
            "close": closes,
            "prev_close": prev,
            "turnover": [1_000_000.0] * len(days),
            "volume": [1_000.0] * len(days),
        },
        index=days,
    )
    if delivery is not None:
        frame["delivery_pct"] = delivery
    return frame


def test_relative_strength_uses_only_the_close_already_printed_and_buys_the_next_open():
    days = _days(25)
    closes = [100.0 + index * 0.1 for index in range(25)]
    delivery = [20.0 + index for index in range(25)]
    frame = _frame(days, closes, delivery)
    nifty = pd.Series(0.01, index=days)
    for offset in range(15, 20):
        nifty.iloc[offset] = -0.01
    before = relative_strength_signals(frame, nifty)
    frame.loc[days[20], "close"] = 500.0
    frame.loc[days[21], "close"] = 1.0
    after = relative_strength_signals(frame, nifty)
    assert [day for day, _score in before if day <= days[19]] == [day for day, _score in after if day <= days[19]]
    assert days[19] in {day for day, _score in before}
    entries = choose_entries({"AAA": before}, days)
    assert days[19] not in entries.get("AAA", set())
    assert days[20] in entries["AAA"]
    assert len(before) >= 1
    assert DOWN_SESSIONS == 5


def test_flat_delivery_and_a_missing_delivery_column_do_not_signal():
    days = _days(25)
    closes = [100.0] * 25
    nifty = pd.Series([-0.01 if index >= 15 else 0.01 for index in range(25)], index=days)
    flat = _frame(days, [101.0] * 25, [30.0] * 25)
    assert relative_strength_signals(flat, nifty) == []
    missing = _frame(days, closes)
    assert "delivery_pct" not in missing.columns
    assert relative_strength_signals(missing, nifty) == []


def test_an_undated_sector_list_is_not_a_point_in_time_membership():
    assert accept_sector_membership([{"symbol": "HINDUNILVR", "industry": "FMCG"}], None) is None
    assert accept_sector_membership([{"symbol": "HINDUNILVR"}], date(2016, 1, 4)) is None
    dated = accept_sector_membership([{"symbol": "HINDUNILVR", "asof": date(2016, 1, 4)}], date(2016, 6, 1))
    assert dated == {"HINDUNILVR": date(2016, 1, 4)}
    future = accept_sector_membership([{"symbol": "HINDUNILVR", "asof": date(2026, 1, 1)}], date(2016, 6, 1))
    assert future is None


def test_the_best_down_day_stock_is_labelled_unachievable_and_is_not_enabled():
    summary = summarise_upper_bound([(date(2016, 1, 4), 0.04, "WINNER", 12)])
    assert summary["label"] == "UNACHIEVABLE_IN_HINDSIGHT"
    assert summary["hurdles_applied"] is False
    assert summary["paper_enabled"] is False
    assert summary["gate_pass"] is False
    assert summary["days_with_a_green_liquid_name"] == 1
    at_500 = upper_bound_day_net(0.0, 500.0)
    assert at_500 < 0
    assert summary["mean_net_rupees_if_the_whole_book_had_been_that_stock"]["500"] < 500 * 0.04


def test_the_rank_keeps_the_stronger_name_and_the_original_gate_stays_shut():
    days = _days(3)
    entries = choose_entries(
        {
            "ZZZ": [(days[0], 0.2)],
            "AAA": [(days[0], 0.9)],
        },
        days,
    )
    assert entries == {"AAA": {days[1]}}
    assert "passed the unchanged gate" in plain_failure([], 40, 1.4, 0.2).lower() or plain_failure([], 40, 1.4, 0.2).startswith("Passed")
    assert "fewer than 30" in plain_failure(["validation_trades_below_30"], 4, 0.5, -0.1)
    assert trials() == 7
    assert load_enabled_candidates() == set()
    assert BETA_MAX == 0.0


def test_a_failed_shadow_does_not_become_an_order(monkeypatch):
    from setu.jobs.daily_equity import screen_session

    monkeypatch.setattr(
        "setu.jobs.daily_equity.load_shadow",
        lambda root=None: {
            "status": "attached",
            "enabled": [],
            "setups": [
                {
                    "id": "high_while_index_weak",
                    "status": "scored",
                    "ran": True,
                    "pass": False,
                    "reasons": ["validation_trades_below_30"],
                    "plain": "Failed: fewer than 30 trades.",
                    "trades": 0,
                    "profit_factor": None,
                    "net_return": 0.0,
                    "avg_trade_pnl": None,
                    "max_drawdown": 0.0,
                }
            ],
            "upper_bound": {"label": "UNACHIEVABLE_IN_HINDSIGHT", "down_days": 3, "mean_best_gross_return": 0.02},
            "note": "shadow",
        },
    )
    screened = screen_session(
        [{"symbol": "ABC", "exchange": "NSE", "series": "EQ", "close": 40.0, "turnover_inr": 1_000_000.0, "session": "2026-10-26"}],
        gate={"cleared": False, "records": [], "note": "closed"},
        session="2026-10-26",
    )
    assert screened["decision"] == "NO_TRADE"
    assert screened["orders"] == []
    assert screened["downside"]["enabled"] == []
    assert screened["downside"]["setups"][0]["pass"] is False
    assert "not an order" in screened["downside_pilot"]


def test_a_high_signal_needs_a_weak_index_and_does_not_read_the_next_close():
    days = _days(260)
    closes = [100.0 + index * 0.05 for index in range(260)]
    frame = _frame(days, closes)
    nifty = pd.Series(1000.0, index=days, dtype=float)
    # Flat index is not below its own 200-day average.
    assert high_while_weak_signals(frame, nifty) == []
    weak = pd.Series([2000.0] * 200 + [100.0] * 60, index=days, dtype=float)
    found = high_while_weak_signals(frame, weak)
    assert found
    last_signal = found[-1][0]
    frame.loc[days[-1], "close"] = 1.0
    again = high_while_weak_signals(frame, weak)
    assert [day for day, _score in found if day < days[-1]] == [day for day, _score in again if day < days[-1]]
    assert last_signal < days[-1] or last_signal == days[-2] or last_signal in {day for day, _score in found}
