"""Institutional-buying rules. Declared before any return from this search.

The deflated-Sharpe count for a rule that is actually run is the 18 evidence
trials already scored, plus the variants run here. An unrun source is not a
trial. The earlier 7, 9, and 3 are a separate cumulative search and are not
added into this probability.

One holding-rise rule: the number of schemes with a positive share quantity
is at least one higher than in the immediately previous calendar month.
A 0.50 percentage-point ownership test is not run. These files do not contain
shares outstanding, and that threshold is not a second trial.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from setu.strategy.candidates import TEST_START, VALIDATION_END, VALIDATION_START
from setu.strategy.confluence import evidence_trials, institution_buyer

# The only rise that is scored. Not a grid.
HOLDING_RISE_MIN_SCHEMES = 1
# Used only when the file does not state a disclosure date.
DISCLOSURE_DAY = 10
PRIOR_EVIDENCE_TRIALS = evidence_trials()


@dataclass(frozen=True)
class InstitutionalIdea:
    id: str
    needs: str
    description: str


INSTITUTIONAL_IDEAS: tuple[InstitutionalIdea, ...] = (
    InstitutionalIdea(
        "institution_bulk_buy",
        "bulk",
        "Buy the next session after an NSE bulk or block deal whose client name matches a fund, insurer, or FPI and whose side is buy. The deal date has no clock, so the fill is never that session. The same liquidity and EQ-series screen as the bhavcopy promoter rule applies on the deal date.",
    ),
    InstitutionalIdea(
        "institution_bulk_and_promoter",
        "bulk+promoter",
        "The same next open has to be both an institution bulk buy and a material open-market promoter buy. Promoter qualification is the existing rule. An XBRL link that did not download is omitted.",
    ),
    InstitutionalIdea(
        "mf_holding_rise",
        "portfolios",
        "Buy the next session after the disclosure date when the number of schemes holding the ISIN is at least one higher than in the previous calendar month. If the file states no disclosure date, the date is the 10th of the following month. A missing previous month is not a rise.",
    ),
    InstitutionalIdea(
        "mf_holding_rise_and_promoter",
        "portfolios+promoter",
        "The same next open has to be both a scheme-count rise and a material open-market promoter buy.",
    ),
)


def family_trials(ran: int) -> int:
    """18 already-run evidence trials plus the variants this search actually computed."""
    if ran < 0:
        raise ValueError("ran")
    return PRIOR_EVIDENCE_TRIALS + ran


def is_institution_buy(side: str | None, client_name: str | None) -> bool:
    return str(side or "").strip().lower() == "buy" and institution_buyer(client_name)


def next_session_after(sessions: list[date], day: date) -> date | None:
    """The first session strictly after `day`. The signal session itself is not a fill."""
    for value in sessions:
        if value > day:
            return value
    return None


def last_session_on_or_before(sessions: list[date], day: date) -> date | None:
    found = None
    for value in sessions:
        if value <= day:
            found = value
        else:
            break
    return found


def assumed_disclosure_date(portfolio_day: date) -> date:
    """The 10th of the month after the portfolio date."""
    year = portfolio_day.year + (1 if portfolio_day.month == 12 else 0)
    month = 1 if portfolio_day.month == 12 else portfolio_day.month + 1
    return date(year, month, DISCLOSURE_DAY)


def signal_date(portfolio_day: date, stated: date | None) -> date:
    """A printed disclosure date wins. Otherwise the 10th of the next month."""
    if stated is not None:
        return stated
    return assumed_disclosure_date(portfolio_day)


def previous_month(month_start: date) -> date:
    if month_start.month == 1:
        return date(month_start.year - 1, 12, 1)
    return date(month_start.year, month_start.month - 1, 1)


def holding_rose(previous_schemes: int | None, current_schemes: int | None) -> bool:
    """True only for a rise of at least one scheme against a real previous count.

    `None` means the previous calendar month had no parsed portfolio file at all.
    Zero means the month was published and this ISIN was absent.
    """
    if previous_schemes is None or current_schemes is None:
        return False
    return current_schemes >= previous_schemes + HOLDING_RISE_MIN_SCHEMES


def entry_allowed(day: date | None) -> bool:
    return day is not None and VALIDATION_START <= day <= VALIDATION_END and day < TEST_START
