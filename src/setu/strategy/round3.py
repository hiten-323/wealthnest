"""Three pre-registered trials. The count is the multiple-testing budget.

Declared before this run. Nothing here is added or retuned after a result.
These ids are not part of the original seven or the nine round-2 ideas.
"""

from __future__ import annotations

from dataclasses import dataclass

# Set before any round-3 result was known.
MATERIAL_MARKET_CAP_FRACTION = 0.001
MOMENTUM_LOOKBACK = 252
MOMENTUM_SKIP = 21
BUYER_CATEGORIES = (
    "promoters",
    "promoter group",
    "director",
    "key managerial personnel",
)
# Direct-plan candidates. The backtest uses the one whose AMFI NAV starts earliest.
INDEX_SCHEME_CANDIDATES = (120716, 119063, 119827, 118741)
LIQUID_SCHEME_CANDIDATES = (119091, 118701, 119800, 103734)
# Names read from AMFI NAVAll on 19 Oct 2026. They label the codes. They do not choose a scheme.
SCHEME_LABELS = {
    120716: "UTI Nifty 50 Index Fund Direct Plan Growth",
    119063: "HDFC Nifty 50 Index Fund Direct Plan Growth",
    119827: "SBI Nifty Index Fund Direct Plan Growth",
    118741: "Nippon India Index Fund Nifty 50 Plan Direct Plan Growth",
    119091: "HDFC Liquid Fund Direct Plan Growth",
    118701: "Nippon India Liquid Fund Direct Plan Growth",
    119800: "SBI Liquid Fund Direct Plan Growth",
    103734: "Quantum Liquid Fund Direct Plan Growth",
}
# International sleeve: the series with the earliest bar is used. No return is consulted.
INTERNATIONAL_ETFS = ("MON100.NS", "MASPTOP50.NS")
# Purchase stamp duty from 1 July 2020. Not applied before that date.
STAMP_DUTY_FROM = "2020-07-01"
STAMP_DUTY_RATE = 0.00005


@dataclass(frozen=True)
class Round3Idea:
    id: str
    kind: str
    description: str

    @property
    def family(self) -> str:
        return self.kind


ROUND3_IDEAS: tuple[Round3Idea, ...] = (
    Round3Idea(
        "promoter_open_market",
        "stock",
        "Buy the next open after an NSE PIT or SAST disclosure, read from the exchange table and from XBRL when the feed links one, of an open-market equity buy by a promoter, promoter group, director, or KMP, when the disclosed value is at least 0.10% of point-in-time market cap. Market cap is post-deal shares divided by the disclosed holding percent, times the previous raw close. Exits are the existing preservation exits.",
    ),
    Round3Idea(
        "dual_momentum_tri",
        "sleeve",
        "Once a month, hold the stronger of the Nifty 50 total-return index and GOLDBEES when its 12-month return, skipping the latest month, is positive and above the liquid-fund return over that span. Otherwise hold the liquid yield. An asset is eligible only once it has 252 sessions. Switches pay the equity-delivery cost schedule on the notional.",
    ),
    Round3Idea(
        "dual_momentum_broad",
        "sleeve",
        "The same monthly rule on a wider menu: Nifty 50 TRI, Nifty Next 50 TRI, Nifty Midcap 150 TRI, GOLDBEES, and one international ETF chosen as the pre-registered ticker whose history starts earliest. A sleeve with no downloaded series is absent. Otherwise the liquid yield.",
    ),
)


def round3_trials() -> int:
    return len(ROUND3_IDEAS)
