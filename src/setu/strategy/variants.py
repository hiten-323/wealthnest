"""Registered variants for the falling-market search.

The list is the trial count. A variant is added only by editing this grid
before a run, not after reading a return. Blocked families are not trials:
their source was not on disk, so no return was computed and none can be picked.

Signals read bars at or before the signal close. The fill is a later open,
except the same-session variant, which sells that session's close. A tick-level
intraday path is not in the grid.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from setu.strategy.costs import CostSchedule, execution_drag_rate, trade_costs

# Scored searches already on disk: 7 + 9 + 3 + 18 + 4 + 3.
TRUE_PRIOR_TRIALS = 44
MAX_ABS_CLOSE_CHANGE = 0.20
MAX_BAR_RANGE = 0.10


@dataclass(frozen=True)
class Variant:
    id: str
    family: str
    description: str
    hold: int
    liquidity: float
    stop_atr: float | None = 1.0
    stop_pct: float | None = None
    target_r: float = 2.0
    lookback: int = 5
    rs_mode: str = "green_or_beat"
    excess_min: float = 0.0
    delivery: str = "none"
    delivery_min: float = 0.0
    beta_low: float = float("-inf")
    beta_high: float = float("inf")
    beta_catalyst: bool = False
    high_fraction: float = 0.95
    gap: float = 0.01
    volume_multiple: float = 2.0
    range_lookback: int = 20
    range_width: float = 0.08
    drop: float = -0.03
    require_green: bool = False
    combo: str = ""


def _rs(lookback: int, **kwargs) -> Variant:
    hold = kwargs.pop("hold", 5)
    delivery = kwargs.pop("delivery", "rising")
    mode = kwargs.pop("rs_mode", "green_or_beat")
    extra = kwargs.pop("tag", "")
    identity = f"rs_n{lookback}_h{hold}_{delivery}_{mode}{extra}"
    return Variant(
        id=identity,
        family="relative_strength",
        description=f"Down-day relative strength, lookback {lookback}, hold {hold}, delivery {delivery}, mode {mode}. {extra}".strip(),
        hold=hold,
        lookback=lookback,
        delivery=delivery,
        rs_mode=mode,
        **kwargs,
    )


def variant_specs() -> tuple[Variant, ...]:
    """Every scored configuration. Order is fixed. Length is the new-trial count."""
    rows: list[Variant] = []
    base = dict(liquidity=500_000.0, stop_atr=1.0, stop_pct=None, target_r=2.0)
    for lookback in (3, 5, 10, 20):
        rows.append(_rs(lookback, **base))
    for minimum in (40.0, 50.0, 60.0):
        rows.append(_rs(5, delivery="minimum", delivery_min=minimum, tag=f"_d{int(minimum)}", **base))
    for mode, excess, tag in (("beat", 0.0, "_beat0"), ("beat", 0.005, "_beat50bps"), ("beat", 0.01, "_beat100bps")):
        rows.append(_rs(5, rs_mode=mode, excess_min=excess, tag=tag, **base))
    for hold in (0, 1, 3, 10):
        rows.append(_rs(5, hold=hold, tag=f"_hold{hold}", **base))
    rows.append(_rs(5, tag="_t3r", **{**base, "target_r": 3.0}))
    rows.append(_rs(5, tag="_stop3pct", **{**base, "stop_atr": None, "stop_pct": 0.03}))
    rows.append(_rs(5, tag="_stop5pct", **{**base, "stop_atr": None, "stop_pct": 0.05}))
    for floor, tag in ((2_000_000.0, "_liq2m"), (5_000_000.0, "_liq5m")):
        rows.append(_rs(5, tag=tag, **{**base, "liquidity": floor}))
    for low, high, name in ((float("-inf"), 0.0, "le0"), (0.0, 0.5, "to0_5"), (0.5, 1.0, "to1"), (1.0, float("inf"), "gt1")):
        rows.append(
            Variant(
                id=f"beta_{name}_h5_catalyst",
                family="beta",
                description=f"Beta bucket {name} with a bulk or block buy in the last 5 sessions. Hold 5.",
                hold=5,
                liquidity=500_000.0,
                beta_low=low,
                beta_high=high,
                beta_catalyst=True,
            )
        )
    for hold in (1, 10):
        rows.append(
            Variant(
                id=f"beta_le0_h{hold}_catalyst",
                family="beta",
                description=f"Beta at or below zero with a bulk or block buy. Hold {hold}.",
                hold=hold,
                liquidity=500_000.0,
                beta_low=float("-inf"),
                beta_high=0.0,
                beta_catalyst=True,
            )
        )
    rows.append(
        Variant(
            id="beta_le0_h5_nocatalyst",
            family="beta",
            description="Beta at or below zero, no deal required. Hold 5.",
            hold=5,
            liquidity=500_000.0,
            beta_low=float("-inf"),
            beta_high=0.0,
            beta_catalyst=False,
        )
    )
    for fraction in (0.90, 0.95, 0.98):
        for hold in (1, 5, 10):
            rows.append(
                Variant(
                    id=f"high_{int(fraction * 100)}_h{hold}",
                    family="high_while_weak",
                    description=f"Close at least {fraction:.0%} of its 252-session high while the Nifty is under its 200-day average. Hold {hold}.",
                    hold=hold,
                    liquidity=500_000.0,
                    high_fraction=fraction,
                )
            )
    for hold in (0, 1, 3, 5, 10):
        rows.append(
            Variant(
                id=f"bulk_follow_h{hold}",
                family="bulk_follow",
                description=f"Buy the next open after an NSE bulk or block buy. Hold {hold}. The deal session is not the fill.",
                hold=hold,
                liquidity=500_000.0,
            )
        )
    for hold in (1, 5):
        rows.append(
            Variant(
                id=f"bulk_follow_green_h{hold}",
                family="bulk_follow",
                description=f"Bulk or block buy on a day the stock also closed green. Hold {hold}.",
                hold=hold,
                liquidity=500_000.0,
                require_green=True,
            )
        )
    for gap, multiple, hold in (
        (0.01, 1.5, 1),
        (0.01, 1.5, 5),
        (0.01, 2.0, 1),
        (0.01, 2.0, 5),
        (0.02, 1.5, 1),
        (0.02, 1.5, 5),
        (0.02, 2.0, 1),
        (0.02, 2.0, 5),
    ):
        rows.append(
            Variant(
                id=f"gap_{int(gap * 1000)}_vol{int(multiple * 10)}_h{hold}",
                family="gap_volume",
                description=(
                    f"Open at least {gap:.1%} above the previous close and volume at least {multiple:.1f} times the prior 20-session median. "
                    "Positive-news filings are not on this machine, so this is the price leg only. Hold "
                    f"{hold}."
                ),
                hold=hold,
                liquidity=500_000.0,
                gap=gap,
                volume_multiple=multiple,
            )
        )
    for lookback, width, hold in (
        (10, 0.05, 5),
        (10, 0.05, 10),
        (10, 0.08, 5),
        (10, 0.08, 10),
        (20, 0.05, 5),
        (20, 0.05, 10),
        (20, 0.08, 5),
        (20, 0.08, 10),
    ):
        rows.append(
            Variant(
                id=f"break_n{lookback}_w{int(width * 100)}_h{hold}",
                family="breakout",
                description=f"Close above the prior {lookback}-session high after a range no wider than {width:.0%} of price. Hold {hold}.",
                hold=hold,
                liquidity=500_000.0,
                range_lookback=lookback,
                range_width=width,
            )
        )
    for drop, hold in ((-0.03, 1), (-0.03, 3), (-0.03, 5), (-0.05, 1), (-0.05, 3), (-0.05, 5)):
        rows.append(
            Variant(
                id=f"revert_{int(abs(drop) * 100)}_h{hold}",
                family="liquid_mean_reversion",
                description=(
                    f"Prior 5-session return at or below {drop:.0%} and prior turnover median at least ₹20,00,000. Hold {hold}. "
                    "Earnings, debt, and governance were not on this machine, so this is not a quality screen."
                ),
                hold=hold,
                liquidity=2_000_000.0,
                drop=drop,
            )
        )
    combos = (
        ("combo_rs_delivery_bulk", "Relative strength, rising delivery, and a bulk or block buy.", "rs_delivery_bulk"),
        ("combo_rs_beta", "Relative strength and beta at or below zero.", "rs_beta"),
        ("combo_rs_high", "Relative strength and a 52-week high while the index is weak.", "rs_high"),
        ("combo_beta_bulk_delivery", "Beta at or below zero, a bulk or block buy, and delivery at least 50.", "beta_bulk_delivery50"),
        ("combo_rs_beta_bulk_delivery", "Relative strength, beta at or below zero, a bulk or block buy, and rising delivery.", "rs_beta_bulk_delivery"),
    )
    for identity, text, combo in combos:
        rows.append(
            Variant(
                id=identity,
                family="combination",
                description=text + " Hold 5. Two to four of those flags, fixed before the run.",
                hold=5,
                liquidity=500_000.0,
                combo=combo,
                delivery="rising",
            )
        )
    return tuple(rows)


def blocked_specs() -> tuple[dict, ...]:
    """Specified, not scored, and not part of the deflated-Sharpe count."""
    return (
        {
            "id": "intraday_tick",
            "family": "holding",
            "plain": "Not scored. No intraday tape is on this machine, so a tick-level same-day path was not invented. The same-session variants use the daily bar only.",
        },
        {
            "id": "sector_filter",
            "family": "sector",
            "plain": "Not scored. FMCG, pharma, and IT filters need point-in-time membership. The current constituent lists are undated and were not used.",
        },
        {
            "id": "gap_up_positive_news",
            "family": "gap_news",
            "plain": "Not scored. No news or announcement archive is on this machine. Gap-and-volume variants do not stand in for the news leg.",
        },
        {
            "id": "post_results_drift",
            "family": "results",
            "plain": "Not scored. No point-in-time results calendar is on this machine.",
        },
        {
            "id": "mf_portfolio_additions",
            "family": "holdings",
            "plain": "Not scored. No AMC portfolio workbook is on this machine.",
        },
        {
            "id": "quality_large_mean_reversion",
            "family": "quality",
            "plain": "Not scored. Earnings, debt, and governance are not on this machine, so a quality flag was not filled in. The liquid mean-reversion variants are a different rule.",
        },
        {
            "id": "index_inclusion_candidates",
            "family": "index",
            "plain": "Not scored. No point-in-time index reconstitution file is on this machine. Today's membership list was not used.",
        },
    )


def trial_count(scored: int) -> int:
    if scored < 1:
        raise ValueError("scored")
    return TRUE_PRIOR_TRIALS + scored


def is_near_miss(trades: int, profit_factor: float | None, avg_trade_pnl: float | None, passed: bool) -> bool:
    """Fixed before the run. A near miss cleared size, profit factor, and the average trade, and still failed."""
    if passed:
        return False
    if trades < 30 or profit_factor is None or avg_trade_pnl is None:
        return False
    return profit_factor >= 1.0 and avg_trade_pnl > 0


def rs_signal(
    stock_return: np.ndarray,
    market_return: np.ndarray,
    delivery: np.ndarray,
    eligible: np.ndarray,
    lookback: int,
    mode: str,
    excess_min: float,
    delivery_mode: str,
    delivery_min: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Boolean signal and score at each date. A later row is not read when marking an earlier one."""
    single = stock_return.ndim == 1
    stock = stock_return[:, None] if single else stock_return
    delivered = delivery[:, None] if single else delivery
    allowed = eligible[:, None] if single else eligible
    days, names = stock.shape
    signal = np.zeros((days, names), dtype=bool)
    score = np.full((days, names), np.nan)
    down = np.flatnonzero(np.isfinite(market_return) & (market_return < 0))
    if len(down) < lookback:
        return (signal[:, 0], score[:, 0]) if single else (signal, score)
    for cursor in range(lookback - 1, len(down)):
        window = down[cursor - lookback + 1 : cursor + 1]
        latest = int(window[-1])
        prior = int(window[-2])
        block = stock[window]
        market = market_return[window][:, None]
        if mode == "green_or_beat":
            good = (block > 0) | (block > market)
        else:
            good = (block - market) >= excess_min
        good = np.isfinite(block) & np.isfinite(market) & good
        if not good.all(axis=0).any():
            continue
        keep = good.all(axis=0) & allowed[latest]
        if delivery_mode == "rising":
            keep = keep & np.isfinite(delivered[latest]) & np.isfinite(delivered[prior]) & (delivered[latest] > delivered[prior])
        elif delivery_mode == "minimum":
            keep = keep & np.isfinite(delivered[latest]) & (delivered[latest] >= delivery_min)
        excess = stock[latest] - market_return[latest]
        signal[latest, keep] = True
        score[latest, keep] = excess[keep]
    if single:
        return signal[:, 0], score[:, 0]
    return signal, score


