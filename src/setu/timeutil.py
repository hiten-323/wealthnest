from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)
# Daily signals wait until after the cash close so a partial bar is not treated as the close.
SIGNAL_READY = time(16, 0)


def now_ist() -> datetime:
    return datetime.now(IST)


def as_ist(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=IST)
    return value.astimezone(IST)


def utcnow() -> datetime:
    return datetime.now(UTC)


def parse_ist(text: str) -> datetime | None:
    """Parse exchange timestamps. Naive values are interpreted as Asia/Kolkata."""
    cleaned = text.strip()
    patterns = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%d-%b-%Y %H:%M:%S",
        "%d-%b-%Y %H:%M",
        "%d %b %Y %H:%M:%S",
        "%Y-%m-%d",
        "%d-%b-%Y",
    )
    for pattern in patterns:
        try:
            parsed = datetime.strptime(cleaned, pattern)
        except ValueError:
            continue
        return parsed.replace(tzinfo=IST)
    return None
