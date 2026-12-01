"""Event catalogue and stock mappings. Written down before the returns were read.

A mapping is a hypothesis: after this public timestamp, these already-listed
names are the ones the book is allowed to buy. The other side of the same
event is a separate mapping, also scored, because a long-only book cannot
short the names that are supposed to be hurt.

Nothing in here is dated on or after 2022-01-01.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from setu.strategy.defence import PublicEvent, escalation_events, budget_events, _at
from setu.strategy.candidates import TEST_START

DEFENCE = ("HAL", "BEL", "BDL", "MAZDOCK", "COCHINSHIP", "GRSE", "BEML", "ASTRAMICRO", "PARAS", "SOLARINDS", "BHARATFORG", "DATAPATTNS")
OIL_PRODUCERS = ("ONGC", "OIL")
OIL_USERS = ("ASIANPAINT", "INDIGO", "SPICEJET", "BPCL", "HINDPETRO", "IOC")
PHARMA_DIAG = ("SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB", "LALPATHLAB", "METROPOLIS")
TRAVEL = ("INDIGO", "SPICEJET", "INDHOTEL", "PVR")
RATE_BENEFIT = ("HDFCBANK", "ICICIBANK", "SBIN", "MARUTI", "TATAMOTORS", "DLF", "GODREJPROP")
BANKS = ("HDFCBANK", "ICICIBANK", "SBIN")
DISCRETIONARY = ("TITAN", "JUBLFOOD")
FMCG = ("HINDUNILVR", "ITC", "NESTLEIND")
STEEL = ("TATASTEEL", "JSWSTEEL", "HINDALCO")
ELECTION = ("LT", "HDFCBANK", "ICICIBANK", "SBIN")
IT_EXPORTERS = ("TCS", "INFY", "WIPRO", "HCLTECH")
PHARMA_EXPORTERS = ("SUNPHARMA", "DRREDDY", "CIPLA")
AGRI = ("M&M", "ESCORTS", "HINDUNILVR", "ITC")


@dataclass(frozen=True)
class Mapping:
    id: str
    category: str
    side: str
    description: str
    symbols: tuple[str, ...]
    events: tuple[PublicEvent, ...]


def _extra_events() -> tuple[PublicEvent, ...]:
    return (
        PublicEvent(
            "abqaiq_2019",
            "oil_up",
            "Abqaiq and Khurais attacked",
            _at(date(2019, 9, 14), 18, 0),
            "https://www.reuters.com/article/world/attacks-on-saudi-oil-facilities-knock-out-half-the-kingdoms-supply-idUSKCN1VZ01Q/",
            "Reuters, 14 September 2019. The strikes were pre-dawn in Saudi Arabia, a Saturday in India.",
        ),
        PublicEvent(
            "soleimani_2020",
            "oil_up",
            "Soleimani strike",
            _at(date(2020, 1, 3), 3, 30),
            "https://library.stratfor.com/article/soleimani-crisis-oil-price-spike-market-resilience-opec-iran-crisis",
            "The US strike was 3 January 2020, about 01:00 in Iraq, before the Indian open.",
        ),
        PublicEvent(
            "opec_collapse_2020",
            "oil_down",
            "OPEC+ talks collapse",
            _at(date(2020, 3, 6), 18, 0),
            "https://www.reuters.com/article/us-opec-meeting/opecs-pact-with-russia-falls-apart-sending-oil-into-tailspin-idUSKBN20T0Y2/",
            "Reuters, 6 March 2020. Moscow refused deeper cuts and OPEC removed its limits.",
        ),
        PublicEvent(
            "rbi_2016_10_04",
            "rate_cut",
            "RBI repo cut 25 bps to 6.25%",
            _at(date(2016, 10, 4), 12, 0),
            "https://rbi.org.in/Scripts/AnnualReportPublications.aspx?Id=1212",
            "RBI Annual Report chronology, July 2016 to June 2017: 4 October, repo cut 25 bps to 6.25%.",
        ),
        PublicEvent(
            "rbi_2019_08_07",
            "rate_cut",
            "RBI repo cut 35 bps to 5.40%",
            _at(date(2019, 8, 7), 12, 0),
            "https://www.rbi.org.in/scripts/AnnualReportPublications.aspx?Id=1297",
            "RBI Annual Report chronology: 7 August 2019, repo cut 35 bps to 5.40%.",
        ),
        PublicEvent(
            "rbi_2019_10_04",
            "rate_cut",
            "RBI repo cut 25 bps to 5.15%",
            _at(date(2019, 10, 4), 12, 0),
            "https://www.rbi.org.in/scripts/AnnualReportPublications.aspx?Id=1297",
            "RBI Annual Report chronology: 4 October 2019, repo cut 25 bps to 5.15%.",
        ),
        PublicEvent(
            "rbi_2020_03_27",
            "rate_cut",
            "RBI repo cut 75 bps to 4.40%",
            _at(date(2020, 3, 27), 12, 0),
            "https://www.rbi.org.in/scripts/AnnualReportPublications.aspx?Id=1297",
            "RBI Annual Report chronology: 27 March 2020, repo cut 75 bps to 4.40%.",
        ),
        PublicEvent(
            "rbi_2020_05_22",
            "rate_cut",
            "RBI repo cut 40 bps to 4.00%",
            _at(date(2020, 5, 22), 12, 0),
            "https://www.rbi.org.in/scripts/AnnualReportPublications.aspx?Id=1297",
            "RBI Annual Report chronology: 22 May 2020, repo cut 40 bps to 4.00%.",
        ),
        PublicEvent(
            "rbi_2019_06_06",
            "rate_cut",
            "RBI repo cut 25 bps to 5.75%",
            _at(date(2019, 6, 6), 12, 0),
            "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=47225",
            "RBI press release: repo cut 25 bps to 5.75% with immediate effect. Dated 6 June 2019.",
        ),
        PublicEvent(
            "who_pandemic_2020",
            "covid",
            "WHO pandemic declaration",
            _at(date(2020, 3, 11), 18, 0),
            "https://www.who.int/director-general/speeches/detail/who-director-general-s-opening-remarks-at-the-media-briefing-on-covid-19---11-march-2020",
            "WHO Director-General, media briefing, 11 March 2020.",
        ),
        PublicEvent(
            "india_lockdown_2020",
            "covid",
            "India national lockdown announced",
            _at(date(2020, 3, 24), 20, 0),
            "https://www.pmindia.gov.in/en/news_updates/pm-addresses-nation-on-combating-covid-19-3/",
            "Prime Minister's address, 24 March 2020, 8 pm IST.",
        ),
        PublicEvent(
            "demonetisation_2016",
            "demonetisation",
            "Specified bank notes withdrawn",
            _at(date(2016, 11, 8), 20, 0),
            "https://www.pib.gov.in/newsite/PrintRelease.aspx?relid=153404",
            "PIB text of the Prime Minister's address, 8 November 2016. Notes ceased to be legal tender at midnight.",
        ),
        PublicEvent(
            "gst_2017",
            "gst",
            "GST comes into force",
            _at(date(2017, 7, 1), 0, 1),
            "https://www.cbic.gov.in/",
            "GST implemented from 1 July 2017. That date was a Saturday, so the next Indian cash open is the following session.",
        ),
        PublicEvent(
            "election_2019",
            "election",
            "2019 general election counting",
            _at(date(2019, 5, 23), 18, 0),
            "https://www.eci.gov.in/EBooks/Leap_of_faith_Second_Edition/files/basic-html/page170.html",
            "Election Commission of India: counting of votes took place on 23 May 2019. Results were not known at the open.",
        ),
        PublicEvent(
            "fed_cut_2020_03_03",
            "fed_cut",
            "Fed cuts 50 bps",
            _at(date(2020, 3, 3), 20, 30),
            "https://www.federalreserve.gov/newsevents/pressreleases/monetary20200303a.htm",
            "Federal Reserve press release, 3 March 2020. The announcement was after the Indian close.",
        ),
        PublicEvent(
            "fed_cut_2020_03_15",
            "fed_cut",
            "Fed cuts to 0-0.25%",
            _at(date(2020, 3, 15), 21, 0),
            "https://www.federalreserve.gov/newsevents/pressreleases/monetary20200315a.htm",
            "Federal Reserve press release, 15 March 2020, a Sunday in the US and in India.",
        ),
        PublicEvent(
            "us_steel_tariff_2018",
            "us_tariff",
            "US steel tariff proclamation",
            _at(date(2018, 3, 8), 20, 0),
            "https://trumpwhitehouse.archives.gov/presidential-actions/presidential-proclamation-adjusting-imports-steel-united-states/",
            "Presidential Proclamation 9705, 8 March 2018, adjusting imports of steel into the United States.",
        ),
    )


def _by_family(family: str) -> tuple[PublicEvent, ...]:
    pool = escalation_events() + budget_events() + _extra_events()
    return tuple(event for event in pool if event.family == family)


def mappings() -> tuple[Mapping, ...]:
    """Benefit and hurt lists. Hurt lists are bought, not shorted, and counted as their own trials."""
    return (
        Mapping("geo_defence", "geopolitical", "benefit", "Border escalations, long the pre-declared defence and defence-supply names.", DEFENCE, _by_family("escalation")),
        Mapping("oil_up_producers", "geopolitical", "benefit", "Oil-supply shocks, long ONGC and Oil India.", OIL_PRODUCERS, _by_family("oil_up")),
        Mapping("oil_up_users", "geopolitical", "hurt", "Same oil shocks, long paints, airlines and OMCs. This is the hurt list, bought because the book cannot short.", OIL_USERS, _by_family("oil_up")),
        Mapping("oil_down_users", "global", "benefit", "Oil-pact collapse, long paints, airlines and OMCs.", OIL_USERS, _by_family("oil_down")),
        Mapping("oil_down_producers", "global", "hurt", "Same oil collapse, long ONGC and Oil India.", OIL_PRODUCERS, _by_family("oil_down")),
        Mapping("rbi_rate_cut", "domestic", "benefit", "RBI repo cuts, long banks, autos and realty.", RATE_BENEFIT, _by_family("rate_cut")),
        Mapping("budget_defence", "domestic", "benefit", "Union Budget speeches, long the defence names.", DEFENCE, _by_family("budget")),
        Mapping("gst_fmcg", "domestic", "benefit", "GST start, long the large FMCG names.", FMCG, _by_family("gst")),
        Mapping("demonetisation_banks", "domestic", "benefit", "8 November 2016 address, long the large banks. Hypothesis fixed before the run.", BANKS, _by_family("demonetisation")),
        Mapping("demonetisation_discretionary", "domestic", "hurt", "Same address, long Titan and Jubilant FoodWorks.", DISCRETIONARY, _by_family("demonetisation")),
        Mapping("covid_pharma", "social", "benefit", "WHO pandemic call and the India lockdown, long pharma and diagnostics.", PHARMA_DIAG, _by_family("covid")),
        Mapping("covid_travel", "social", "hurt", "Same COVID dates, long airlines, hotels and cinemas.", TRAVEL, _by_family("covid")),
        Mapping("fed_cut_banks", "global", "benefit", "Fed emergency cuts, long the large Indian banks.", BANKS, _by_family("fed_cut")),
        Mapping("us_tariff_steel", "global", "hurt", "US steel proclamation, long Tata Steel, JSW and Hindalco.", STEEL, _by_family("us_tariff")),
        Mapping("election_2019", "political", "benefit", "2019 counting day, long L&T and the large banks. Results were not known at the open.", ELECTION, _by_family("election")),
    )


def category_ids() -> tuple[str, ...]:
    return tuple(dict.fromkeys(item.category for item in mappings()))


def assert_catalogue_before_2022() -> None:
    for mapping in mappings():
        for event in mapping.events:
            if event.public_at.date() >= TEST_START:
                raise RuntimeError(f"{event.id} is on or after {TEST_START.isoformat()}")


BLOCKED = (
    {
        "id": "rupee_it_pharma",
        "category": "global",
        "plain": "Not scored. No single public timestamp for a rupee break was fixed in advance. The rupee's own price was not used as the event.",
    },
    {
        "id": "china_slowdown",
        "category": "global",
        "plain": "Not scored. No one dated China-slowdown announcement was pinned before the run.",
    },
    {
        "id": "monsoon_agri",
        "category": "industrial",
        "plain": "Not scored. IMD long-range forecast wording was not assembled year by year, so a 'good monsoon' flag was not inferred.",
    },
    {
        "id": "auto_sales",
        "category": "industrial",
        "plain": "Not scored. SIAM release clocks were not assembled. Monthly sales dates were not guessed.",
    },
    {
        "id": "sector_strikes",
        "category": "industrial",
        "plain": "Not scored. No dated strike list was assembled.",
    },
    {
        "id": "heatwave",
        "category": "social",
        "plain": "Not scored. No IMD heatwave declaration list was assembled.",
    },
    {
        "id": "pli_schemes",
        "category": "domestic",
        "plain": "Not scored. Cabinet dates for each PLI scheme were not assembled.",
    },
    {
        "id": "export_bans",
        "category": "domestic",
        "plain": "Not scored. Gazette clocks for export bans were not assembled.",
    },
    {
        "id": "fed_hikes",
        "category": "global",
        "plain": "Not scored. The 2016-2018 hike calendar was not entered. The two 2020 cuts are the Fed events that were.",
    },
    {
        "id": "berger_paint",
        "category": "global",
        "plain": "Berger Paints was not in the EQ panel under BERGERPAINT. Asian Paints is the paint name that was.",
    },
)


CATEGORY_TAGS = {
    "geopolitical": ("line of control", "line of actual control", "surgical strike", "border clash", "galwan", "doklam", "pulwama", "balakot", "cross-border", "abqaiq", "missile strike"),
    "global": ("opec", "crude oil", "brent", "federal reserve", "fed cuts", "tariff", "rupee hits"),
    "domestic": ("repo rate", "rbi cuts", "union budget", "demonetisation", "gst council"),
    "social": ("pandemic", "lockdown", "covid", "coronavirus", "heatwave"),
    "political": ("election results", "counting of votes", "vote counting"),
    "industrial": ("monsoon forecast", "auto sales", "siam"),
}


def tag_headline(title: str) -> list[str]:
    lowered = title.lower()
    return [category for category, terms in CATEGORY_TAGS.items() if any(term in lowered for term in terms)]


def review_event_headlines(headlines: list[dict]) -> list[dict]:
    flags = []
    for item in headlines:
        title = str(item.get("title") or "")
        categories = tag_headline(title)
        if not categories:
            continue
        flags.append(
            {
                "title": title,
                "url": item.get("url") or "",
                "published": item.get("published") or "",
                "categories": categories,
                "human_review": True,
                "auto_trade": False,
            }
        )
    return flags
