"""Apply NSE split and bonus factors to a raw OHLC spine.

The Yahoo close used by this study is already split- and bonus-adjusted. Running
this function on that cache divides prices a second time. The round-2 study does
not call it. Yahoo's adjusted close column is left unchanged here so a dividend
residual can still be measured against it.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from setu.data.corporate_actions import actions_for_symbol
from setu.quant.adjust import CorporateAction, apply_adjustments

_LEAVE = {"LIQUIDBEES.NS", "NIFTYBEES.NS"}


def build_adjusted_frames(
    frames: dict[str, pd.DataFrame],
    actions: list[CorporateAction],
) -> tuple[dict[str, pd.DataFrame], dict]:
    adjusted: dict[str, pd.DataFrame] = {}
    touched = 0
    unmatched = 0
    residuals = []
    ex_date_checks = []
    symbols_with_actions = {action.symbol for action in actions}
    cache_symbols = set()
    for key, frame in frames.items():
        if frame is None or getattr(frame, "empty", True):
            adjusted[key] = frame
            continue
        if key.startswith("^") or key in _LEAVE:
            adjusted[key] = frame
            continue
        symbol = key.upper().removesuffix(".NS")
        cache_symbols.add(symbol)
        mine = actions_for_symbol(actions, symbol)
        out = frame.copy()
        out["raw_close"] = out["close"].astype(float)
        if mine:
            touched += 1
            out = apply_adjustments(out, mine)
            ex_date_checks.extend(_ex_date_gaps(out, mine))
        else:
            unmatched += 0
        residuals.extend(_residual(out))
        adjusted[key] = out
    missing_symbols = sorted(symbols_with_actions - cache_symbols)
    notes = {
        "symbols_in_price_cache": len(cache_symbols),
        "symbols_with_a_factor_applied": touched,
        "action_symbols_not_in_the_price_cache": len(missing_symbols),
        "yahoo_adjusted_close_residual": _summarise_residual(residuals),
        "ex_date_return_check": _summarise_ex_dates(ex_date_checks),
        "note": (
            "Prices are Yahoo unadjusted OHLC divided by NSE split and bonus factors. "
            "Yahoo adjusted close also removes dividends, so a residual is expected. "
            "Symbols that changed their ticker are not renamed; those actions stay unmatched."
        ),
    }
    return adjusted, notes


def _residual(frame: pd.DataFrame) -> list[float]:
    if "adj_close" not in frame.columns or "close" not in frame.columns:
        return []
    yahoo = frame["adj_close"].astype(float)
    ours = frame["close"].astype(float)
    mask = (yahoo > 0) & (ours > 0)
    if not mask.any():
        return []
    gap = (ours[mask] - yahoo[mask]).abs() / yahoo[mask]
    # One figure per symbol: the median bar, so a long history does not drown the summary.
    return [float(gap.median())]


def _summarise_residual(values: list[float]) -> dict:
    if not values:
        return {"symbols": 0}
    series = pd.Series(values)
    return {
        "symbols": int(len(series)),
        "median_of_symbol_median_abs_gap": float(series.median()),
        "share_of_symbols_with_median_gap_above_1pct": float((series > 0.01).mean()),
        "share_of_symbols_with_median_gap_above_5pct": float((series > 0.05).mean()),
    }


def _ex_date_gaps(frame: pd.DataFrame, actions: list[CorporateAction]) -> list[dict]:
    if "raw_close" not in frame.columns:
        return []
    rows = []
    raw = frame["raw_close"].astype(float)
    close = frame["close"].astype(float)
    for action in actions:
        if action.ex_date not in frame.index:
            continue
        loc = frame.index.get_loc(action.ex_date)
        if not isinstance(loc, int) or loc == 0:
            continue
        prev = frame.index[loc - 1]
        if raw.loc[prev] <= 0 or close.loc[prev] <= 0:
            continue
        rows.append(
            {
                "symbol": action.symbol,
                "ex_date": action.ex_date.isoformat(),
                "factor": action.factor,
                "raw_return": float(raw.loc[action.ex_date] / raw.loc[prev] - 1),
                "adjusted_return": float(close.loc[action.ex_date] / close.loc[prev] - 1),
            }
        )
    return rows


def _summarise_ex_dates(rows: list[dict]) -> dict:
    if not rows:
        return {"ex_dates_on_a_cached_session": 0}
    raw = pd.Series([row["raw_return"] for row in rows])
    adj = pd.Series([row["adjusted_return"] for row in rows])
    return {
        "ex_dates_on_a_cached_session": int(len(rows)),
        "median_abs_raw_return": float(raw.abs().median()),
        "median_abs_adjusted_return": float(adj.abs().median()),
        "share_abs_adjusted_return_above_20pct": float((adj.abs() > 0.20).mean()),
    }


def write_adjusted_cache(source: Path, dest: Path, actions: list[CorporateAction]) -> dict:
    payload = pd.read_pickle(source)
    frames, notes = build_adjusted_frames(payload["frames"], actions)
    pd.to_pickle({"frames": frames, "errors": payload.get("errors") or [], "adjustment": notes}, dest)
    return notes