def beta_bucket_mask(beta: np.ndarray, low: float, high: float) -> np.ndarray:
    """(low, high]. A non-positive high with an infinite low is beta <= high."""
    finite = np.isfinite(beta)
    if low == float("-inf"):
        return finite & (beta <= high)
    if high == float("inf"):
        return finite & (beta > low)
    return finite & (beta > low) & (beta <= high)


def prior_rolling_median(values: np.ndarray, window: int) -> np.ndarray:
    """Median of the prior `window` rows. The current row is not inside its own median."""
    frame = values if values.ndim == 2 else values[:, None]
    import pandas as pd

    shifted = pd.DataFrame(frame).rolling(window).median().shift(1).to_numpy()
    return shifted[:, 0] if values.ndim == 1 else shifted


def gap_volume_signal(open_: np.ndarray, prev: np.ndarray, volume: np.ndarray, gap: float, multiple: float) -> np.ndarray:
    baseline = prior_rolling_median(volume, 20)
    with np.errstate(divide="ignore", invalid="ignore"):
        jumped = open_ / prev - 1.0
    return np.isfinite(jumped) & np.isfinite(baseline) & (baseline > 0) & (jumped >= gap) & (volume >= multiple * baseline)


def tight_breakout_signal(high: np.ndarray, low: np.ndarray, close: np.ndarray, lookback: int, max_width: float) -> np.ndarray:
    """The range is the prior window only. Today's close may break it. Today's high is not part of the range."""
    import pandas as pd

    single = high.ndim == 1
    highs = high[:, None] if single else high
    lows = low[:, None] if single else low
    closes = close[:, None] if single else close
    prior_high = pd.DataFrame(highs).rolling(lookback).max().shift(1).to_numpy()
    prior_low = pd.DataFrame(lows).rolling(lookback).min().shift(1).to_numpy()
    width = (prior_high - prior_low) / closes
    signal = np.isfinite(width) & (width <= max_width) & (closes > prior_high)
    return signal[:, 0] if single else signal


