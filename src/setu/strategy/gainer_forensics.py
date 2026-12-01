"""Pre-move features of daily top gainers.

The gainer list is the outcome. A rule may use only a print that already
existed at the prior close. The gap is part of the move, so it is described
and not traded. A missing source is blocked and is not a trial.

Thresholds below were fixed before the 2016–2021 run.
"""

from __future__ import annotations

import numpy as np

from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER

TOP_N = 50
MAX_ABS_MOVE = 0.20
MAX_BAR_RANGE = 0.10
PRIOR_SURGE = 0.02
NEAR_HIGH = 0.95
DELIVERY_MIN = 50.0
VOLUME_MULTIPLE = 2.0
HIGH_WINDOW = 252
BULK_SESSIONS = 5
PRICE_LOW = 100.0
PRICE_MID = 500.0
STABLE_MIN_LIFT = 1.5
STABLE_MIN_RATE = 0.05
STABLE_MIN_YEARS = 5
LIQUID_SERIES = frozenset({"EQ", "A", "B"})

RULES = (
    "prior_green",
    "prior_surge",
    "volume_surge",
    "delivery_50",
    "near_52w",
    "bulk_5d",
    "nifty_down",
    "nifty_weak",
    "price_under_100",
    "price_100_to_500",
)
PRICE_BANDS = frozenset({"price_under_100", "price_100_to_500"})

BLOCKED = (
    {"id": "sector_peer", "plain": "Not scored. No point-in-time sector or peer membership file is on this machine."},
    {"id": "announcements", "plain": "Not scored. Corporate announcement files are not on this machine."},
    {"id": "results", "plain": "Not scored. No results calendar is on this machine."},
    {"id": "news_events", "plain": "Not scored. No point-in-time news archive is on this machine."},
    {"id": "market_cap", "plain": "Not scored. No point-in-time market-cap file is on this machine. Price is not treated as market cap."},
    {"id": "index_membership", "plain": "Not scored. Today's index membership list was not used."},
    {"id": "gap_entry", "plain": "Described only. The opening gap is part of the move, so it is not a prior-close rule."},
)


def is_stable(gainer_rate: float | None, baseline_rate: float | None, year_lifts: dict) -> bool:
    """Overall lift at least 1.5, and lift above 1 in at least five years."""
    if gainer_rate is None or baseline_rate is None or baseline_rate <= 0 or gainer_rate < STABLE_MIN_RATE:
        return False
    if gainer_rate / baseline_rate < STABLE_MIN_LIFT:
        return False
    above = 0
    for value in year_lifts.values():
        if value is not None and value > 1.0:
            above += 1
    return above >= STABLE_MIN_YEARS


def conjunction_members(stable_ids: list[str]) -> tuple[str, ...]:
    """Price bands are alternatives. They are not combined with each other."""
    members = tuple(name for name in RULES if name in stable_ids and name not in PRICE_BANDS)
    if len(members) < 2:
        return ()
    return members


def prior_return_feature(close: np.ndarray, prev: np.ndarray) -> np.ndarray:
    """Return known at this close. A later close is not an input."""
    with np.errstate(divide="ignore", invalid="ignore"):
        change = close / prev - 1.0
    return np.where(np.isfinite(change), change, np.nan)


def near_high_feature(close: np.ndarray) -> np.ndarray:
    """Close at or above 95% of the prior 252-session high. Today's close is outside that high."""
    import pandas as pd

    single = close.ndim == 1
    values = close[:, None] if single else close
    prior = pd.DataFrame(values).rolling(HIGH_WINDOW).max().shift(1).to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = values / prior
    signal = np.isfinite(ratio) & (ratio >= NEAR_HIGH)
    return signal[:, 0] if single else signal


def session_gainers(rows: list[dict], top_n: int = TOP_N) -> dict:
    """Top clean gainers on one settled tape. A jump past 20% is set aside, not treated as a gainer."""
    clean = []
    set_aside = 0
    for row in rows:
        parsed = _parse_outcome(row)
        if parsed is None:
            continue
        if parsed["unclean"]:
            set_aside += 1
            continue
        clean.append(parsed)
    close_to_close = _top(clean, "close_vs_prev", top_n)
    open_to_close = _top(clean, "open_to_close", top_n)
    return {
        "close_to_close": close_to_close,
        "open_to_close": open_to_close,
        "set_aside_large_jumps": set_aside,
        "liquid_names": len(clean),
    }


