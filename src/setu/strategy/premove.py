"""Features knowable before the next open. A same-day gap is not an entry price.

Thresholds were fixed before the 2016–2021 run. Sector membership and a
corporate-action calendar are not in this list.
"""

from __future__ import annotations

from datetime import date, datetime, time

import numpy as np

from setu.strategy.variants import prior_rolling_median

GAINER_MIN = 0.05
GAINER_MAX = 0.20
DELIVERY_MIN = 50.0
DELIVERY_MULTIPLE = 1.5
VOLUME_MULTIPLE = 2.0
GAP_MIN = 0.01
RS_WINDOW = 20
BULK_SESSIONS = 5
OPEN_TIME = time(9, 15)

FEATURES = (
    "delivery_spike",
    "volume_build",
    "bulk_5d",
    "announcement_any",
    "announcement_results",
    "announcement_board",
    "rs_prior",
    "rs_20",
    "prior_gap",
)
EXITS = ("close", "next_open")

BLOCKED = (
    {
        "id": "sector_momentum",
        "plain": "Not scored. No point-in-time sector membership file is on this machine.",
    },
    {
        "id": "corporate_action_calendar",
        "plain": "Not scored. No dated corporate-action calendar is loaded. A price jump was not treated as a bonus or a split.",
    },
    {
        "id": "same_open_gap",
        "plain": "Not scored. The opening gap is known only at the opening print. Buying that same print is not a next-open entry.",
    },
)


def rule_ids(include_bulk: bool) -> tuple[str, ...]:
    features = FEATURES if include_bulk else tuple(name for name in FEATURES if name != "bulk_5d")
    return tuple(f"{feature}_{exit_name}" for feature in features for exit_name in EXITS)


def delivery_spike(delivery: np.ndarray) -> np.ndarray:
    """Delivery at least 50 and at least 1.5 times the prior 20-session median. Today is outside that median."""
    baseline = prior_rolling_median(delivery, 20)
    return np.isfinite(delivery) & np.isfinite(baseline) & (baseline > 0) & (delivery >= DELIVERY_MIN) & (delivery >= DELIVERY_MULTIPLE * baseline)


def volume_build(volume: np.ndarray) -> np.ndarray:
    """Volume at least twice the prior 20-session median. Today is outside that median."""
    baseline = prior_rolling_median(volume, 20)
    return np.isfinite(volume) & np.isfinite(baseline) & (baseline > 0) & (volume >= VOLUME_MULTIPLE * baseline)


def first_entry_session(sessions: list[date], stamp: datetime) -> date | None:
    """First cash open strictly after the announcement timestamp. Naive stamps are IST."""
    day = stamp.date()
    clock = stamp.time()
    if clock < OPEN_TIME:
        for session in sessions:
            if session >= day:
                return session
        return None
    for session in sessions:
        if session > day:
            return session
    return None


def announcement_kind(desc: str) -> str:
    """Fixed text buckets. A subject line is not a measured result beat."""
    text = desc.lower()
    if "result" in text:
        return "results"
    if "board meeting" in text or "investor" in text or "con. call" in text or "analyst" in text:
        return "board"
    return "other"


def clean_bar(close: np.ndarray, high: np.ndarray, low: np.ndarray, prev: np.ndarray) -> np.ndarray:
    """A bar whose close and range stay inside the corporate-action screen. Later bars are not read."""
    with np.errstate(divide="ignore", invalid="ignore"):
        jump = close / prev - 1.0
        span = (high - low) / prev
    return np.isfinite(jump) & (np.abs(jump) <= GAINER_MAX) & np.isfinite(span) & (span <= 0.10) & (prev > 0)


def gainer_day(close: np.ndarray, high: np.ndarray, low: np.ndarray, prev: np.ndarray) -> np.ndarray:
    """Close-to-close gain from 5% through 20%, with the same range screen."""
    with np.errstate(divide="ignore", invalid="ignore"):
        jump = close / prev - 1.0
        span = (high - low) / prev
    return (
        np.isfinite(jump)
        & (jump >= GAINER_MIN)
        & (jump <= GAINER_MAX)
        & np.isfinite(span)
        & (span <= 0.10)
        & (prev > 0)
    )


def prior_gap_flag(open_: np.ndarray, prev: np.ndarray) -> np.ndarray:
    """The gap already printed on this bar. It is knowable that evening. It is not a fill at this open."""
    with np.errstate(divide="ignore", invalid="ignore"):
        gap = open_ / prev - 1.0
    return np.isfinite(gap) & (prev > 0) & (gap >= GAP_MIN)


def relative_strength_prior(close: np.ndarray, prev: np.ndarray, nifty: np.ndarray) -> np.ndarray:
    """This session's close-to-close return above the Nifty. Both closes are already printed."""
    with np.errstate(divide="ignore", invalid="ignore"):
        stock = close / prev - 1.0
    market = np.full(close.shape[0], np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        market[1:] = nifty[1:] / nifty[:-1] - 1.0
    ahead = np.isfinite(stock) & (prev > 0)
    if close.ndim == 1:
        return ahead & np.isfinite(market) & (stock > market)
    return ahead & np.isfinite(market)[:, None] & (stock > market[:, None])


def relative_strength_20(close: np.ndarray, nifty: np.ndarray, window: int = RS_WINDOW) -> np.ndarray:
    """Twenty-session close-to-close excess over the Nifty. The window ends on this row."""
    out = np.zeros(close.shape, dtype=bool)
    if close.shape[0] <= window:
        return out
    with np.errstate(divide="ignore", invalid="ignore"):
        stock = close[window:] / close[:-window] - 1.0
        market = nifty[window:] / nifty[:-window] - 1.0
    if close.ndim == 1:
        good = np.isfinite(stock) & np.isfinite(market) & (close[:-window] > 0) & (nifty[:-window] > 0)
        out[window:] = good & (stock > market)
        return out
    good = np.isfinite(stock) & np.isfinite(market)[:, None] & (close[:-window] > 0) & (nifty[:-window] > 0)[:, None]
    out[window:] = good & (stock > market[:, None])
    return out


def recent_bulk(deal: np.ndarray, sessions: int = BULK_SESSIONS) -> np.ndarray:
    """True when this row or one of the previous sessions-1 rows has a buy. Later rows are not read."""
    flag = np.asarray(deal, dtype=bool)
    squeeze = flag.ndim == 1
    if squeeze:
        flag = flag[:, None]
    cumulative = np.cumsum(flag.astype(np.int32), axis=0)
    window = cumulative.copy()
    if sessions < cumulative.shape[0]:
        window[sessions:] = cumulative[sessions:] - cumulative[:-sessions]
    out = window >= 1
    return out[:, 0] if squeeze else out
