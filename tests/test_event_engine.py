"""Event mappings stay behind the public timestamp. Fixture prices are not a market print."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from setu.research.enablement import MIN_TRADES
from setu.strategy.candidates import TEST_START
from setu.strategy.defence import first_open_after, liquid_on
from setu.strategy.event_engine import (
    BLOCKED,
    assert_catalogue_before_2022,
    mappings,
    review_event_headlines,
    tag_headline,
)
from setu.jobs.event_study import EVENT_PRIOR_TRIALS, _specs, apply_headline_flags

IST = ZoneInfo("Asia/Kolkata")


def test_the_catalogue_is_frozen_before_2022_and_counts_every_mapping():
    assert_catalogue_before_2022()
    items = mappings()
    assert len(items) >= 10
    ids = [item.id for item in items]
    assert len(ids) == len(set(ids))
    assert all(event.public_at.date() < TEST_START for item in items for event in item.events)
    specs = _specs(items)
    assert len(specs) == len(items) * 20 + len({item.category for item in items}) * 20
    assert EVENT_PRIOR_TRIALS == 173
    assert MIN_TRADES == 30
    blocked = {row["id"] for row in BLOCKED}
    assert "monsoon_agri" in blocked
    assert "rupee_it_pharma" in blocked
    assert "auto_sales" in blocked


def test_oil_and_covid_mappings_were_declared_on_both_sides():
    by_id = {item.id: item for item in mappings()}
    assert by_id["oil_up_producers"].symbols == ("ONGC", "OIL")
    assert "ASIANPAINT" in by_id["oil_up_users"].symbols
    assert "IOC" in by_id["oil_up_users"].symbols
    assert by_id["oil_up_users"].side == "hurt"
    assert "LALPATHLAB" in by_id["covid_pharma"].symbols
    assert "INDIGO" in by_id["covid_travel"].symbols
    assert by_id["rbi_rate_cut"].side == "benefit"
    assert "MARUTI" in by_id["rbi_rate_cut"].symbols


def test_a_saturday_shock_waits_for_the_next_open_and_an_unlisted_name_is_out():
    sessions = [date(2019, 9, 13), date(2019, 9, 16), date(2019, 9, 17)]
    public = datetime(2019, 9, 14, 18, 0, tzinfo=IST)
    assert first_open_after(sessions, public) == date(2019, 9, 16)
    assert not liquid_on(None, date(2019, 9, 13))


def test_headlines_tag_a_category_and_only_a_pass_can_arm_a_trade():
    assert "geopolitical" in tag_headline("Troops clash on the Line of Actual Control")
    assert "social" in tag_headline("WHO declares a pandemic and a lockdown follows")
    flags = review_event_headlines([{"title": "RBI cuts the repo rate", "url": "https://example.invalid", "published": "2019-08-07"}])
    assert flags[0]["auto_trade"] is False
    armed = apply_headline_flags(flags, ["domestic"])
    assert armed[0]["auto_trade"] is True
    assert armed[0]["passed_categories"] == ["domestic"]
    blocked = apply_headline_flags(flags, [])
    assert blocked[0]["auto_trade"] is False
    assert blocked[0]["human_review"] is True
