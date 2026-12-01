from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from functools import lru_cache

from setu.paths import data_dir
from setu.timeutil import IST, MARKET_CLOSE, MARKET_OPEN, as_ist


@lru_cache
def holidays() -> dict[date, str]:
    payload = json.loads((data_dir() / "calendar" / "nse_cm_holidays.json").read_text())
    return {
        date.fromisoformat(row["date"]): row["name"]
        for row in payload["holidays"]
    }


def holiday_coverage() -> tuple[date, date]:
    days = sorted(holidays())
    return days[0].replace(month=1, day=1), days[-1].replace(month=12, day=31)


def calendar_covers(day: date) -> bool:
    """True when `day` falls inside the published holiday-file years.

    A date outside that span is not treated as a trading day by guesswork.
    """
    start, end = holiday_coverage()
    return start <= day <= end


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5


def is_trading_day(day: date) -> bool:
    return not is_weekend(day) and day not in holidays()


def next_trading_day(day: date) -> date:
    cursor = day + timedelta(days=1)
    for _ in range(21):
        if is_trading_day(cursor):
            return cursor
        cursor += timedelta(days=1)
    raise RuntimeError(f"No trading session within 21 days of {day.isoformat()}")


def previous_trading_day(day: date) -> date:
    cursor = day - timedelta(days=1)
    for _ in range(21):
        if is_trading_day(cursor):
            return cursor
        cursor -= timedelta(days=1)
    raise RuntimeError(f"No prior trading session within 21 days of {day.isoformat()}")


def session_close(day: date) -> datetime:
    return datetime.combine(day, MARKET_CLOSE, tzinfo=IST)


def session_open(day: date) -> datetime:
    return datetime.combine(day, MARKET_OPEN, tzinfo=IST)


def in_regular_session(moment: datetime) -> bool:
    local = as_ist(moment)
    if not is_trading_day(local.date()):
        return False
    return MARKET_OPEN <= local.time() <= MARKET_CLOSE


def earliest_fill_date(published_at: datetime) -> date:
    """First cash session a daily system may trade this information.

    A filing at or before the 09:15 open can be traded at that open.
    Anything later, including an after-close filing, waits for the next session.
    """
    local = as_ist(published_at)
    day = local.date()
    if is_trading_day(day) and local.time() <= MARKET_OPEN:
        return day
    if is_trading_day(day):
        return next_trading_day(day)
    return next_trading_day(day - timedelta(days=1)) if False else _next_session_on_or_after(day)


def _next_session_on_or_after(day: date) -> date:
    cursor = day
    # The caller already decided the information was not tradable on `day`.
    return next_trading_day(day - timedelta(days=1)) if is_trading_day(day) else _first_session_from(day)


def _first_session_from(day: date) -> date:
    cursor = day
    for _ in range(21):
        if is_trading_day(cursor):
            return cursor
        cursor += timedelta(days=1)
    raise RuntimeError(f"No trading session from {day.isoformat()}")


def expected_last_session(moment: datetime) -> date:
    """Last session whose official close should already have happened."""
    local = as_ist(moment)
    if is_trading_day(local.date()) and local.time() >= time(16, 0):
        return local.date()
    if is_trading_day(local.date()) and local.time() > MARKET_CLOSE:
        return local.date()
    start = local.date() if not is_trading_day(local.date()) else local.date()
    if is_trading_day(local.date()) and local.time() <= MARKET_CLOSE:
        return previous_trading_day(local.date())
    return _previous_or_same_closed(local.date())


def _previous_or_same_closed(day: date) -> date:
    if is_trading_day(day):
        return day
    return previous_trading_day(day + timedelta(days=1))