def mean_reversion_signal(close: np.ndarray, drop: float) -> np.ndarray:
    """Five-session return ending at this row. Later closes are not in the return."""
    import pandas as pd

    single = close.ndim == 1
    values = close[:, None] if single else close
    change = pd.DataFrame(values).pct_change(5).to_numpy()
    signal = np.isfinite(change) & (change <= drop)
    return signal[:, 0] if single else signal


def round_trip_pnl(raw_entry: float, raw_exit: float, qty: int, schedule: CostSchedule | None = None) -> dict:
    """Delivery round trip. Buy price is worsened by the drag, and so is the sell."""
    if qty < 1:
        raise ValueError("qty")
    schedule = schedule or CostSchedule()
    drag = execution_drag_rate(schedule)
    buy_px = float(raw_entry) * (1.0 + drag)
    sell_px = float(raw_exit) * (1.0 - drag)
    buy = trade_costs("BUY", buy_px * qty, "NSE", schedule)
    sell = trade_costs("SELL", sell_px * qty, "NSE", schedule)
    pnl = sell_px * qty - sell.total - (buy_px * qty + buy.total)
    return {
        "buy_px": buy_px,
        "sell_px": sell_px,
        "costs": buy.total + sell.total,
        "slippage": drag * (float(raw_entry) + float(raw_exit)) * qty,
        "pnl": pnl,
    }
