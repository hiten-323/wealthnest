"""Daily paper pilot. Fixture prices are not a market print."""

from datetime import datetime
from zoneinfo import ZoneInfo

from setu.jobs.paper_pilot import open_to_close_pnl, run_paper_pilot
from setu.jobs.scheduler import start_scheduler
from setu.research.enablement import MAX_DRAWDOWN, MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.risk.engine import preservation_limits

IST = ZoneInfo("Asia/Kolkata")


def test_28_october_2026_is_a_session_and_dussehra_is_skipped(tmp_path):
    closed = run_paper_pilot(datetime(2026, 10, 20, 10, 0, tzinfo=IST), fetch=False, root=tmp_path)
    assert closed["decision"] == "SKIPPED"
    assert closed["nse_trading_day"] is False
    assert closed["holiday"] == "Dussehra"
    assert closed["orders"] == []
    assert closed["pnl"] == 0.0
    assert closed["ending_balance"] == 500.0
    opened = run_paper_pilot(
        datetime(2026, 10, 28, 9, 20, tzinfo=IST),
        prior_rows=[_row("AAA", 40.0, session="2026-10-27")],
        fetch=False,
        root=tmp_path,
    )
    assert opened["nse_trading_day"] is True
    assert opened["phase"] == "open"
    assert opened["decision"] == "NO_TRADE"
    assert opened["orders"] == []
    assert opened["live_order_sent"] is False
    assert opened["opening_balance"] == 500.0
    assert opened["pnl"] == 0.0
    assert opened["ending_balance"] == 500.0
    assert opened["prior_session"] == "2026-10-27"
    assert "independent_signals_do_not_agree" in opened["reasons"]
    assert opened["shadow_status"] == "pending_official_close"
    assert opened["agreement"]["several_agree"] is False
    assert opened["agreement"]["gainer_enabled"] == []
    assert opened["agreement"]["premove_enabled"] == []
    assert "gainer pre-move rules" in opened["review"]
    assert "pre-move study" in opened["review"]
    assert "open-gap and early-volume detectors" in opened["review"]
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert MAX_DRAWDOWN == 0.25
    assert preservation_limits().max_daily_loss_pct == 0.01


def test_the_decision_ignores_a_row_dated_on_the_session_itself(tmp_path):
    record = run_paper_pilot(
        datetime(2026, 10, 28, 9, 20, tzinfo=IST),
        prior_rows=[_row("LEAK", 10.0, session="2026-10-28"), _row("PRIOR", 12.0, session="2026-10-27")],
        fetch=False,
        root=tmp_path,
    )
    assert record["prior_names"] == 1
    assert record["decision"] == "NO_TRADE"
    assert record["orders"] == []


def test_a_later_session_compounds_and_the_close_settles_the_shadow(tmp_path):
    ledger_path = tmp_path / "paper_pilot_ledger.json"
    ledger_path.write_text(
        '{"sessions":[{"session":"2026-10-27","phase":"settled","ending_balance":480.5}]}',
        encoding="utf-8",
    )
    moment = datetime(2026, 10, 28, 16, 10, tzinfo=IST)
    today = [_row("RICH", 800.0, turnover=50_000_000, session="2026-10-28", open_=810.0), _row("CHEAP", 20.0, turnover=1_000_000, session="2026-10-28", open_=19.0)]
    first = run_paper_pilot(
        moment,
        prior_rows=[_row("PRIOR", 30.0, session="2026-10-27")],
        today_rows=today,
        fetch=False,
        root=tmp_path,
    )
    assert first["opening_balance"] == 480.5
    assert first["phase"] == "settled"
    assert first["decision"] == "NO_TRADE"
    assert first["pnl"] == 0.0
    assert first["ending_balance"] == 480.5
    assert first["shadow_by_turnover"][0]["symbol"] == "RICH"
    rich = first["shadow_by_turnover"][0]["capitals"]["500"]
    assert rich["outcome"] == "UNAFFORDABLE"
    cheap = next(row for row in first["shadow_affordable_at_500"] if row["symbol"] == "CHEAP")
    paid = cheap["capitals"]["500"]
    assert paid["quantity"] >= 1
    assert paid["pnl"] < (20.0 - 19.0) * paid["quantity"]
    assert paid["costs"] > 0
    again = run_paper_pilot(moment, fetch=False, root=tmp_path)
    assert again["ending_balance"] == 480.5
    assert again["phase"] == "settled"


