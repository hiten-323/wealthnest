"""Evidence rules for one pre-registered search. The count is the trial budget.

Declared before any return from this search was known. These ids are not added
to the original seven, the nine round-2 ideas, or the three round-3 trials.
A rule whose names come only from the October 2026 Nifty 200 filing cache is
scored and cannot be enabled: that universe is the survivors.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

# Freshness is how many sessions after the event the flag stays on.
# Standalone entries use only the first session after the event.
DELIVERY_PCT_MIN = 60.0
DELIVERY_QTY_MULTIPLE = 1.5
DELIVERY_LOOKBACK = 20
DELIVERY_FRESH = 10
PROMOTER_FRESH = 20
BUYBACK_FRESH = 60
EARNINGS_FRESH = 60
RET_LOOKBACK = 60
VOL_LOOKBACK = 63
LOW_VOL_QUANTILE = 0.25
LOW_VOL_MIN_NAMES = 30
SECTOR_MIN_MEMBERS = 5
CONSECUTIVE_PROFIT_QUARTERS = 4
CONFLUENCE_MINIMA = (4, 5, 6)
PRIMARY_MINIMUM = 4
REWARD_R = 3.0
MIN_EDGE_MULTIPLE = 3.0
PARTIAL_AT_R = 2.0

# Union Budget speech days and the 2019 Lok Sabha counting day. Public record.
# State elections are not in this set.
BLOCKED_ENTRY_DATES = frozenset(
    {
        date(2016, 2, 29),
        date(2017, 2, 1),
        date(2018, 2, 1),
        date(2019, 2, 1),
        date(2019, 7, 5),
        date(2020, 2, 1),
        date(2021, 2, 1),
        date(2019, 5, 23),
    }
)

EQUITY_BUYBACK_DESCS = frozenset(
    {
        "Buyback",
        "Public Announcement - Buyback of Shares",
    }
)
RESULTS_DESC = "Financial Result Updates"

# Client-name patterns for a bulk or block buyer. Word boundaries keep FII/LIC
# from matching inside another word. A bank or operating company is not a fund.
_INSTITUTION = re.compile(
    "|".join(
        (
            r"\bSBI\s+MUTUAL\b",
            r"\bHDFC\s+MUTUAL\b",
            r"\bHDFC\s+MF\b",
            r"\bICICI\s+PRUDENTIAL\b",
            r"\bICICI\s+PRU\b",
            r"\bNIPPON\b",
            r"\bKOTAK\s+(?:MAHINDRA\s+)?MUTUAL\b",
            r"\bAXIS\s+MUTUAL\b",
            r"\bMIRAE\b",
            r"\bUTI\s+MUTUAL\b",
            r"\bDSP\s+(?:MUTUAL|BLACKROCK)\b",
            r"\bFRANKLIN\s+TEMPLETON\b",
            r"\bADITYA\s+BIRLA\b",
            r"\bBIRLA\s+SUN\s+LIFE\b",
            r"\bTATA\s+MUTUAL\b",
            r"\bINVESCO\b",
            r"\bMOTILAL\s+OSWAL\s+MUTUAL\b",
            r"\bEDELWEISS\s+MUTUAL\b",
            r"\bPPFAS\b",
            r"\bPARAG\s+PARIKH\b",
            r"\bLIC\s+MUTUAL\b",
            r"\bLIFE\s+INSURANCE\s+CORPORATION\b",
            r"\bLIC\s+OF\s+INDIA\b",
            r"\bLIC\b",
            r"\bHDFC\s+LIFE\b",
            r"\bICICI\s+LOMBARD\b",
            r"\bSBI\s+LIFE\b",
            r"\bBAJAJ\s+ALLIANZ\b",
            r"\bNEW\s+INDIA\s+ASSURANCE\b",
            r"\bGENERAL\s+INSURANCE\b",
            r"\bMUTUAL\s+FUND\b",
            r"\bFII\b",
            r"\bFPI\b",
            r"\bFOREIGN\s+PORTFOLIO\b",
        )
    ),
    re.IGNORECASE,
)

FLAG_NAMES = (
    "delivery",
    "low_vol",
    "relative_strength",
    "sector_top",
    "promoter",
    "buyback",
    "earnings",
)


@dataclass(frozen=True)
class EvidenceIdea:
    id: str
    enableable: bool
    description: str

    @property
    def family(self) -> str:
        return "confluence" if self.enableable else "confluence_survivorship"


EVIDENCE_IDEAS: tuple[EvidenceIdea, ...] = (
    EvidenceIdea(
        "delivery_spike",
        True,
        "Buy the next open after an EQ-series session whose delivery percent is at least 60, whose close is above the previous close, and whose deliverable quantity is at least 1.5 times the prior 20-session upper median. Liquidity and the surveillance-series exclusion apply.",
    ),
    EvidenceIdea(
        "low_vol_tilt",
        True,
        "Buy the next open when the prior 63 causal daily-return standard deviations sit at or below the 25th percentile of liquid EQ names that day, and at least 30 such names exist.",
    ),
    EvidenceIdea(
        "relative_strength",
        True,
        "Buy the next open when the prior 60-session causal return beats the Nifty and the raw close is above its 200-day average.",
    ),
    EvidenceIdea(
        "sector_top",
        True,
        "Buy the next open when the stock's industry, taken from the latest Nifty 200 membership file dated on or before that session, is the single best industry by equal-weight 60-session causal return, with at least five liquid members, and the stock's own 60-session return is positive.",
    ),
    EvidenceIdea(
        "promoter_open_market_bhav",
        True,
        "Buy the next open after a material open-market promoter, promoter-group, director, or KMP equity buy on the NSE PIT or SAST tape. The 0.10% of market-cap rule is unchanged. Market cap uses the previous raw bhavcopy close. An XBRL link with no cached file is omitted. A SAST row still needs the PDF phrase and the share count.",
    ),
    EvidenceIdea(
        "rs_avoid_calendar",
        True,
        "The relative-strength rule, with no entry on a Union Budget speech day or on 23 May 2019.",
    ),
    EvidenceIdea(
        "confluence_min_4",
        True,
        "Buy the next open when at least four of the seven binary flags are on, the previous Nifty close is above its 200-day average, and the entry day is not a budget or counting day. Missing evidence is zero.",
    ),
    EvidenceIdea(
        "confluence_min_5",
        True,
        "The same confluence rule with a minimum of five flags.",
    ),
    EvidenceIdea(
        "confluence_min_6",
        True,
        "The same confluence rule with a minimum of six flags.",
    ),
    EvidenceIdea(
        "confluence_min_4_fixed_stop",
        True,
        "The minimum-four entries with the initial stop left where it was set. No ATR trail, no profit ratchet, and no partial sale.",
    ),
    EvidenceIdea(
        "confluence_min_4_no_partial",
        True,
        "The minimum-four entries with the trail and the time stop, and no partial sale at 2R.",
    ),
    EvidenceIdea(
        "confluence_min_4_time15",
        True,
        "The minimum-four entries with the trail and a partial at 2R, and the time stop cut to 15 sessions.",
    ),
    EvidenceIdea(
        "lowprice_breakout_nifty",
        True,
        "Buy the next open after an EQ close under ₹50 that is a new 252-session high on the causal price level, while the previous Nifty close is above its 200-day average.",
    ),
    EvidenceIdea(
        "lowprice_promoter_open_market",
        True,
        "The promoter rule restricted to a previous raw bhavcopy close under ₹50.",
    ),
    EvidenceIdea(
        "lowprice_ensemble_agree",
        True,
        "Buy only when the low-price breakout and the low-price promoter rule name the same symbol for the same next open.",
    ),
    EvidenceIdea(
        "buyback_announcement",
        False,
        "Buy the next open after the first exchange blurb whose description is Buyback or Public Announcement - Buyback of Shares, excluding debenture and NCD text. The file is the current Nifty 200 announcement cache. Not enableable.",
    ),
    EvidenceIdea(
        "earnings_consistency",
        False,
        "Buy the next open after a filing that makes four consecutive quarters of strictly rising, strictly positive net profit. The statements are the current Nifty 200 financial cache. Not enableable.",
    ),
    EvidenceIdea(
        "rs_avoid_results",
        False,
        "Relative strength on symbols that appear in the current Nifty 200 announcement cache, with no entry on the session of a Financial Result Updates filing or the following session. Not enableable.",
    ),
)


def evidence_trials() -> int:
    return len(EVIDENCE_IDEAS)


def institution_buyer(name: str | None) -> bool:
    """True when the client name matches a declared fund, insurer, or FPI pattern."""
    if not name or not str(name).strip():
        return False
    return _INSTITUTION.search(str(name)) is not None


def delivery_spike(
    delivery_pct: float | None,
    close: float | None,
    previous_close: float | None,
    deliverable_qty: float | None,
    prior_median_qty: float | None,
) -> bool:
    values = (delivery_pct, close, previous_close, deliverable_qty, prior_median_qty)
    if any(value is None or value != value for value in values):
        return False
    if prior_median_qty <= 0 or previous_close <= 0:
        return False
    if delivery_pct < DELIVERY_PCT_MIN:
        return False
    if close <= previous_close:
        return False
    return deliverable_qty >= DELIVERY_QTY_MULTIPLE * prior_median_qty


def upper_median(values: list[float]) -> float | None:
    """Same order statistic as the low-price liquidity check: index len//2 of the sorted window."""
    window = [value for value in values if value == value and value >= 0]
    if not window:
        return None
    ordered = sorted(window)
    return ordered[len(ordered) // 2]


def earnings_consistent(net_profits: list[float | None]) -> bool:
    """Four latest quarters, each profit positive and strictly above the previous quarter."""
    if len(net_profits) < CONSECUTIVE_PROFIT_QUARTERS:
        return False
    last = net_profits[-CONSECUTIVE_PROFIT_QUARTERS:]
    if any(value is None or value != value or value <= 0 for value in last):
        return False
    return all(last[index] > last[index - 1] for index in range(1, len(last)))


def is_equity_buyback(description: str | None, text: str | None) -> bool:
    blob = f"{description or ''} {text or ''}".lower()
    if any(word in blob for word in ("debenture", "ncd", "bond")):
        return False
    return (description or "") in EQUITY_BUYBACK_DESCS


def confluence_count(flags: dict[str, bool]) -> int:
    """Missing keys are zero. A flag that was never observed does not add a point."""
    return sum(1 for name in FLAG_NAMES if flags.get(name) is True)


def low_vol_threshold(vols: list[float]) -> float | None:
    clean = sorted(value for value in vols if value == value and value >= 0)
    if len(clean) < LOW_VOL_MIN_NAMES:
        return None
    index = int(LOW_VOL_QUANTILE * (len(clean) - 1))
    return clean[index]


def blocked_entry(day: date) -> bool:
    return day in BLOCKED_ENTRY_DATES
