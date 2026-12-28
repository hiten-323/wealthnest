#!/usr/bin/env python3
"""WealthNest Intraday v2 — Daily Paper Desk Runner (No Broker Orders).

Usage:
  python3 src/daily_paper_runner.py --date 2026-12-02
  python3 src/daily_paper_runner.py --date 2026-12-23
"""
from __future__ import annotations
import argparse
import gzip
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from factors import PointInTimeFactors
from roles import (
    ScannerRole,
    EventsAnalystRole,
    SentimentFlowsRole,
    SkepticRole,
    RiskManagerRole,
    ChiefRole,
)

ARCHIVE_DIR = "/workspace/wealthnest-data/smartapi_1m"
OUT_DIR = "/workspace/wealthnest-intraday-v2/artifacts"
SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY",
    "SBIN", "BHARTIARTL", "ITC", "LT", "AXISBANK",
    "KOTAKBANK", "BAJFINANCE", "MARUTI", "SUNPHARMA", "TATASTEEL",
]


def load_day_bars(symbol: str, target_date: str):
    fname = "NIFTY_50.csv.gz" if symbol == "NIFTY 50" else f"{symbol}.csv.gz"
    fpath = os.path.join(ARCHIVE_DIR, fname)
    if not os.path.exists(fpath):
        return None
    o = np.zeros(375)
    h = np.zeros(375)
    l = np.zeros(375)
    c = np.zeros(375)
    v = np.zeros(375)
    found = False
    with gzip.open(fpath, "rt", encoding="ascii", errors="ignore") as f:
        f.readline()
        for line in f:
            if line[:10] == target_date:
                found = True
                hh = int(line[11:13])
                mm = int(line[14:16])
                idx = hh * 60 + mm - 555
                if 0 <= idx < 375:
                    parts = line.split(",")
                    o[idx], h[idx], l[idx], c[idx], v[idx] = map(float, parts[1:6])
            elif found and line[:10] > target_date:
                break
    return (o, h, l, c, v) if found and o[0] > 0 else None


def run_desk_for_date(target_date: str) -> dict:
    pit = PointInTimeFactors()
    pit.index_announcements_for_trading_days([target_date])
    pre_open = pit.get_pre_open_context(target_date)

    overnight_ann = {}
    board_meetings = {}
    for sym in SYMBOLS:
        a = pit.has_overnight_material_ann(sym, target_date)
        if a:
            overnight_ann[sym] = a
        bm = pit.has_board_meeting(sym, target_date)
        if bm:
            board_meetings[sym] = bm

    # Scan 1m archive if date is present (snapshot at 10:30 IST = minute 75)
    nifty = load_day_bars("NIFTY 50", target_date)
    snapshots = []
    above_vwap_cnt = 0
    valid_cnt = 0
    snap_m = 75  # 10:30 IST checkpoint
    if nifty is not None and nifty[3][snap_m] > 0:
        n_ret = (nifty[3][snap_m] / nifty[0][0]) - 1.0
        for sym in SYMBOLS:
            bars = load_day_bars(sym, target_date)
            if bars is None or bars[3][snap_m] <= 0:
                continue
            o, h, l, c, v = bars
            tp = (h + l + c) / 3.0
            cv = np.cumsum(v)
            vwap = np.where(cv > 0, np.cumsum(tp * v) / np.where(cv > 0, cv, 1.0), c)
            orb15_hi = float(h[:15].max())
            orb15_lo = float(l[:15].min())
            above_vwap = bool(c[snap_m] > vwap[snap_m])
            if above_vwap:
                above_vwap_cnt += 1
            valid_cnt += 1
            rs = ((c[snap_m] / o[0]) - 1.0) - n_ret
            snapshots.append({
                "symbol": sym,
                "entry_px": float(c[snap_m]),
                "stop_px": float(max(orb15_lo, c[snap_m] * 0.992)),
                "orb15_breakout": bool(c[snap_m] > orb15_hi),
                "above_vwap": above_vwap,
                "rs_vs_nifty": round(float(rs), 5),
            })

    breadth = (above_vwap_cnt / valid_cnt) if valid_cnt > 0 else None

    v_scanner = ScannerRole().evaluate(target_date, snapshots)
    v_events = EventsAnalystRole().evaluate(target_date, pre_open, overnight_ann, board_meetings)
    v_sentiment = SentimentFlowsRole().evaluate(target_date, pre_open, breadth, pit.latest_fiidii)
    v_skeptic = SkepticRole().evaluate()
    top_cand = v_scanner.details["candidates"][0] if v_scanner.details.get("candidates") else None
    v_risk = RiskManagerRole().evaluate(top_cand)

    decision = ChiefRole().decide(target_date, [v_scanner, v_events, v_sentiment, v_skeptic, v_risk])

    out_path = os.path.join(OUT_DIR, f"paper_decision_{target_date}.json")
    with open(out_path, "w") as f:
        json.dump(decision, f, indent=2)
    return decision


def main():
    ap = argparse.ArgumentParser(description="WealthNest Intraday v2 Daily Paper Desk Runner")
    ap.add_argument("--date", required=True, help="Session date YYYY-MM-DD")
    args = ap.parse_args()
    dec = run_desk_for_date(args.date)
    print(f"=== WealthNest Intraday v2 Paper Desk ({dec['date']}) ===")
    print(f"Decision: {dec['decision']}")
    print(f"Reason:   {dec['reason']}")
    for r in dec["roles"]:
        print(f"  [{r['role']:19s}] {r['status']:8s} | {r['summary']}")


if __name__ == "__main__":
    main()
