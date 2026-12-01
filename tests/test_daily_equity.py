"""Daily cash-equity screen. Fixture prices are labelled and are not a market print."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from setu.config import Settings
from setu.data.bhavcopy import parse_udiff_cash
from setu.db.session import init_db, make_engine, session_factory
from setu.jobs.daily_equity import load_combination_gate, run_daily_equity, screen_session
from setu.jobs.scheduler import _dormant_mf_book, start_scheduler
from setu.strategy.costs import CostSchedule


def test_udiff_parser_keeps_the_official_close_and_turnover():
    frame = pd.DataFrame(
        [
            {
                "TradDt": "2026-10-26",
                "FinInstrmTp": "STK",
                "TckrSymb": "abc",
                "SctySrs": "EQ",
                "OpnPric": 10,
                "HghPric": 11,
                "LwPric": 9,
                "ClsPric": 10.5,
                "PrvsClsgPric": 10,
                "TtlTradgVol": 100,
                "TtlTrfVal": 1050.0,
            },
            {"TradDt": "2026-10-26", "FinInstrmTp": "OPT", "TckrSymb": "SKIP", "SctySrs": "EQ", "ClsPric": 1, "TtlTrfVal": 1},
        ]
    )
    rows = parse_udiff_cash(frame, "NSE")
    assert len(rows) == 1
    assert rows[0]["symbol"] == "ABC"
    assert rows[0]["close"] == 10.5
    assert rows[0]["turnover_inr"] == 1050.0
    assert rows[0]["session"] == "2026-10-26"


def test_live_filters_record_no_trade_and_a_negative_unchanged_close():
    rows = [
        _row("LIQUID", 40.0, 5_000_000),
        _row("MID", 200.0, 9_000_000),
        _row("RICH", 800.0, 50_000_000),
        _row("WATCH", 30.0, 100_000, series="BE"),
    ]
    screened = screen_session(rows, gate=_failed_gate(), session="2026-10-26")
    assert screened["decision"] == "NO_TRADE"
    assert screened["orders"] == []
    assert screened["live_order_sent"] is False
    assert screened["cash_policy"] == "trading buffer keeps the funded cash for the 09:15 open"
    assert screened["sweep"]["works_for_0915"] is False
    assert screened["sweep"]["booked_gain_per_day_inr"]["500"] == 0.0
    assert screened["sweep"]["booked_gain_per_day_inr"]["25000"] == 0.0
    assert "signal_combination_did_not_clear_gate" in screened["book_reasons"]
    assert "dp_exceeds_daily_loss_limit" in screened["book_reasons"]
    assert "expected_net_edge_not_established" in screened["book_reasons"]
    assert screened["shadow_by_turnover"][0]["symbol"] == "RICH"
    rich = screened["shadow_by_turnover"][0]["capitals"]["500"]
    assert rich["quantity"] == 0
    assert rich["unchanged_close_net"] is None
    cheap = next(item for item in screened["shadow_affordable_at_500"] if item["symbol"] == "LIQUID")
    paid = cheap["capitals"]["500"]
    assert paid["dp"] == 15.93
    assert paid["unchanged_close_net"] < 0
    assert paid["statutory"] > paid["dp"]
    assert "BE" not in {item["symbol"] for item in screened["shadow_by_turnover"]}
    assert screened["counts"]["surveillance_series"] == 1
    shadow_25 = cheap["capitals"]["25000"]
    assert shadow_25["unchanged_close_net"] < 0
    assert shadow_25["order"] is False


def test_a_forced_pass_still_obeys_the_rupee_500_loss_limit():
    forced = _row("CHEAP", 40.0, 5_000_000, stop=39.0)
    flags = {name: True for name in (
        "promoter_or_institution",
        "delivery_spike",
        "trend",
        "quality_value",
        "liquidity",
        "surveillance_clear",
    )}
    screened = screen_session(
        [forced],
        gate={"cleared": True, "records": [], "note": "test gate"},
        schedule=CostSchedule(),
        confirmations=flags,
        expected_gross_inr=100.0,
        session="2026-10-26",
    )
    assert screened["decision"] == "NO_TRADE"
    assert screened["orders"] == []
    assert "dp_exceeds_daily_loss_limit" in screened["book_reasons"]


def test_a_zero_dp_schedule_can_record_a_paper_intent_without_a_live_order(tmp_path):
    settings = _settings(tmp_path)
    flags = {name: True for name in (
        "promoter_or_institution",
        "delivery_spike",
        "trend",
        "quality_value",
        "liquidity",
        "surveillance_clear",
    )}
    moment = datetime(2026, 10, 27, 16, 10, tzinfo=ZoneInfo("Asia/Kolkata"))
    payload = run_daily_equity(
        settings,
        moment,
        rows=[_row("CHEAP", 40.0, 5_000_000, stop=39.0)],
        gate={"cleared": True, "records": [], "note": "test gate"},
        report_dir=tmp_path,
        write_report=False,
        schedule=CostSchedule(dp_charge_inr=0.0),
        confirmations=flags,
        expected_gross_inr=100.0,
    )
    assert payload["decision"] == "TRADE"
    assert payload["orders"][0]["quantity"] == 1
    assert payload["orders"][0]["live_order"] is False
    assert payload["orders"][0]["simulated"] is True
    assert payload["orders"][0]["stop"] == 39.0
    assert payload["orders"][0]["costs"] < 100
    assert payload["orders"][0]["entry"] - payload["orders"][0]["costs"] > 0
    again = run_daily_equity(
        settings,
        moment,
        rows=[_row("CHEAP", 40.0, 5_000_000, stop=39.0)],
        gate={"cleared": True, "records": [], "note": "test gate"},
        report_dir=tmp_path,
        write_report=False,
        schedule=CostSchedule(dp_charge_inr=0.0),
        confirmations=flags,
        expected_gross_inr=100.0,
    )
    assert again["idempotent"] is True
    assert again["decision"] == "TRADE"


def test_stored_combination_did_not_clear_the_gate():
    gate = load_combination_gate()
    assert gate["cleared"] is False
    assert gate["stock_gate_enabled"] == []
    by_id = {row["id"]: row for row in gate["records"]}
    assert by_id["confluence_min_4"]["passed"] is False
    assert by_id["confluence_min_4"]["profit_factor"] < 1.3
    assert by_id["confluence_min_6"]["trades"] == 0


def test_scheduler_keeps_the_fund_switch_dormant():
    dormant = _dormant_mf_book()
    assert dormant["orders"] == []
    assert dormant["active"] is False
    scheduler = start_scheduler()
    try:
        equity = scheduler.get_job("equity-paper-session")
        fund = scheduler.get_job("mf-paper-session")
        assert equity is not None and fund is not None
        assert equity.func.__name__ == "run_daily_equity"
        assert fund.func.__name__ == "_dormant_mf_book"
    finally:
        scheduler.shutdown(wait=False)


def test_equity_page_states_no_trade_when_a_report_exists(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from setu.monitoring.app import create_app

    report = {
        "session": "2026-10-26",
        "decision": "NO_TRADE",
        "orders": [],
        "live_order_sent": False,
        "book_reasons": ["dp_exceeds_daily_loss_limit"],
        "names_in_file": 2,
        "nse": {"rows": 1},
        "bse": {"rows": 1},
        "shadow_by_turnover": [
            {
                "rank": 1,
                "symbol": "ABC",
                "exchange": "NSE",
                "close": 40.0,
                "capitals": {"500": {"unchanged_close_net": -16.0}, "25000": {"unchanged_close_net": -16.2}},
            }
        ],
    }
    monkeypatch.setattr("setu.monitoring.app.latest_summary", lambda: report)
    settings = _settings(tmp_path).model_copy(
        update={"dashboard_username": "operator", "dashboard_password": "desk-password"}
    )
    client = TestClient(create_app(settings))
    page = client.get("/equity", auth=("operator", "desk-password"))
    assert page.status_code == 200
    assert "NO_TRADE" in page.text
    assert "ABC" in page.text
    assert "not an order" in page.text


def _row(symbol, close, turnover, series="EQ", stop=None):
    return {
        "symbol": symbol,
        "exchange": "NSE",
        "series": series,
        "close": close,
        "turnover_inr": turnover,
        "session": "2026-10-26",
        "stop": stop,
    }


def _failed_gate():
    return {
        "cleared": False,
        "records": [
            {"id": "confluence_min_4", "passed": False, "profit_factor": 0.53, "win_rate": 0.38, "trades": 403, "avg_trade_pnl": -547.0}
        ],
        "note": "Stored combination failed.",
    }


def _settings(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path}/equity.db")
    init_db(engine)
    return Settings(
        database_url=f"sqlite:///{tmp_path}/equity.db",
        trading_mode="paper",
        live_trading_enabled=False,
        ai_provider="disabled",
        starting_equity=500,
    )