def test_a_missing_nse_file_does_not_lock_the_session_or_invent_an_nse_close(tmp_path):
    moment = datetime(2026, 10, 28, 16, 10, tzinfo=IST)
    bse = _row("BONLY", 40.0, session="2026-10-28", open_=39.0)
    bse["exchange"] = "BSE"
    nse_missing = {"exchange": "NSE", "url": "https://example.invalid/nse", "status": 404, "error": "http_404", "rows": []}
    bse_file = {"exchange": "BSE", "url": "https://example.invalid/bse", "status": 200, "error": "", "rows": [bse]}
    partial = run_paper_pilot(
        moment,
        prior_rows=[_row("PRIOR", 30.0, session="2026-10-27")],
        today_rows=[bse],
        today_nse=nse_missing,
        today_bse=bse_file,
        fetch=False,
        root=tmp_path,
    )
    assert partial["phase"] == "awaiting_tape"
    assert partial["decision"] == "NO_TRADE"
    assert partial["pnl"] == 0.0
    assert partial["ending_balance"] == 500.0
    assert partial["shadow_status"] == "partial_tape"
    assert partial["shadow_by_turnover"][0]["exchange"] == "BSE"
    assert "nse_close_bhavcopy_unreadable" in partial["data_gaps"]
    nse = _row("NONLY", 50.0, turnover=80_000_000, session="2026-10-28", open_=49.0)
    complete = run_paper_pilot(
        moment,
        today_rows=[nse, bse],
        today_nse={"exchange": "NSE", "url": "https://example.invalid/nse", "status": 200, "error": "", "rows": [nse]},
        today_bse=bse_file,
        fetch=False,
        root=tmp_path,
    )
    assert complete["phase"] == "settled"
    assert complete["decision"] == "NO_TRADE"
    assert complete["pnl"] == 0.0
    assert complete["shadow_by_turnover"][0]["symbol"] == "NONLY"
    assert "nse_close_bhavcopy_unreadable" not in complete["data_gaps"]


def test_open_to_close_charges_the_round_trip_and_does_not_invent_a_print():
    missing = open_to_close_pnl(None, 10.0, 500.0)
    assert missing["outcome"] == "NO_PRINT"
    assert missing["pnl"] is None
    flat = open_to_close_pnl(100.0, 100.0, 500.0)
    assert flat["quantity"] >= 1
    assert flat["pnl"] < 0
    assert 0 < flat["costs"] < 5


def test_an_html_bhavcopy_page_is_fetched_once_more(monkeypatch):
    from datetime import date

    from setu.data.bhavcopy import fetch_udiff_cash

    calls = {"n": 0}

    class Response:
        def __init__(self, content: bytes):
            self.content = content
            self.status_code = 200

    def fake_get(url, headers, timeout, follow_redirects):
        calls["n"] += 1
        if calls["n"] == 1:
            return Response(b"<!DOCTYPE html><html><body>not a bhavcopy</body></html>")
        return Response(b"TckrSymb,ClsPric,OpnPric,FinInstrmTp,TradDt,SctySrs,TtlTrfVal\nABC,10,9,STK,2026-10-28,EQ,1000\n")

    monkeypatch.setattr("setu.data.bhavcopy.httpx.get", fake_get)
    result = fetch_udiff_cash(date(2026, 10, 28), "BSE")
    assert calls["n"] == 2
    assert result["rows"][0]["symbol"] == "ABC"
    assert result["rows"][0]["session"] == "2026-10-28"


def test_the_scheduler_runs_the_pilot_at_the_open_and_after_the_close():
    scheduler = start_scheduler()
    try:
        opened = scheduler.get_job("paper-pilot-open")
        settled = scheduler.get_job("paper-pilot-settle")
        assert opened.func.__name__ == "_paper_pilot_job"
        assert settled.func.__name__ == "_paper_pilot_job"
        assert opened.trigger.fields[5].expressions[0].first == 9
        assert opened.trigger.fields[6].expressions[0].first == 16
        assert settled.trigger.fields[5].expressions[0].first == 16
        assert settled.trigger.fields[6].expressions[0].first == 12
    finally:
        scheduler.shutdown(wait=False)


def _row(symbol, close, turnover=5_000_000, session="2026-10-27", open_=None):
    return {
        "symbol": symbol,
        "exchange": "NSE",
        "series": "EQ",
        "close": close,
        "open": close if open_ is None else open_,
        "turnover_inr": turnover,
        "session": session,
        "stop": None,
    }
