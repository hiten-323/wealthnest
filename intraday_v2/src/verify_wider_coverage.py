#!/usr/bin/env python3
"""Verify 1-minute coverage for the wider-15 universe against the RELIANCE reference calendar."""
import csv, gzip, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest_1m import ARCHIVE_DIR, iter_days_1m, OUT_DIR

WIDER_15 = ["ADANIENT","ADANIPORTS","BANKBARODA","BEL","BHEL","CANBK","DLF","HINDALCO",
            "INDUSINDBK","JINDALSTEL","JSWSTEEL","PFC","PNB","RECLTD","VEDL"]

def day_stats(path):
    days = {}
    bad_ohlc = 0
    for d, o, h, l, c, v, valid in iter_days_1m(path, "2016-10-01"):
        n = int(valid.sum())
        days[d] = n
        vv = valid & (c > 0)
        if ((h[vv] < l[vv]) | (h[vv] < c[vv]) | (l[vv] > c[vv])).any():
            bad_ohlc += 1
    return days, bad_ohlc

def raw_rows(path):
    n = 0; first = last = None; dup = 0; prev = None
    with gzip.open(path, "rt") as f:
        hdr = f.readline()
        for line in f:
            ts = line.split(",", 1)[0]
            if not ts: continue
            n += 1
            if first is None: first = ts
            last = ts
            if prev is not None and ts <= prev: dup += 1
            prev = ts
    return n, first, last, dup

ref_days, _ = day_stats(os.path.join(ARCHIVE_DIR, "RELIANCE.csv.gz"))
ref = sorted(ref_days)
out = {"reference": "RELIANCE", "reference_days": len(ref), "reference_first": ref[0], "reference_last": ref[-1], "symbols": {}}
for s in WIDER_15:
    p = os.path.join(ARCHIVE_DIR, s + ".csv.gz")
    if not os.path.exists(p):
        out["symbols"][s] = {"status": "MISSING"}
        print(f"{s:12s} MISSING"); continue
    rows, first, last, dup = raw_rows(p)
    days, bad = day_stats(p)
    ds = sorted(days)
    missing = [d for d in ref if d not in days]
    extra = [d for d in ds if d not in ref_days]
    sparse = [d for d in ds if days[d] < 300]
    bars = np.array([days[d] for d in ds])
    rec = {"status": "OK", "rows": rows, "first_ts": first, "last_ts": last, "days": len(ds),
           "first_day": ds[0], "last_day": ds[-1], "missing_ref_days": len(missing),
           "missing_ref_days_sample": missing[:10], "extra_days": len(extra), "extra_days_sample": extra[:10],
           "median_bars_per_day": float(np.median(bars)), "days_lt_300_bars": len(sparse),
           "sparse_days_sample": sparse[:10], "days_with_bad_ohlc": bad, "non_monotonic_or_dup_ts": dup,
           "complete_through_2026_12_23": ds[-1] >= "2026-12-23"}
    out["symbols"][s] = rec
    print(f"{s:12s} rows={rows:7d} days={len(ds)} {ds[0]}..{ds[-1]} missing_ref={len(missing)} extra={len(extra)} "
          f"median_bars={np.median(bars):.0f} sparse={len(sparse)} bad_ohlc={bad} dup={dup}")
with open(os.path.join(OUT_DIR, "wider_coverage_check.json"), "w") as f:
    json.dump(out, f, indent=2)
print("reference days", len(ref), ref[0], ref[-1])
