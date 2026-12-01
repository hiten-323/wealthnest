"""Parsers and the pre-registered institutional rules. No network."""

from datetime import date

from openpyxl import Workbook

from setu.data.amc_portfolios import aggregate_schemes, month_from_filename, parse_as_on, parse_workbook
from setu.data.bulk_deals import parse_deals_csv, parse_nse_date
from setu.research.enablement import MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.strategy.candidates import TEST_START
from setu.strategy.confluence import evidence_trials, institution_buyer
from setu.strategy.institutional import (
    HOLDING_RISE_MIN_SCHEMES,
    INSTITUTIONAL_IDEAS,
    assumed_disclosure_date,
    entry_allowed,
    family_trials,
    holding_rose,
    is_institution_buy,
    next_session_after,
    previous_month,
    signal_date,
)


_CSV = (
    '\ufeff"Date ","Symbol ","Security Name ","Client Name ","Buy / Sell ","Quantity Traded ","Trade Price / Wght. Avg. Price ","Remarks "\n'
    '"04-JAN-2010","AFTEK","Aftek Ltd","PPFAS MUTUAL FUND","BUY","1,00,000","12.50","-"\n'
    '"04-JAN-2010","HDFCBANK","HDFC Bank","HDFC BANK LTD","BUY","50,000","100.00","-"\n'
    '"05-JAN-2010","AFTEK","Aftek Ltd","SBI MUTUAL FUND","SELL","2,000","13.00","-"\n'
)


def test_deal_csv_parses_grouped_quantity_and_ignores_a_bank():
    rows = parse_deals_csv(_CSV, "bulk_deals")
    assert len(rows) == 3
    assert rows[0]["date"] == date(2010, 1, 4)
    assert rows[0]["symbol"] == "AFTEK"
    assert rows[0]["quantity"] == 100000
    assert rows[0]["price"] == 12.5
    assert rows[0]["side"] == "buy"
    assert is_institution_buy(rows[0]["side"], rows[0]["client_name"])
    assert not is_institution_buy(rows[1]["side"], rows[1]["client_name"])
    assert not is_institution_buy(rows[2]["side"], rows[2]["client_name"])
    assert parse_nse_date("01-JAN-2021") == date(2021, 1, 1)
    assert parse_deals_csv("<html>not a csv</html>", "bulk_deals") == []


def test_fill_is_the_next_session_and_stops_before_2022():
    sessions = [date(2021, 12, 30), date(2021, 12, 31), date(2022, 1, 3)]
    assert next_session_after(sessions, date(2021, 12, 30)) == date(2021, 12, 31)
    assert next_session_after(sessions, date(2021, 12, 31)) == date(2022, 1, 3)
    assert entry_allowed(date(2021, 12, 31))
    assert not entry_allowed(date(2022, 1, 3))
    assert entry_allowed(date(2016, 1, 4))
    assert not entry_allowed(date(2015, 12, 31))


def test_disclosure_date_and_scheme_rise_are_fixed():
    assert assumed_disclosure_date(date(2021, 1, 31)) == date(2021, 2, 10)
    assert assumed_disclosure_date(date(2021, 12, 31)) == date(2022, 1, 10)
    assert signal_date(date(2021, 1, 31), None) == date(2021, 2, 10)
    assert signal_date(date(2021, 1, 31), date(2021, 2, 8)) == date(2021, 2, 8)
    assert previous_month(date(2021, 3, 1)) == date(2021, 2, 1)
    assert previous_month(date(2021, 1, 1)) == date(2020, 12, 1)
    assert HOLDING_RISE_MIN_SCHEMES == 1
    assert holding_rose(3, 4)
    assert not holding_rose(3, 3)
    assert not holding_rose(4, 3)
    assert not holding_rose(None, 2)
    assert holding_rose(0, 1)
    assert parse_as_on("Monthly portfolio as on 31-Jan-2020") == date(2020, 1, 31)
    assert month_from_filename("january-2019.xlsx") == date(2019, 1, 1)


def test_family_trial_count_adds_only_variants_that_ran():
    assert [idea.id for idea in INSTITUTIONAL_IDEAS] == [
        "institution_bulk_buy",
        "institution_bulk_and_promoter",
        "mf_holding_rise",
        "mf_holding_rise_and_promoter",
    ]
    assert evidence_trials() == 18
    assert family_trials(0) == 18
    assert family_trials(2) == 20
    assert MIN_TRADES == 30
    assert MIN_PROFIT_FACTOR == 1.3
    assert MIN_DEFLATED_SHARPE == 0.95
    assert TEST_START == date(2022, 1, 1)
    assert institution_buyer("PPFAS MUTUAL FUND")
    assert not institution_buyer("HDFC BANK LTD")


def test_shifted_isin_column_still_reads_quantity(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.title = "SMEEF"
    sheet["A2"] = "SCHEME NAME :"
    sheet["B2"] = "SBI Magnum Equity ESG Fund"
    sheet["A3"] = "PORTFOLIO STATEMENT AS ON : 2020-01-31"
    headers = ["Name of the Instrument", "ISIN", "Rating", "Industry", "Quantity", "Market value", "% to AUM"]
    for index, value in enumerate(headers, start=1):
        sheet.cell(5, index, value)
    sheet.append([])
    # Data sits one column to the right of the header, which is how the 2020 file is laid out.
    sheet.append([100006, "HDFC Bank Ltd.", "INE040A01034", "Banks", 2050000, 25139.15, 9.19])
    path = tmp_path / "all-schemes-monthly-portfolio---as-on-31-january-2020.xlsx"
    book.save(path)
    rows, notes = parse_workbook(path, "sbi")
    assert notes["error"] is None
    assert len(rows) == 1
    assert rows[0]["isin"] == "INE040A01034"
    assert rows[0]["shares"] == 2050000
    assert rows[0]["scheme"] == "SBI Magnum Equity ESG Fund"
    assert rows[0]["portfolio_day"] == date(2020, 1, 31)
    book = Workbook()
    sheet = book.active
    sheet.title = "Equity Fund"
    sheet["A1"] = "Portfolio as on 31-Jan-2020"
    sheet["A4"] = "Name of the Instrument"
    sheet["B4"] = "ISIN"
    sheet["C4"] = "Quantity"
    sheet["A5"] = "Aftek Ltd"
    sheet["B5"] = "INE123A01012"
    sheet["C5"] = "1,000"
    sheet["A6"] = "Some bond"
    sheet["B6"] = "INF999A01012"
    sheet["C6"] = "50"
    path = tmp_path / "january-2020.xlsx"
    book.save(path)
    rows, notes = parse_workbook(path, "ppfas")
    assert notes["error"] is None
    assert len(rows) == 1
    assert rows[0]["isin"] == "INE123A01012"
    assert rows[0]["shares"] == 1000
    assert rows[0]["portfolio_day"] == date(2020, 1, 31)
    second = dict(rows[0])
    second["scheme"] = "Other Fund"
    second["shares"] = 25
    grouped, months = aggregate_schemes(rows + [second])
    assert months == {date(2020, 1, 1)}
    assert grouped[(date(2020, 1, 1), "INE123A01012")]["schemes"] == 2
    assert grouped[(date(2020, 1, 1), "INE123A01012")]["shares"] == 1025
