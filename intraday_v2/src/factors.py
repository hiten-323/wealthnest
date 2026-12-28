"""Point-in-time factor loader for WealthNest Intraday v2.

STRICT POINT-IN-TIME CONTRACT:
- Global/macro daily closes (VIX, S&P 500, Nasdaq, Brent, USD/INR, US10Y):
  For NSE trading date D, only rows strictly dated < D are returned.
- NSE Corporate Announcements:
  Uses exact exchange broadcast timestamp an_dt (dd-Mon-YYYY HH:MM:SS).
  Assigned to NSE date D ONLY if broadcast in (prev_trading_day 15:30 IST, D 09:15 IST).
- NSE Board Meetings:
  Assigned to NSE date D ONLY if bm_date == D AND bm_timestamp < D 09:15 IST.
"""
from __future__ import annotations
import bisect
import csv
import datetime
import json
import os

DATA_DIR = "/workspace/wealthnest-intraday-v2/data"

MATERIAL_KEYWORDS = (
    "financial result", "unaudited", "audited", "outcome of board meeting",
    "dividend", "buyback", "bonus", "split", "acquisition", "order",
    "contract", "press release", "merger", "demerger", "joint venture",
    "expansion", "approval", "usfda", "rating", "guidance", "fund raising",
)

ROUTINE_EXCLUDE = (
    "closure of trading window", "esop", "esos", "loss of share",
    "duplicate share", "investor grievance", "compliance certificate",
    "reconciliation of share capital", "newspaper", "transcript",
)


def _parse_nse_dt(s: str) -> datetime.datetime | None:
    s = (s or "").strip()
    if not s or s == "-":
        return None
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _is_material_ann(desc: str, text: str) -> bool:
    blob = f"{desc} {text}".lower()
    if any(k in blob for k in ROUTINE_EXCLUDE):
        return False
    return any(k in blob for k in MATERIAL_KEYWORDS)


