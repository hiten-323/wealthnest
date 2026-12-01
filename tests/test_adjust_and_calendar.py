from datetime import date, datetime

import pandas as pd

from setu.data.calendar import earliest_fill_date, is_trading_day
from setu.quant.adjust import CorporateAction, apply_adjustments
from setu.timeutil import IST


def test_split_and_bonus_adjust_prices_and_volume():
    index = [date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)]
    frame = pd.DataFrame(
        {"open": [100, 100, 50], "high": [100, 100, 50], "low": [100, 100, 50], "close": [100, 100, 50], "volume": [10, 10, 20]},
        index=index,
    )
    adjusted = apply_adjustments(frame, [CorporateAction(date(2026, 1, 7), 2, "split")])
    assert list(adjusted["close"].round(6)) == [50, 50, 50]
    assert list(adjusted["volume"].round(6)) == [20, 20, 20]
    bonus = apply_adjustments(frame.iloc[:2], [CorporateAction(date(2026, 1, 6), 2, "bonus")], asof=date(2026, 1, 6))
    assert list(bonus["close"].round(6)) == [50, 100]


def test_future_split_is_ignored_when_asof_is_earlier():
    index = [date(2026, 1, 5), date(2026, 1, 6)]
    frame = pd.DataFrame({"close": [100, 100], "volume": [1, 1]}, index=index)
    adjusted = apply_adjustments(frame, [CorporateAction(date(2026, 1, 20), 2, "split")], asof=date(2026, 1, 6))
    assert list(adjusted["close"]) == [100, 100]


def test_after_close_filing_waits_and_knows_the_dussehra_holiday():
    assert is_trading_day(date(2026, 10, 19))
    assert not is_trading_day(date(2026, 10, 20))
    after_close = datetime(2026, 10, 19, 18, 30, tzinfo=IST)
    before_open = datetime(2026, 10, 19, 9, 0, tzinfo=IST)
    during = datetime(2026, 10, 19, 10, 0, tzinfo=IST)
    assert earliest_fill_date(before_open) == date(2026, 10, 19)
    assert earliest_fill_date(during) == date(2026, 10, 21)
    assert earliest_fill_date(after_close) == date(2026, 10, 21)
