"""Overnight sweep rules. Fixture NAVs are labelled and are not a market print."""

import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from setu.jobs.cash_sweep import (
    SCHEME_CODE,
    availability,
    build_observed,
    instant_cap,
    instant_redemption,
    liquid_exit_load,
    measure_points,
    plan_account,
    purchase_nav_rule,
    sweep_report,
)
from setu.research.enablement import load_enabled_candidates

IST = ZoneInfo("Asia/Kolkata")


def test_a_post_close_sweep_is_after_the_cutoff_and_misses_the_next_open():
    clock = datetime(2026, 10, 26, 16, 10, tzinfo=IST)
    rule = purchase_nav_rule(clock)
    assert rule["cutoff"] == "13:30"
    assert rule["after_cutoff"] is True
    assert "preceding the next business day" in rule["applicable_nav"]
    opened = availability(clock)
    assert opened["next_open"] == "2026-10-27"
    assert opened["earliest_bank_credit"] == "2026-10-28"
    assert opened["bank_credit_is_the_next_open"] is False
    assert opened["works_for_0915"] is False


def test_money_at_the_cutoff_still_takes_the_previous_day_nav():
    at_cutoff = datetime(2026, 10, 26, 13, 30, tzinfo=IST)
    after = datetime(2026, 10, 26, 13, 31, tzinfo=IST)
    assert purchase_nav_rule(at_cutoff)["after_cutoff"] is False
    assert purchase_nav_rule(after)["after_cutoff"] is True
    before_change = datetime(2019, 10, 19, 13, 45, tzinfo=IST)
    assert purchase_nav_rule(before_change)["cutoff"] == "14:00"
    assert purchase_nav_rule(before_change)["after_cutoff"] is False


def test_friday_close_is_not_back_on_monday_morning():
    friday = datetime(2026, 10, 23, 16, 10, tzinfo=IST)
    opened = availability(friday)
    assert opened["next_open"] == "2026-10-26"
    assert opened["earliest_bank_credit"] == "2026-10-27"
    assert opened["works_for_0915"] is False


def test_instant_redemption_cap_and_the_rupee_500_minimum():
    assert instant_cap(500) == 450
    assert instant_cap(25_000) == 22_500
    assert instant_cap(100_000) == 50_000
    small = instant_redemption(500, amc_offers=True, minimum_inr=1_000)
    assert small["eligible_inr"] == 0.0
    assert small["credits_broker_at_0915"] is False
    shadow = instant_redemption(25_000, amc_offers=True, minimum_inr=1_000)
    assert shadow["eligible_inr"] == 22_500
    capped = instant_redemption(100_000, amc_offers=True, minimum_inr=1_000)
    assert capped["eligible_inr"] == 50_000
    hdfc = instant_redemption(25_000, amc_offers=False, minimum_inr=1_000)
    assert hdfc["eligible_inr"] == 0.0


def test_the_funded_book_sweeps_nothing_and_books_zero():
    plan = plan_account(500, 500, datetime(2026, 10, 26, 16, 10, tzinfo=IST))
    assert plan["variant"] == "trading_buffer"
    assert plan["swept_inr"] == 0.0
    assert plan["booked_gain_per_day_inr"] == 0.0
    assert plan["works_for_0915"] is False
    assert plan["live_order"] is False
    assert plan["scheme_code"] == SCHEME_CODE
    assert plan["instant_on_this_scheme"]["eligible_inr"] == 0.0
    report = sweep_report(500, 25_000, datetime(2026, 10, 26, 16, 10, tzinfo=IST))
    assert report["booked_gain_per_day_inr"] == {"500": 0.0, "25000": 0.0}
    assert report["accounts"]["25000"]["swept_inr"] == 0.0
    assert report["observed"]["applied_to_paper_pnl"] is False


def test_surplus_below_the_minimum_application_is_not_swept():
    plan = plan_account(550, 500, datetime(2026, 10, 26, 16, 10, tzinfo=IST))
    assert plan["surplus_inr"] == 50.0
    assert plan["swept_inr"] == 0.0
    assert plan["booked_gain_inr"] == 0.0


def test_liquid_load_is_seven_basis_points_of_a_basis_point_on_day_one():
    assert liquid_exit_load(date(2026, 10, 26), 1) == 0.000070
    assert liquid_exit_load(date(2026, 10, 23), 3) == 0.000060
    assert liquid_exit_load(date(2026, 10, 19), 7) == 0.0
    assert liquid_exit_load(date(2019, 10, 19), 1) == 0.0


