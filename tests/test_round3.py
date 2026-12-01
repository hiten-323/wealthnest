from datetime import date

import pandas as pd

from setu.backtest.funds import run_mutual_fund
from setu.backtest.sleeves import LIQUID, run_sleeve_book
from setu.data.insider import parse_insider_xbrl, share_count_in_text
from setu.events.insider_screen import market_cap, qualifies
from setu.strategy.candidates import trials
from setu.strategy.new_ideas import idea_trials
from setu.strategy.round3 import ROUND3_IDEAS, round3_trials


def test_round3_budget_is_three_and_does_not_join_the_earlier_budgets():
    assert trials() == 7
    assert idea_trials() == 9
    assert round3_trials() == 3
    assert [idea.id for idea in ROUND3_IDEAS] == [
        "promoter_open_market",
        "dual_momentum_tri",
        "dual_momentum_broad",
    ]


def test_open_market_materiality_is_one_tenth_of_one_percent():
    cap = market_cap(10.0, 103.0, 1.03)
    assert cap == 100000.0
    assert qualifies("Promoters", "Market Purchase", "Buy", "Equity Shares", 100.0, cap)
    assert not qualifies("Promoters", "Market Purchase", "Buy", "Equity Shares", 99.99, cap)
    assert not qualifies("Employees/Designated Employees", "Market Purchase", "Buy", "Equity Shares", 100.0, cap)
    assert not qualifies("Promoters", "Off Market", "Buy", "Equity Shares", 100.0, cap)
    assert not qualifies("Promoters", "Market Purchase", "Sell", "Equity Shares", 100.0, cap)
    assert not qualifies("Promoters", "Open Market", "Acquisition", "Convertible Warrants", 100.0, cap)
    assert qualifies("promoters", "Open Market", "Acquisition", "Equity shares", 100.0, cap)
    assert market_cap(10.0, 100.0, 0.0) is None


def test_xbrl_transaction_blocks_keep_their_own_mode_and_value():
    xml = """<?xml version="1.0"?>
    <xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:in-capmkt="https://example.test/in-capmkt">
      <in-capmkt:NSESymbol contextRef="OneI">ABC</in-capmkt:NSESymbol>
      <in-capmkt:CategoryOfPerson contextRef="Tx1">Promoters</in-capmkt:CategoryOfPerson>
      <in-capmkt:ModeOfAcquisitionOrDisposal contextRef="Tx1">Market Purchase</in-capmkt:ModeOfAcquisitionOrDisposal>
      <in-capmkt:SecuritiesAcquiredOrDisposedTransactionType contextRef="Tx1">Buy</in-capmkt:SecuritiesAcquiredOrDisposedTransactionType>
      <in-capmkt:TypeOfInstrument contextRef="Tx1">Equity Shares</in-capmkt:TypeOfInstrument>
      <in-capmkt:SecuritiesAcquiredOrDisposedValueOfSecurity contextRef="Tx1">1500000</in-capmkt:SecuritiesAcquiredOrDisposedValueOfSecurity>
      <in-capmkt:SecuritiesHeldPostAcquistionOrDisposalNumberOfSecurity contextRef="Tx1">1000000</in-capmkt:SecuritiesHeldPostAcquistionOrDisposalNumberOfSecurity>
      <in-capmkt:SecuritiesHeldPostAcquistionOrDisposalPercentageOfShareholding contextRef="Tx1">2.50</in-capmkt:SecuritiesHeldPostAcquistionOrDisposalPercentageOfShareholding>
      <in-capmkt:CategoryOfPerson contextRef="Tx2">Director</in-capmkt:CategoryOfPerson>
      <in-capmkt:ModeOfAcquisitionOrDisposal contextRef="Tx2">Gift</in-capmkt:ModeOfAcquisitionOrDisposal>
      <in-capmkt:SecuritiesAcquiredOrDisposedTransactionType contextRef="Tx2">Buy</in-capmkt:SecuritiesAcquiredOrDisposedTransactionType>
    </xbrli:xbrl>
    """
    blocks = parse_insider_xbrl(xml)
    assert len(blocks) == 2
    assert blocks[0]["ModeOfAcquisitionOrDisposal"] == "Market Purchase"
    assert blocks[0]["SecuritiesAcquiredOrDisposedValueOfSecurity"] == "1500000"
    assert blocks[0]["NSESymbol"] == "ABC"
    assert blocks[1]["ModeOfAcquisitionOrDisposal"] == "Gift"
    assert share_count_in_text("acquired 1,00,000 shares", 100000)
    assert share_count_in_text("acquired 100000 shares", 100000)
    assert share_count_in_text("sold\n74,81,796 4.01%", 7481796)
    assert not share_count_in_text("acquired 1000000 shares", 100000)


