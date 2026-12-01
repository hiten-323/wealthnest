"""NSE equity corporate-action factors. Dividends and rights are not price factors."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from setu.quant.adjust import CorporateAction

_BONUS = re.compile(r"(?:bonus|bon)(?![a-z])\s*(?:[-–]\s*)?(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", re.I)
_FROM_TO = re.compile(
    r"(?:from|frm)\s+(?:rs\.?|re\.?)?\s*(\d+(?:\.\d+)?)\s*/?-?\s*(?:per\s+share\s*)?to\s+(?:rs\.?|re\.?)\s*(\d+(?:\.\d+)?)",
    re.I,
)
_FV = re.compile(
    r"(?:fv|face\s*val\w*)\s*spli?t\s*[-–]?\s*(?:rs\.?|re\.?)?\s*(\d+(?:\.\d+)?)\s*/?-?\s*to\s+(?:rs\.?|re\.?)\s*(\d+(?:\.\d+)?)",
    re.I,
)
_EQUITY_SERIES = {"EQ", "BE", "BZ", "SM", "ST"}


def parse_purpose(purpose: str) -> float | None:
    """New shares per old share. A 1:1 bonus and a face-value split from 10 to 5 are both 2.

    Bonus debentures, DVR bonuses, and rights issues are not share-count adjustments.
    """
    text = str(purpose or "").strip()
    if not text:
        return None
    low = text.lower()
    factor = 1.0
    found = False
    share_bonus = "debenture" not in low and "dvr" not in low and "preference" not in low and "rights" not in low
    if share_bonus:
        match = _BONUS.search(text)
        if match:
            new, old = float(match.group(1)), float(match.group(2))
            if new > 0 and old > 0:
                factor *= (new + old) / old
                found = True
    if any(word in low for word in ("split", "splt", "sub-div", "sub div", "consolidat")):
        match = _FROM_TO.search(text) or _FV.search(text)
        if match:
            old_fv, new_fv = float(match.group(1)), float(match.group(2))
            if old_fv > 0 and new_fv > 0 and old_fv != new_fv:
                factor *= old_fv / new_fv
                found = True
    if not found or factor <= 0:
        return None
    return factor


def parse_ex_date(value) -> datetime | None:
    text = str(value or "").strip()
    if not text or text in {"-", "nan", "NaT"}:
        return None
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:11] if fmt != "%Y-%m-%d" else text[:10], fmt)
        except ValueError:
            continue
    return None


def actions_from_frame(frame: pd.DataFrame) -> tuple[list[CorporateAction], dict[str, int]]:
    """One factor per symbol and ex-date. Two different factors on the same day are multiplied."""
    counts = {
        "rows": int(len(frame)),
        "parsed": 0,
        "skipped_series": 0,
        "skipped_purpose": 0,
        "skipped_ex_date": 0,
    }
    grouped: dict[tuple[str, object], float] = {}
    seen_purpose: set[tuple[str, object, str]] = set()
    for record in frame.to_dict(orient="records"):
        series = str(record.get("SERIES") or "").strip().upper()
        if series not in _EQUITY_SERIES:
            counts["skipped_series"] += 1
            continue
        purpose = str(record.get("PURPOSE") or "")
        factor = parse_purpose(purpose)
        if factor is None:
            counts["skipped_purpose"] += 1
            continue
        ex_date = parse_ex_date(record.get("EX-DATE"))
        symbol = str(record.get("SYMBOL") or "").strip().upper()
        if ex_date is None or not symbol:
            counts["skipped_ex_date"] += 1
            continue
        marker = (symbol, ex_date.date(), purpose.strip().lower())
        if marker in seen_purpose:
            continue
        seen_purpose.add(marker)
        key = (symbol, ex_date.date())
        grouped[key] = grouped.get(key, 1.0) * factor
        counts["parsed"] += 1
    actions = [
        CorporateAction(ex_date=day, factor=factor, kind="split_or_bonus", symbol=symbol)
        for (symbol, day), factor in sorted(grouped.items())
        if factor != 1
    ]
    counts["actions"] = len(actions)
    return actions, counts


def load_nse_actions(directory: Path) -> tuple[list[CorporateAction], dict[str, int]]:
    frames = []
    for path in sorted(directory.glob("*.csv")):
        frames.append(pd.read_csv(path))
    if not frames:
        return [], {"files": 0, "rows": 0, "actions": 0}
    combined = pd.concat(frames, ignore_index=True)
    actions, counts = actions_from_frame(combined)
    counts["files"] = len(frames)
    return actions, counts


def actions_for_symbol(actions: list[CorporateAction], symbol: str) -> list[CorporateAction]:
    key = symbol.upper().removesuffix(".NS")
    return [action for action in actions if action.symbol == key]