class PointInTimeFactors:
    def __init__(self, data_dir: str = DATA_DIR):
        self.data_dir = data_dir
        self.macro_dates: list[str] = []
        self.macro_rows: dict[str, dict[str, float]] = {}
        self._series_dates: dict[str, list[str]] = {}
        self._series_vals: dict[str, list[float]] = {}
        self.macro_calendar: dict[str, str] = {}
        self.overnight_material_ann: dict[tuple[str, str], list[dict]] = {}
        self.board_meetings: dict[tuple[str, str], list[dict]] = {}
        self.latest_fiidii: list[dict] = []
        self._load_all()

    def _load_all(self) -> None:
        # 1. Global macro daily
        mpath = os.path.join(self.data_dir, "global_macro_daily.csv")
        if os.path.exists(mpath):
            series_names = ["INDIAVIX", "SP500", "NASDAQ", "BRENT", "USDINR", "US10Y", "NIFTY50"]
            for s in series_names:
                self._series_dates[s] = []
                self._series_vals[s] = []
            with open(mpath, newline="") as f:
                for row in csv.DictReader(f):
                    d = row["date"]
                    for s in series_names:
                        v = row.get(f"{s}_close", "")
                        if v != "":
                            self._series_dates[s].append(d)
                            self._series_vals[s].append(float(v))

        # 2. Macro calendar
        cpath = os.path.join(self.data_dir, "india_macro_calendar.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="") as f:
                for row in csv.DictReader(f):
                    self.macro_calendar[row["date"]] = row["event"]

        # 3. Latest FII/DII
        fpath = os.path.join(self.data_dir, "nse_fiidii_latest.json")
        if os.path.exists(fpath):
            with open(fpath) as f:
                self.latest_fiidii = json.load(f)

        # 4. Board meetings (strictly announced before meeting day 09:15)
        bpath = os.path.join(self.data_dir, "nse_board_meetings.csv")
        if os.path.exists(bpath):
            with open(bpath, newline="") as f:
                for row in csv.DictReader(f):
                    sym = row["symbol"]
                    bm_d = _parse_nse_dt(row["bm_date"])
                    bm_ts = _parse_nse_dt(row["bm_timestamp"])
                    if not bm_d:
                        continue
                    cutoff = bm_d.replace(hour=9, minute=15, second=0)
                    # Point-in-time check: must be intimated before market open of bm_date
                    if bm_ts is not None and bm_ts >= cutoff:
                        continue
                    d_str = bm_d.strftime("%Y-%m-%d")
                    self.board_meetings.setdefault((sym, d_str), []).append({
                        "purpose": row["bm_purpose"],
                        "desc": row["bm_desc"][:160],
                    })

        # 5. Corporate announcements (indexed later against actual NSE trading calendar)
        self._raw_ann_path = os.path.join(self.data_dir, "nse_announcements.csv")

    def index_announcements_for_trading_days(self, trading_days: list[str]) -> None:
        """Map each material announcement to the NEXT NSE open after broadcast (strictly PIT)."""
        if not os.path.exists(self._raw_ann_path) or not trading_days:
            return
        self.overnight_material_ann.clear()
        days_sorted = sorted(trading_days)
        with open(self._raw_ann_path, newline="") as f:
            for row in csv.DictReader(f):
                sym = row["symbol"]
                dt = _parse_nse_dt(row["an_dt"])
                if dt is None:
                    continue
                if not _is_material_ann(row["desc"], row["text"]):
                    continue
                d_str = dt.strftime("%Y-%m-%d")
                hm = dt.hour * 60 + dt.minute
                # If broadcast before 09:15 on a trading day, it's overnight news for THAT day.
                # If broadcast after 15:30 on a day (or on a weekend/holiday), it's overnight news for the NEXT trading day.
                # Intraday announcements (09:15..15:30) are NOT pre-open overnight news.
                if hm < 9 * 60 + 15:
                    idx = bisect.bisect_left(days_sorted, d_str)
                    if idx < len(days_sorted):
                        target_day = days_sorted[idx]
                        td_dt = datetime.datetime.strptime(target_day, "%Y-%m-%d").date()
                        if 0 <= (td_dt - dt.date()).days <= 5:
                            self.overnight_material_ann.setdefault((sym, target_day), []).append({
                                "an_dt": row["an_dt"],
                                "desc": row["desc"][:120],
                            })
                elif hm >= 15 * 60 + 30:
                    idx = bisect.bisect_right(days_sorted, d_str)
                    if idx < len(days_sorted):
                        target_day = days_sorted[idx]
                        td_dt = datetime.datetime.strptime(target_day, "%Y-%m-%d").date()
                        if 1 <= (td_dt - dt.date()).days <= 5:
                            self.overnight_material_ann.setdefault((sym, target_day), []).append({
                                "an_dt": row["an_dt"],
                                "desc": row["desc"][:120],
                            })

    def _prior_val_and_ret(self, series: str, nse_date: str) -> tuple[float | None, float | None]:
        dates = self._series_dates.get(series, [])
        vals = self._series_vals.get(series, [])
        idx = bisect.bisect_left(dates, nse_date) - 1
        if idx < 0:
            return None, None
        v = vals[idx]
        ret = ((v / vals[idx - 1]) - 1.0) if idx >= 1 and vals[idx - 1] > 0 else None
        return v, ret

    def get_pre_open_context(self, nse_date: str) -> dict:
        """All point-in-time global/macro/VIX cues known before 09:15 IST on nse_date."""
        vix, vix_ret = self._prior_val_and_ret("INDIAVIX", nse_date)
        sp, sp_ret = self._prior_val_and_ret("SP500", nse_date)
        nq, nq_ret = self._prior_val_and_ret("NASDAQ", nse_date)
        brent, brent_ret = self._prior_val_and_ret("BRENT", nse_date)
        usdinr, usdinr_ret = self._prior_val_and_ret("USDINR", nse_date)
        us10y, us10y_ret = self._prior_val_and_ret("US10Y", nse_date)
        return {
            "date": nse_date,
            "vix": vix,
            "vix_ret": vix_ret,
            "sp500_ret": sp_ret,
            "nasdaq_ret": nq_ret,
            "brent_ret": brent_ret,
            "usdinr_ret": usdinr_ret,
            "us10y_ret": us10y_ret,
            "macro_event": self.macro_calendar.get(nse_date),
        }

    def has_overnight_material_ann(self, symbol: str, nse_date: str) -> list[dict]:
        return self.overnight_material_ann.get((symbol, nse_date), [])

    def has_board_meeting(self, symbol: str, nse_date: str) -> list[dict]:
        return self.board_meetings.get((symbol, nse_date), [])


if __name__ == "__main__":
    f = PointInTimeFactors()
    print("Pre-open context 2026-12-02:", f.get_pre_open_context("2026-12-02"))
    print("Board meetings loaded:", sum(len(v) for v in f.board_meetings.values()))