def test_sleeve_holds_a_constant_target_and_charges_a_round_trip_when_it_changes():
    sessions = [date(2016, 1, 4), date(2016, 1, 5), date(2016, 1, 6), date(2016, 1, 7)]
    levels = {"NIFTY50_TRI": pd.Series([100.0, 100.0, 100.0, 100.0], index=sessions)}
    liquid = pd.Series(0.0, index=sessions)
    steady = run_sleeve_book(levels, liquid, {day: "NIFTY50_TRI" for day in sessions}, sessions, sessions[0], sessions[-1], 1_000_000.0)
    assert steady.metrics["trades"] == 0
    assert steady.metrics["open_symbol"] == "NIFTY50_TRI"
    assert steady.metrics["ending_equity"] < 1_000_000.0
    switched = {sessions[0]: LIQUID, sessions[1]: "NIFTY50_TRI", sessions[2]: "NIFTY50_TRI", sessions[3]: LIQUID}
    trip = run_sleeve_book(levels, liquid, switched, sessions, sessions[0], sessions[-1], 1_000_000.0)
    assert trip.metrics["trades"] == 1
    assert trip.trades[0].pnl < 0
    assert trip.metrics["open_symbol"] is None


def test_mutual_fund_deals_at_the_next_nav_and_strips_contributions():
    days = [date(2016, 1, 4), date(2016, 1, 5), date(2016, 1, 6)]
    index_nav = pd.Series([10.0, 10.0, 10.0], index=days)
    liquid_nav = pd.Series([20.0, 20.0, 20.0], index=days)
    signals = {day: "liquid" for day in days}
    result = run_mutual_fund(index_nav, liquid_nav, signals, [(days[0], 1000.0)], date(2020, 7, 1), 0.00005)
    assert result["liquid_units"] == 50.0
    assert result["index_units"] == 0.0
    assert result["switches"] == 0
    assert result["costs"] == 0.0
    assert result["time_weighted_return"] == 0.0
    assert result["ending_value"] == 1000.0
    rising = pd.Series([10.0, 10.0, 12.0], index=days)
    grown = run_mutual_fund(rising, liquid_nav, {day: "index" for day in days}, [(days[0], 1000.0)], date(2020, 7, 1), 0.0)
    assert grown["index_units"] == 100.0
    assert grown["ending_value"] == 1200.0
    assert abs(grown["time_weighted_return"] - 0.2) < 1e-9


def test_switch_does_not_spend_cash_reserved_for_a_later_nav():
    days = [
        date(2020, 7, 1),
        date(2020, 7, 2),
        date(2020, 7, 6),
        date(2020, 7, 7),
        date(2020, 7, 8),
        date(2020, 7, 9),
    ]
    index_nav = pd.Series(10.0, index=days)
    liquid_nav = pd.Series([20.0, 20.0, 20.0, 20.0, 20.0, 40.0], index=days)
    signals = {day: "index" for day in days}
    signals[days[2]] = "liquid"
    signals[days[3]] = "liquid"
    signals[days[4]] = "liquid"
    signals[days[5]] = "liquid"
    result = run_mutual_fund(
        index_nav,
        liquid_nav,
        signals,
        [(days[0], 1000.0), (days[4], 100.0)],
        date(2020, 7, 1),
        0.00005,
    )
    # 1 July contribution buys the index on 2 July. 6 July switches: sell 7 July, buy liquid 8 July.
    # The 8 July contribution waits for the 9 July NAV at 40, instead of joining the 8 July purchase at 20.
    index_duty = 1000.0 * 0.00005
    index_units = (1000.0 - index_duty) / 10.0
    sale = index_units * 10.0
    switch_duty = sale * 0.00005
    switch_units = (sale - switch_duty) / 20.0
    later_duty = 100.0 * 0.00005
    later_units = (100.0 - later_duty) / 40.0
    assert result["switches"] == 1
    assert result["liquid_units"] == switch_units + later_units
    assert abs(result["ending_value"] - (switch_units * 40.0 + later_units * 40.0)) < 1e-6
