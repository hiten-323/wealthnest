"""Stock-level uplift catalysts. The runnable list was fixed before the returns.

A catalyst fires on the close. The fill, when the gate is testing it, is the
next open. A later close is not an input. Weight is the catalyst's own
after-cost average trade, and only if that single catalyst passed the gate.
"""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from setu.strategy.candidates import TEST_START
from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER

SINGLES = ("high_breakout", "volume_delivery", "rs_rank", "ma_reclaim", "bulk_buyer")
HOLD_SESSIONS = 5
RS_WINDOW = 20
RS_TOP = 0.90
MA_WINDOW = 50
HIGH_WINDOW = 252
DELIVERY_MIN = 50.0
VOLUME_MULTIPLE = 2.0


def combination_ids() -> tuple[str, ...]:
    pairs = tuple("__".join(pair) for pair in itertools.combinations(SINGLES, 2))
    return pairs + ("all_five",)


def scored_ids() -> tuple[str, ...]:
    return SINGLES + combination_ids()


BLOCKED = (
    {"id": "earnings_beat", "group": "earnings", "plain": "Not scored. No point-in-time results-versus-estimate file is on this machine."},
    {"id": "margin_expansion", "group": "earnings", "plain": "Not scored. No quarterly margin history is on this machine."},
    {"id": "guidance_raise", "group": "earnings", "plain": "Not scored. No guidance tape is on this machine."},
    {"id": "analyst_upgrade", "group": "earnings", "plain": "Not scored. No analyst-estimate feed was purchased."},
    {"id": "buyback", "group": "corporate_action", "plain": "Not scored. No buyback announcement calendar is on this machine."},
    {"id": "bonus", "group": "corporate_action", "plain": "Not scored. Corporate-action purpose files are not loaded. A price jump was not treated as a bonus."},
    {"id": "split", "group": "corporate_action", "plain": "Not scored. Split dates are not loaded. A price drop was not treated as a split."},
    {"id": "special_dividend", "group": "corporate_action", "plain": "Not scored. No special-dividend calendar is on this machine."},
    {"id": "demerger", "group": "corporate_action", "plain": "Not scored. No demerger calendar is on this machine."},
    {"id": "open_offer", "group": "corporate_action", "plain": "Not scored. No open-offer calendar is on this machine."},
    {"id": "delisting_offer", "group": "corporate_action", "plain": "Not scored. No delisting calendar is on this machine."},
    {"id": "rights", "group": "corporate_action", "plain": "Not scored. No rights-issue calendar is on this machine."},
    {"id": "order_win", "group": "orders", "plain": "Not scored. Exchange filings of order wins were not assembled."},
    {"id": "capacity", "group": "orders", "plain": "Not scored. Plant-commissioning dates were not assembled."},
    {"id": "usfda", "group": "orders", "plain": "Not scored. No USFDA approval calendar is on this machine."},
    {"id": "promoter_buying", "group": "ownership", "plain": "Not scored. PIT and SAST files for this window are not loaded."},
    {"id": "promoter_stake", "group": "ownership", "plain": "Not scored. Shareholding-pattern changes are not loaded."},
    {"id": "pledge_release", "group": "ownership", "plain": "Not scored. No pledge file was purchased."},
    {"id": "mf_fii_dii_stake", "group": "ownership", "plain": "Not scored. No AMC or FII holding history is on this machine."},
    {"id": "marquee_investor", "group": "ownership", "plain": "Not scored. No marquee-investor list with dates was assembled."},
    {"id": "index_inclusion", "group": "index", "plain": "Not scored. No point-in-time Nifty, Sensex, MSCI, or FTSE reconstitution file is on this machine."},
    {"id": "fo_inclusion", "group": "index", "plain": "Not scored. No F&O inclusion calendar is on this machine."},
    {"id": "rating_upgrade", "group": "credit", "plain": "Not scored. No rating feed was purchased."},
    {"id": "debt_reduction", "group": "credit", "plain": "Not scored. No balance-sheet history is on this machine."},
    {"id": "turnaround_profit", "group": "credit", "plain": "Not scored. No earnings history is on this machine."},
    {"id": "pli_award", "group": "policy", "plain": "Not scored. PLI award dates were not assembled."},
    {"id": "anti_dumping", "group": "policy", "plain": "Not scored. No anti-dumping notification list was assembled."},
    {"id": "input_cost_fall", "group": "policy", "plain": "Not scored. No commodity-input mapping with prices was assembled."},
    {"id": "news_sentiment", "group": "sentiment", "plain": "Not scored. No announcement archive or news feed history is on this machine."},
    {"id": "announcement_frequency", "group": "sentiment", "plain": "Not scored. Corporate announcement files are not on this machine."},
)


def weight_for(identity: str, passed: bool, avg_trade_pnl: float | None) -> float:
    """Combinations are trials. They do not add a second weight."""
    if identity not in SINGLES:
        return 0.0
    return catalyst_weight(passed, avg_trade_pnl)


