"""Event-driven defence basket. Dates are cited. Names must already be listed.

The fill is the first session open strictly after the public timestamp.
A hold of N sessions sells the open N sessions later. No gate hurdle is loosened.
The official Nifty India Defence index was launched on 19 January 2022, inside
the untouched window, so this file does not use it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from setu.strategy.candidates import TEST_START
from setu.strategy.lowprice import MIN_MEDIAN_TURNOVER, TURNOVER_LOOKBACK
from setu.timeutil import IST, MARKET_OPEN

# Point-in-time membership is the first EQ print in the NSE bhavcopy, not this list.
UNIVERSE = (
    ("HAL", "Hindustan Aeronautics"),
    ("BEL", "Bharat Electronics"),
    ("BDL", "Bharat Dynamics"),
    ("MAZDOCK", "Mazagon Dock Shipbuilders"),
    ("COCHINSHIP", "Cochin Shipyard"),
    ("GRSE", "Garden Reach Shipbuilders"),
    ("BEML", "BEML"),
    ("DATAPATTNS", "Data Patterns"),
    ("ASTRAMICRO", "Astra Microwave"),
    ("PARAS", "Paras Defence"),
    ("SOLARINDS", "Solar Industries"),
    ("BHARATFORG", "Bharat Forge"),
)

HOLDS = tuple(range(1, 21))


@dataclass(frozen=True)
class PublicEvent:
    id: str
    family: str
    name: str
    public_at: datetime
    source: str
    source_title: str


def _at(day: date, hour: int, minute: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST)


def escalation_events() -> tuple[PublicEvent, ...]:
    """India security events whose public record is dated. Nothing from 2022 onward."""
    return (
        PublicEvent(
            "uri_2016",
            "escalation",
            "Uri attack",
            _at(date(2016, 9, 18), 17, 38),
            "https://pib.gov.in/newsite/PrintRelease.aspx?relid=150881",
            "PIB, Ministry of Defence, Statement by DGMO, 18 September 2016, 17:38 IST",
        ),
        PublicEvent(
            "surgical_strike_2016",
            "escalation",
            "Surgical strikes announced",
            _at(date(2016, 9, 29), 14, 31),
            "https://pib.gov.in/newsite/PrintRelease.aspx?relid=151242",
            "PIB, Ministry of Defence, Press Statement by DGMO, 29 September 2016, 14:31 IST",
        ),
        PublicEvent(
            "doklam_statement_2017",
            "escalation",
            "Doklam, MEA account of the 16 June face-off",
            _at(date(2017, 6, 30), 18, 0),
            "https://www.mea.gov.in/press-releases.htm?dtl/28572/Recent_Developments_in_Doklam_Area",
            "MEA press release, Recent Developments in Doklam Area, 30 June 2017. It dates the PLA road party to 16 June.",
        ),
        PublicEvent(
            "doklam_disengagement_2017",
            "escalation",
            "Doklam disengagement",
            _at(date(2017, 8, 28), 18, 0),
            "https://mea.gov.in/press-releases.htm?dtl/28893/Press_Statement_on_Doklam_disengagement_understanding",
            "MEA press release, Press Statement on Doklam disengagement understanding, 28 August 2017",
        ),
        PublicEvent(
            "pulwama_2019",
            "escalation",
            "Pulwama attack",
            _at(date(2019, 2, 14), 16, 0),
            "https://www.pmindia.gov.in/en/news_updates/pms-statement-on-terror-attack-in-pulwama/",
            "Prime Minister of India, statement on the Pulwama terror attack, 14 February 2019. The attack was that morning.",
        ),
        PublicEvent(
            "balakot_2019",
            "escalation",
            "Balakot strike announced",
            _at(date(2019, 2, 26), 16, 0),
            "https://www.mea.gov.in/Speeches-Statements.htm?dtl/31089/Statement_by_Foreign_Secretary_on_26_February_2019_on_the_Strike_on_JeM_training_camp_at_Balakot",
            "MEA, Statement by the Foreign Secretary, 26 February 2019",
        ),
        PublicEvent(
            "galwan_2020",
            "escalation",
            "Galwan clash made public",
            _at(date(2020, 6, 16), 21, 0),
            "https://www.thehindu.com/news/national/indian-army-says-20-soldiers-killed-in-clash-with-chinese-troops-in-the-galwan-area/article61668218.ece",
            "The Hindu, 16 June 2020, reporting the Army's late-night statement on the clash of the night of 15/16 June. MEA confirmed the 15 June date on 20 June 2020.",
        ),
    )


def budget_events() -> tuple[PublicEvent, ...]:
    """Union Budget speeches, when the defence allocation is read out. Entry is still the next open."""
    source = "https://www.indiabudget.gov.in/previous_union_budget.php"
    rows = (
        ("budget_2016", "Union Budget 2016-17", date(2016, 2, 29), "Budget documents for 2016-17 are listed for 29 February 2016."),
        ("budget_2017", "Union Budget 2017-18", date(2017, 2, 1), "Presented 1 February 2017, the first year of the 1 February date."),
        ("budget_2018", "Union Budget 2018-19", date(2018, 2, 1), "Presented 1 February 2018."),
        ("budget_2019_interim", "Interim Union Budget 2019-20", date(2019, 2, 1), "Interim Budget presented 1 February 2019."),
        ("budget_2019", "Union Budget 2019-20", date(2019, 7, 5), "Full Budget presented 5 July 2019."),
        ("budget_2020", "Union Budget 2020-21", date(2020, 2, 1), "Presented 1 February 2020."),
        ("budget_2021", "Union Budget 2021-22", date(2021, 2, 1), "Presented 1 February 2021."),
    )
    return tuple(
        PublicEvent(identity, "budget", name, _at(day, 11, 0), source, note)
        for identity, name, day, note in rows
    )


def blocked_order_wins() -> dict:
    return {
        "id": "defence_order_wins",
        "status": "blocked",
        "plain": (
            "Not scored. A complete, dated tape of defence order wins was not assembled. "
            "Individual contract announcements were not picked out after the fact."
        ),
    }


def reject_untouched(events: tuple[PublicEvent, ...]) -> None:
    for event in events:
        if event.public_at.date() >= TEST_START:
            raise RuntimeError(f"{event.id} is on or after {TEST_START.isoformat()}")


def first_open_after(sessions: list[date], public_at: datetime) -> date | None:
    """First session open strictly after the public timestamp. The same open is not used if the news is already late."""
    public = public_at.astimezone(IST)
    day = public.date()
    clock = public.timetz().replace(tzinfo=None)
    for session in sessions:
        if session > day:
            return session
        if session == day and clock <= MARKET_OPEN:
            return session
    return None


def liquid_on(frame, day: date) -> bool:
    """Twenty completed sessions through `day`, median turnover at the floor. Later bars are not used."""
    if frame is None or frame.empty or day not in frame.index:
        return False
    hist = frame.loc[:day].tail(TURNOVER_LOOKBACK)
    if len(hist) < TURNOVER_LOOKBACK:
        return False
    if float(hist["turnover"].median()) < MIN_MEDIAN_TURNOVER:
        return False
    row = frame.loc[day]
    prev = float(row["prev_close"])
    close = float(row["close"])
    if prev <= 0:
        return False
    change = abs(close / prev - 1.0)
    span = (float(row["high"]) - float(row["low"])) / prev
    return change <= 0.20 and span <= 0.10


HEADLINE_TERMS = (
    "line of control",
    "line of actual control",
    "surgical strike",
    "border clash",
    "galwan",
    "doklam",
    "pulwama",
    "balakot",
    "cross-border",
    "ceasefire violation",
    "air strike",
    "airstrike",
)


def review_headlines(headlines: list[dict]) -> list[dict]:
    """Flag a headline for a person. This does not create an order."""
    flags = []
    for item in headlines:
        title = str(item.get("title") or "")
        lowered = title.lower()
        hits = [term for term in HEADLINE_TERMS if term in lowered]
        if not hits:
            continue
        flags.append(
            {
                "title": title,
                "url": item.get("url") or "",
                "published": item.get("published") or "",
                "terms": hits,
                "human_review": True,
                "auto_trade": False,
            }
        )
    return flags
