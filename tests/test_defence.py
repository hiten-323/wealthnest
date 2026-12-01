"""Defence events stay behind the public timestamp. Fixture prices are not a market print."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from setu.research.enablement import MIN_TRADES
from setu.strategy.candidates import TEST_START
from setu.strategy.costs import CostSchedule, execution_drag_rate, trade_costs
from setu.strategy.defence import (
    budget_events,
    escalation_events,
    first_open_after,
    liquid_on,
    reject_untouched,
    review_headlines,
)
from setu.strategy.variants import round_trip_pnl

IST = ZoneInfo("Asia/Kolkata")


def _sessions():
    return [date(2016, 9, 19), date(2016, 9, 20), date(2016, 9, 21), date(2016, 9, 29), date(2016, 9, 30)]


def test_the_fill_is_the_open_after_the_public_timestamp():
    sessions = _sessions()
    uri = escalation_events()[0]
    assert uri.public_at == datetime(2016, 9, 18, 17, 38, tzinfo=IST)
    assert first_open_after(sessions, uri.public_at) == date(2016, 9, 19)
    strike = escalation_events()[1]
    assert strike.public_at.hour == 14
    assert first_open_after(sessions, strike.public_at) == date(2016, 9, 30)
    before_open = datetime(2016, 9, 19, 8, 0, tzinfo=IST)
    assert first_open_after(sessions, before_open) == date(2016, 9, 19)


def test_a_name_is_used_only_after_it_has_a_liquid_print():
    days = [date(2018, 3, day) for day in range(1, 29) if date(2018, 3, day).weekday() < 5]
    frame = pd.DataFrame(
        {
            "open": [100.0] * len(days),
            "high": [101.0] * len(days),
            "low": [99.0] * len(days),
            "close": [100.0] * len(days),
            "prev_close": [100.0] * len(days),
            "turnover": [1_000_000.0] * len(days),
        },
        index=days,
    )
    assert liquid_on(frame, days[-1])
    assert not liquid_on(frame, days[5])
    assert not liquid_on(None, days[-1])
    thin = frame.copy()
    thin["turnover"] = 1_000.0
    assert not liquid_on(thin, days[-1])


def test_events_stop_before_2022_and_the_trade_hurdle_stays_at_30():
    reject_untouched(escalation_events() + budget_events())
    assert all(event.public_at.date() < TEST_START for event in escalation_events() + budget_events())
    assert MIN_TRADES == 30
    try:
        reject_untouched(
            (
                type(escalation_events()[0])(
                    "later",
                    "escalation",
                    "later",
                    datetime(2025, 5, 7, 16, 0, tzinfo=IST),
                    "https://example.invalid",
                    "not used",
                ),
            )
        )
    except RuntimeError as exc:
        assert "2022-01-01" in str(exc)
    else:
        raise AssertionError("a 2025 event was accepted")


def test_a_flat_defence_round_trip_loses_the_delivery_costs():
    schedule = CostSchedule()
    result = round_trip_pnl(200.0, 200.0, 5, schedule)
    drag = execution_drag_rate(schedule)
    buy_px = 200.0 * (1 + drag)
    sell_px = 200.0 * (1 - drag)
    buy = trade_costs("BUY", buy_px * 5, "NSE", schedule).total
    sell = trade_costs("SELL", sell_px * 5, "NSE", schedule).total
    assert result["pnl"] == sell_px * 5 - sell - (buy_px * 5 + buy)
    assert result["pnl"] < 0


def test_a_headline_is_a_review_flag_and_not_an_order():
    flags = review_headlines(
        [
            {"title": "Markets rise", "url": "https://example.invalid/a", "published": "2026-10-28"},
            {"title": "Troops clash on the Line of Actual Control", "url": "https://example.invalid/b", "published": "2026-10-28"},
        ]
    )
    assert len(flags) == 1
    assert flags[0]["human_review"] is True
    assert flags[0]["auto_trade"] is False
    from setu.jobs.daily_equity import screen_session

    screened = screen_session(
        [{"symbol": "BEL", "exchange": "NSE", "series": "EQ", "close": 200.0, "turnover_inr": 5_000_000.0, "session": "2026-10-26"}],
        gate={"cleared": False, "records": [], "note": "closed"},
        session="2026-10-26",
    )
    assert screened["orders"] == []
    assert screened["defence_review"]["auto_trade"] is False