def liquid_mask(median_turnover: np.ndarray, floor: float = MIN_MEDIAN_TURNOVER) -> np.ndarray:
    """The desk's existing ₹5,00,000 median-turnover floor. It is not a searched variant."""
    values = np.asarray(median_turnover, dtype=float)
    return np.isfinite(values) & (values >= floor)


def apply_screens(signal: np.ndarray, base_ok: np.ndarray, median_turnover: np.ndarray) -> np.ndarray:
    return np.asarray(signal, dtype=bool) & np.asarray(base_ok, dtype=bool) & liquid_mask(median_turnover)


def assert_panel_before_test(dates) -> None:
    if any(day >= TEST_START for day in dates):
        raise RuntimeError("uplift panel includes the untouched test")


def hold_path_ok(open_: np.ndarray, close: np.ndarray, entry_index: int, hold: int) -> bool:
    """Entry open, exit open, and each close in the hold must already be printed.

    A missing print is not a price. The next name on that day's score is used instead.
    """
    exit_index = entry_index + hold
    if entry_index < 0 or exit_index >= len(open_) or exit_index >= len(close):
        return False
    entry_open = float(open_[entry_index])
    exit_open = float(open_[exit_index])
    if not (np.isfinite(entry_open) and entry_open > 0 and np.isfinite(exit_open) and exit_open > 0):
        return False
    marks = np.asarray(close[entry_index:exit_index], dtype=float)
    return bool(marks.size) and bool(np.isfinite(marks).all())


def catalyst_weight(passed: bool, avg_trade_pnl: float | None) -> float:
    """Own after-cost edge. A fail, a loss, or a missing number weighs nothing."""
    if not passed or avg_trade_pnl is None:
        return 0.0
    value = float(avg_trade_pnl)
    if not np.isfinite(value) or value <= 0:
        return 0.0
    return value


def daily_score(flags: dict[str, bool], weights: dict[str, float]) -> float:
    total = 0.0
    for name, fired in flags.items():
        if fired:
            total += float(weights.get(name, 0.0))
    return total


def high_breakout_signal(close: np.ndarray) -> np.ndarray:
    """Close above the prior 252-session high. Today's close is not inside that high."""
    single = close.ndim == 1
    values = close[:, None] if single else close
    prior = pd.DataFrame(values).rolling(HIGH_WINDOW).max().shift(1).to_numpy()
    signal = np.isfinite(prior) & (values > prior)
    return signal[:, 0] if single else signal


def volume_delivery_signal(volume: np.ndarray, delivery: np.ndarray, close: np.ndarray, prev: np.ndarray) -> np.ndarray:
    """Volume against the prior 20-session median, delivery at least 50, and a green close."""
    from setu.strategy.variants import prior_rolling_median

    baseline = prior_rolling_median(volume, 20)
    with np.errstate(divide="ignore", invalid="ignore"):
        green = close > prev
    signal = np.isfinite(baseline) & (baseline > 0) & (volume >= VOLUME_MULTIPLE * baseline) & np.isfinite(delivery) & (delivery >= DELIVERY_MIN) & green
    return signal


def rs_rank_signal(close: np.ndarray, nifty_close: np.ndarray, eligible: np.ndarray | None = None) -> np.ndarray:
    """Top of the 20-session excess return versus the Nifty. The rank uses that row only.

    When `eligible` is passed, the rank is among those names. A later row is not an input.
    Pandas percentile rank is rank divided by the count on that row. The cut is 0.90.
    """
    single = close.ndim == 1
    values = close[:, None] if single else close
    stock = pd.DataFrame(values).pct_change(RS_WINDOW)
    market = pd.Series(np.asarray(nifty_close, dtype=float)).pct_change(RS_WINDOW)
    excess = stock.sub(market, axis=0)
    if eligible is not None:
        allowed = np.asarray(eligible, dtype=bool)
        allowed = allowed[:, None] if allowed.ndim == 1 else allowed
        excess = excess.where(pd.DataFrame(allowed, index=excess.index, columns=excess.columns))
    rank = excess.rank(axis=1, pct=True).to_numpy()
    signal = np.isfinite(rank) & (rank >= RS_TOP)
    if eligible is not None:
        signal = signal & allowed
    return signal[:, 0] if single else signal


def ma_reclaim_signal(close: np.ndarray, prev: np.ndarray) -> np.ndarray:
    """Close back above the 50-session average after the previous close was not above it."""
    single = close.ndim == 1
    values = close[:, None] if single else close
    previous = prev[:, None] if single else prev
    average = pd.DataFrame(values).rolling(MA_WINDOW).mean()
    prior_average = average.shift(1).to_numpy()
    now = average.to_numpy()
    signal = np.isfinite(now) & np.isfinite(prior_average) & (values > now) & (previous <= prior_average)
    return signal[:, 0] if single else signal
