from __future__ import annotations

import csv
from dataclasses import dataclass

from setu.paths import data_dir

# Sector indexes are used only where the NSE sector name is a reasonable match.
# Financials are not mapped to Nifty Bank: the Nifty 50 financials sleeve includes insurers and NBFCs.
SECTOR_INDEX = {
    "Information Technology": "^CNXIT",
    "Automobile and Auto Components": "^CNXAUTO",
    "Fast Moving Consumer Goods": "^CNXFMCG",
    "Metals & Mining": "^CNXMETAL",
    "Oil Gas & Consumable Fuels": "^CNXENERGY",
}


@dataclass(frozen=True)
class Listing:
    name: str
    sector: str
    symbol: str
    series: str
    isin: str

    @property
    def yfinance_symbol(self) -> str:
        return f"{self.symbol}.NS"

    @property
    def sector_index(self) -> str | None:
        return SECTOR_INDEX.get(self.sector)


def load_nifty50() -> list[Listing]:
    path = data_dir() / "universe" / "ind_nifty50list.csv"
    listings: list[Listing] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            listings.append(
                Listing(
                    name=row["Company Name"].strip(),
                    sector=row["Industry"].strip(),
                    symbol=row["Symbol"].strip(),
                    series=row["Series"].strip(),
                    isin=row["ISIN Code"].strip(),
                )
            )
    if len(listings) != 50:
        raise RuntimeError(f"Expected 50 Nifty constituents, found {len(listings)} in {path}")
    return listings


def load_nifty200() -> list[Listing]:
    """Current Nifty 200 constituents. This file is not a point-in-time membership history."""
    path = data_dir() / "universe" / "ind_nifty200list.csv"
    listings: list[Listing] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            listings.append(
                Listing(
                    name=row["Company Name"].strip(),
                    sector=row["Industry"].strip(),
                    symbol=row["Symbol"].strip(),
                    series=row["Series"].strip(),
                    isin=row["ISIN Code"].strip(),
                )
            )
    if len(listings) != 200:
        raise RuntimeError(f"Expected 200 Nifty 200 constituents, found {len(listings)} in {path}")
    return listings


def isin_index(listings: list[Listing] | None = None) -> dict[str, str]:
    rows = listings if listings is not None else load_nifty50()
    return {row.isin: row.symbol for row in rows}