def test_a_weekend_gap_uses_the_published_dates_only():
    friday = date(2026, 10, 23)
    monday = date(2026, 10, 26)
    points = [(friday, 1000.0), (monday, 1001.0)]
    measured = measure_points(points, 500, "overnight")
    assert measured["status"] == "measured"
    assert measured["intervals"] == 1
    assert measured["calendar_days"] == 3
    assert measured["excluded"] == []
    assert measured["last_interval"]["stamp_inr"] == 0.025
    assert measured["last_interval"]["exit_load_inr"] == 0.0
    assert measured["gain_inr"] == (499.975 / 1000.0) * 1001.0 - 500.0
    liquid = measure_points(points, 500, "liquid")
    gross = (499.975 / 1000.0) * 1001.0
    assert liquid["last_interval"]["exit_load_rate"] == 0.000060
    assert liquid["gain_inr"] == gross * (1.0 - 0.000060) - 500.0


def test_a_one_day_liquid_hold_charges_the_graded_load_and_overnight_does_not():
    points = [(date(2026, 10, 25), 1000.0), (date(2026, 10, 26), 1000.2)]
    overnight = measure_points(points, 500, "overnight")
    liquid = measure_points(points, 500, "liquid")
    assert overnight["last_interval"]["exit_load_rate"] == 0.0
    assert liquid["last_interval"]["exit_load_rate"] == 0.000070
    assert liquid["gain_inr"] < overnight["gain_inr"]


def test_stamp_duty_starts_on_1_july_2020():
    early = measure_points([(date(2016, 1, 4), 1000.0), (date(2016, 1, 5), 1000.1)], 500, "overnight")
    assert early["last_interval"]["stamp_inr"] == 0.0
    later = measure_points([(date(2020, 7, 1), 1000.0), (date(2020, 7, 2), 1000.1)], 500, "overnight")
    assert later["last_interval"]["stamp_inr"] == 0.025


def test_a_missing_or_jumped_nav_is_not_invented():
    empty = measure_points([], 500, "overnight")
    assert empty["status"] == "blocked"
    assert empty["gain_per_day_inr"] is None
    jumped = measure_points([(date(2016, 1, 4), 100.0), (date(2016, 1, 5), 10_000.0)], 500, "overnight")
    assert jumped["status"] == "blocked"
    assert jumped["excluded"][0]["ratio"] == 100.0
    assert jumped["gain_inr"] is None
    observed = build_observed([], [], window_start=date(2016, 1, 1), window_end=date(2021, 12, 31), session=date(2026, 10, 26))
    assert observed["status"] == "blocked"
    assert observed["applied_to_paper_pnl"] is False
    assert observed["backtest_per_day_inr"]["500"] is None
    assert observed["hurdles_applied"] is False
    assert observed["gate_files_written"] is False
    assert observed["paper_enabled"] is False
    assert load_enabled_candidates() == set()


def test_stored_amfi_measurement_recomputes_and_stays_off_the_book():
    path = Path(__file__).resolve().parents[1] / "artifacts" / "cash_sweep.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["works_for_0915"] is False
    assert payload["variant"] == "trading_buffer"
    assert payload["booked_gain_per_day_inr"] == {"500": 0.0, "25000": 0.0}
    observed = payload["observed"]
    assert observed["label"] == "NOT_APPLIED"
    assert observed["applied_to_paper_pnl"] is False
    assert observed["hurdles_applied"] is False
    assert observed["gate_files_written"] is False
    assert observed["paper_enabled"] is False
    assert observed["scheme"]["code"] == SCHEME_CODE
    assert "amfiindia.com" in observed["source"]
    points = [(date.fromisoformat(row["day"]), float(row["nav"])) for row in payload["navs"]["119110"]]
    window = [(day, nav) for day, nav in points if date(2016, 1, 1) <= day <= date(2021, 12, 31)]
    measured = measure_points(window, 500, "overnight")
    assert round(measured["gain_per_day_inr"], 6) == observed["backtest_per_day_inr"]["500"]
    measured_shadow = measure_points(window, 25_000, "overnight")
    assert round(measured_shadow["gain_per_day_inr"], 6) == observed["backtest_per_day_inr"]["25000"]
    by_day = {row["day"]: row["nav"] for row in payload["navs"]["119110"]}
    assert by_day["2026-10-26"] == "4110.3371"
    assert by_day["2026-10-25"] == "4109.697"
    paper = observed["daily_paper"]["500"]
    assert paper["to"] == "2026-10-26"
    assert paper["applied_to_paper_pnl"] is False
    assert paper["gain_per_day_inr"] > 0
    assert load_enabled_candidates() == set()
