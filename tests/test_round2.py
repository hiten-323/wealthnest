from datetime import date

import pandas as pd

from setu.backtest.allocator import run_allocation_book
from setu.data.etf_repair import repair_with_official, suspicious_days
from setu.data.corporate_actions import parse_purpose
from setu.data.legacy_results import parse_legacy_results
from setu.events.promoter import is_promoter_or_insider_buy
from setu.strategy.candidates import trials
from setu.strategy.new_ideas import NEW_IDEAS, idea_trials


def test_original_trial_count_stays_seven_and_the_new_budget_is_nine():
    assert trials() == 7
    assert idea_trials() == 9
    assert [idea.id for idea in NEW_IDEAS] == [
        "sector_rotation_rs",
        "nifty_trend_timing",
        "dual_momentum",
        "pullback_mean_reversion",
        "high_52w_breakout",
        "quality_momentum_monthly",
        "results_gap_continuation",
        "promoter_buying",
        "etf_small_capital",
    ]


def test_abbreviated_nse_split_and_bonus_text():
    assert parse_purpose("Fv Splt Frm Rs 10 To Re 1") == 10
    assert parse_purpose("Div-Rs.5.50 Pr Sh/Bon 5:1purpose Revised") == 6
    assert parse_purpose("Bonus 1:1 / Face Value Split From Rs 10/- Per Share To Rs 2/- Per Share") == 10
    assert parse_purpose("Scheme Of Arrangement - Bonus Debentures 1:1") is None
    assert parse_purpose("Bonus 1 Dvr : 10 Eq Share") is None
    assert parse_purpose("Rights 1:2 @ Premium Rs.41/- Per Share") is None


def test_legacy_results_html_reads_lakhs():
    html = """
    <table>
    <tr><td>Amount(Rs. in lakhs)</td></tr>
    <tr><td>Net Sales/Income from Operations</td><td>315610.00</td></tr>
    <tr><td>Net Profit (+) / Loss (-) for the period</td><td>51118.00</td></tr>
    <tr><td>Basic EPS after Extraordinary items (in Rs.)</td><td>2.32</td></tr>
    <tr><td>Period Ended</td><td>31-Dec-2006</td></tr>
    </table>
    """
    parsed = parse_legacy_results(html)
    assert parsed["revenue"] == 31_561_000_000
    assert parsed["net_profit"] == 5_111_800_000
    assert parsed["eps"] == 2.32
    assert parsed["period_ended"] == date(2006, 12, 31)
    singular = """
    <table>
    <tr><td>Amount(Rs. in lakhs)</td></tr>
    <tr><td>Net Sales/Income from Operation</td><td>100.00</td></tr>
    <tr><td>Net Profit (+) / Loss (-) for the period</td><td>10.00</td></tr>
    </table>
    """
    assert parse_legacy_results(singular)["revenue"] == 10_000_000


def test_promoter_buy_rejects_trading_window_and_ambiguous_sale():
    assert is_promoter_or_insider_buy(
        "Disclosure under SEBI Takeover Regulations",
        "The acquirer has acquired 1000 equity shares under Regulation 10(6).",
    )
    assert not is_promoter_or_insider_buy(
        "Trading Window",
        "The trading window for purchase or sale by designated persons is closed.",
    )
    assert not is_promoter_or_insider_buy(
        "Disclosure",
        "The promoter acquired shares and then sold shares in the same week.",
    )


def test_bhavcopy_replaces_only_a_bar_that_is_off_the_surrounding_scale():
    index = [date(2019, 12, day) for day in range(10, 24) if day not in (14, 15, 21, 22)]
    close = [100.0] * len(index)
    bad = index.index(date(2019, 12, 19))
    close[bad] = 10.0
    frame = pd.DataFrame({"open": close, "high": close, "low": close, "close": close}, index=index)
    assert date(2019, 12, 19) in suspicious_days(frame)
    repaired, notes = repair_with_official(frame, {date(2019, 12, 19): {"open": 101.0, "high": 102.0, "low": 99.0, "close": 100.5}})
    assert float(repaired.loc[date(2019, 12, 19), "close"]) == 100.5
    assert notes[0]["replaced"] is True
    left, skipped = repair_with_official(frame, {date(2019, 12, 19): {"open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0}})
    assert float(left.loc[date(2019, 12, 19), "close"]) == 10.0
    assert skipped[0]["replaced"] is False


def test_allocator_sells_only_when_the_target_changes():
    index = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 6)]
    frame = pd.DataFrame(
        {"open": [100.0, 100.0, 110.0], "high": [100.0, 110.0, 110.0], "low": [100.0, 100.0, 110.0], "close": [100.0, 110.0, 110.0], "volume": [1000, 1000, 1000]},
        index=index,
    )
    targets = {
        date(2020, 1, 2): ["AAA"],
        date(2020, 1, 3): ["AAA"],
        date(2020, 1, 6): [],
    }
    run = run_allocation_book(
        {"AAA": frame},
        frame,
        targets,
        None,
        None,
        date(2020, 1, 2),
        date(2020, 1, 6),
        1_000.0,
        strategy_id="synthetic",
    )
    assert run.metrics["trades"] == 1
    assert run.metrics["costs"] > 0
    assert run.equity.index.max() == date(2020, 1, 6)


def test_constant_target_is_not_sold_when_residual_cash_cannot_buy_another_unit():
    index = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 6), date(2020, 1, 7), date(2020, 1, 8)]
    frame = pd.DataFrame(
        {
            "open": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0],
            "high": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0],
            "low": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0],
            "close": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0],
            "volume": [1000, 1000, 1000, 1000, 1000],
        },
        index=index,
    )
    targets = {day: ["LIQ"] for day in index}
    run = run_allocation_book(
        {"LIQ": frame},
        frame,
        targets,
        None,
        None,
        index[0],
        index[-1],
        1_500.0,
        strategy_id="constant",
    )
    assert run.metrics["trades"] == 0
    assert run.metrics["open_symbol"] == "LIQ"
    assert run.metrics["open_qty"] == 1
    assert run.metrics["ending_equity"] > 0
    assert min(run.equity) >= 0


def test_missing_bar_does_not_sell_a_held_target():
    held_index = [date(2020, 1, 2), date(2020, 1, 6)]
    bench_index = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 6)]
    held = pd.DataFrame(
        {"open": [100.0, 100.0], "high": [100.0, 100.0], "low": [100.0, 100.0], "close": [100.0, 100.0], "volume": [1000, 1000]},
        index=held_index,
    )
    bench = pd.DataFrame(
        {"open": [100.0, 100.0, 100.0], "high": [100.0, 100.0, 100.0], "low": [100.0, 100.0, 100.0], "close": [100.0, 100.0, 100.0], "volume": [1, 1, 1]},
        index=bench_index,
    )
    targets = {day: ["AAA"] for day in bench_index}
    run = run_allocation_book({"AAA": held}, bench, targets, None, None, bench_index[0], bench_index[-1], 1_000.0, strategy_id="gap")
    assert run.metrics["trades"] == 0
    assert run.metrics["open_symbol"] == "AAA"
    assert run.metrics["open_qty"] >= 1
    assert run.skips.get("carried_missing_bar", 0) >= 1
    assert float(run.equity.loc[date(2020, 1, 3)]) > 500