def attach_prior(gainers: list[dict], prior_rows: list[dict]) -> list[dict]:
    """Features from the previous session. The gainer's own close is not a feature."""
    prior = {}
    for row in prior_rows:
        key = (row.get("exchange"), row.get("symbol"))
        prev = row.get("prev_close")
        close = row.get("close")
        change = None
        if prev and close and prev > 0 and close > 0:
            change = close / prev - 1.0
        prior[key] = {"prior_return": change, "prior_close": close if close and close > 0 else None}
    attached = []
    for row in gainers:
        info = prior.get((row["exchange"], row["symbol"]), {})
        change = info.get("prior_return")
        price = info.get("prior_close")
        attached.append(
            {
                **row,
                "prior_return": change,
                "prior_close": price,
                "prior_green": None if change is None else change > 0,
                "prior_surge": None if change is None else change >= PRIOR_SURGE,
                "price_under_100": None if price is None else price <= PRICE_LOW,
                "price_100_to_500": None if price is None else PRICE_LOW < price <= PRICE_MID,
            }
        )
    return attached


def build_daily_gainers(today_rows: list[dict], prior_rows: list[dict], *, session: str, prior_session: str, enabled_rules: list[str] | None = None) -> dict:
    """Settle one day's gainers and the prior-close features that can be computed from those two tapes."""
    enabled_rules = list(enabled_rules or [])
    ranked = session_gainers(today_rows)
    union = _union(ranked["close_to_close"], ranked["open_to_close"])
    detailed = attach_prior(union, prior_rows)
    rates = share_rates(detailed)
    flagged = []
    for row in detailed:
        hits = [name for name in enabled_rules if row.get(name) is True]
        if hits:
            flagged.append({"symbol": row["symbol"], "exchange": row["exchange"], "rules": hits})
    return {
        "session": session,
        "prior_session": prior_session,
        "close_to_close": ranked["close_to_close"][:10],
        "open_to_close": ranked["open_to_close"][:10],
        "close_to_close_count": len(ranked["close_to_close"]),
        "open_to_close_count": len(ranked["open_to_close"]),
        "set_aside_large_jumps": ranked["set_aside_large_jumps"],
        "liquid_names": ranked["liquid_names"],
        "shared": rates,
        "enabled_rules": enabled_rules,
        "flagged_in_advance": flagged,
        "blocked_today": [
            "volume_surge",
            "delivery_50",
            "near_52w",
            "bulk_5d",
            "nifty_down",
            "nifty_weak",
            "sector_peer",
            "announcements",
            "results",
            "news_events",
            "market_cap",
            "index_membership",
        ],
        "note": (
            "The lists are the day's outcome. Prior return and price band use the previous session's close. "
            "The opening gap is part of today's move, not a prior-close signal. "
            "History-dependent features are blocked on a two-session tape. "
            "A rule flags a name only when that rule passed the gate."
        ),
    }


def _union(left: list[dict], right: list[dict]) -> list[dict]:
    seen = set()
    rows = []
    for row in left + right:
        key = (row["exchange"], row["symbol"])
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)
    return rows


def share_rates(rows: list[dict]) -> dict:
    """Share of gainers with a prior-session feature. Missing priors are not counted as false."""
    summary = {}
    for name in ("prior_green", "prior_surge", "price_under_100", "price_100_to_500"):
        known = [row[name] for row in rows if row.get(name) is not None]
        summary[name] = None if not known else sum(bool(value) for value in known) / len(known)
        summary[f"{name}_known"] = len(known)
    gaps = [row["gap"] for row in rows if row.get("gap") is not None]
    summary["gap_up_known"] = len(gaps)
    summary["gap_up"] = None if not gaps else sum(value > 0 for value in gaps) / len(gaps)
    return summary


def _parse_outcome(row: dict) -> dict | None:
    series = str(row.get("series") or "")
    if series not in LIQUID_SERIES:
        return None
    turnover = row.get("turnover_inr")
    if turnover is None or turnover < MIN_MEDIAN_TURNOVER:
        return None
    close = row.get("close")
    prev = row.get("prev_close")
    open_ = row.get("open")
    if not close or not prev or not open_ or close <= 0 or prev <= 0 or open_ <= 0:
        return None
    close_vs_prev = close / prev - 1.0
    open_to_close = close / open_ - 1.0
    high = row.get("high")
    low = row.get("low")
    span = (high - low) / prev if high and low and high >= low else 0.0
    return {
        "symbol": row["symbol"],
        "exchange": row["exchange"],
        "open": open_,
        "close": close,
        "prev_close": prev,
        "close_vs_prev": close_vs_prev,
        "open_to_close": open_to_close,
        "gap": open_ / prev - 1.0,
        "turnover_inr": turnover,
        "unclean": abs(close_vs_prev) > MAX_ABS_MOVE or span > MAX_BAR_RANGE,
    }


def _top(rows: list[dict], field: str, top_n: int) -> list[dict]:
    rising = [row for row in rows if row[field] > 0]
    rising.sort(key=lambda row: (-row[field], row["exchange"], row["symbol"]))
    return [
        {
            "symbol": row["symbol"],
            "exchange": row["exchange"],
            "close_vs_prev": row["close_vs_prev"],
            "open_to_close": row["open_to_close"],
            "gap": row["gap"],
            "close": row["close"],
            "open": row["open"],
        }
        for row in rising[:top_n]
    ]
