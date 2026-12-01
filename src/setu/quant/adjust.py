from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd


@dataclass(frozen=True)
class CorporateAction:
    """Split or bonus. `factor` is new shares per old share, so a 1:1 bonus and a 2-for-1 split are both 2."""

    ex_date: date
    factor: float
    kind: str  # split or bonus
    symbol: str = ""

    def __post_init__(self) -> None:
        if self.factor <= 0:
            raise ValueError("corporate-action factor must be positive")


def adjustment_divisor(index: pd.Index, actions: list[CorporateAction], asof: date | None = None) -> pd.Series:
    """Divide raw prices by this series to express them in share count as of `asof`.

    Only actions with ex_date <= asof are applied, and a bar is adjusted only for
    actions whose ex_date is strictly after the bar. Passing asof=None applies every action.
    """
    days = [ts.date() if hasattr(ts, "date") else ts for ts in index]
    divisor = pd.Series(1.0, index=index, dtype="float64")
    for action in actions:
        if action.factor == 1:
            continue
        if asof is not None and action.ex_date > asof:
            continue
        mask = [day < action.ex_date for day in days]
        divisor.loc[mask] = divisor.loc[mask] * action.factor
    return divisor


def apply_adjustments(
    frame: pd.DataFrame,
    actions: list[CorporateAction],
    asof: date | None = None,
) -> pd.DataFrame:
    """Return a copy with split/bonus adjusted OHLC and volume. Dividends are not adjusted."""
    out = frame.copy()
    if out.empty:
        return out
    divisor = adjustment_divisor(out.index, actions, asof=asof)
    for column in ("open", "high", "low", "close"):
        if column in out.columns:
            out[column] = out[column] / divisor
    if "volume" in out.columns:
        out["volume"] = out["volume"] * divisor
    out["adj_divisor"] = divisor
    return out
