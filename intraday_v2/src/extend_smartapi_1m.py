#!/usr/bin/env python3
"""Extend existing 16 symbols to 2026-12-23 and backfill 15 liquid higher-vol NSE stocks (2016-10-01..2026-12-23).
Read-only Angel One SmartAPI historical candles. Resumable. Never logs or prints credentials."""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import json
import os
import sys
import time

sys.path.insert(0, "/workspace/wealthnest-data")
import backfill_smartapi_1m as bf

# Tune chunk & sleep within SmartAPI 30-day / 3 req/s limits (backoff handles any 429)
bf.CHUNK_DAYS = 30
bf.SLEEP = float(os.environ.get("SLEEP", "0.35"))

OUT = bf.OUT
CH = bf.CH
END = dt.datetime(2026, 12, 23, 15, 30)
EXT_START = dt.datetime(2026, 12, 3, 9, 15)
WIDER_START = dt.datetime(2016, 10, 1, 9, 15)

EXISTING_STOCKS = list(bf.STOCKS)
WIDER_STOCKS = [
    "ADANIENT", "ADANIPORTS", "BANKBARODA", "BEL", "BHEL",
    "CANBK", "DLF", "HINDALCO", "INDUSINDBK", "JINDALSTEL",
    "JSWSTEEL", "PFC", "PNB", "RECLTD", "VEDL",
]

MANIFEST_OUT = "/workspace/wealthnest-intraday-v2/data/smartapi_wider_manifest.json"


def merge_chunks(name: str, token: str) -> dict:
    folder = os.path.join(CH, name.replace(" ", "_"))
    seen: dict[str, list] = {}
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".csv.gz"):
            continue
        with gzip.open(os.path.join(folder, fn), "rt") as fh:
            for row in csv.reader(fh):
                if row and row[0] and row[0] != "timestamp":
                    seen[row[0]] = row[:6]
    keys = sorted(seen)
    out_path = os.path.join(OUT, name.replace(" ", "_") + ".csv.gz")
    tmp = out_path + ".tmp"
    with gzip.open(tmp, "wt", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for key in keys:
            writer.writerow(seen[key])
    os.replace(tmp, out_path)
    rec = {
        "symbol": name,
        "token": token,
        "earliest_ts": keys[0] if keys else None,
        "latest_ts": keys[-1] if keys else None,
        "row_count": len(keys),
        "file": os.path.basename(out_path),
        "file_size_bytes": os.path.getsize(out_path),
    }
    bf.write_symbol_manifest(rec)
    return rec


def fetch_range(name: str, token: str, exch: str, start: dt.datetime, end: dt.datetime) -> dict:
    folder = os.path.join(CH, name.replace(" ", "_"))
    os.makedirs(folder, exist_ok=True)
    cur = start
    fetched = 0
    while cur < end:
        to = min(cur + dt.timedelta(days=bf.CHUNK_DAYS), end)
        fn = os.path.join(folder, f"{cur:%Y%m%d}.csv.gz")
        if not os.path.exists(fn):
            rows = bf.candles(token, exch, cur, to)
            tmp = fn + ".tmp"
            with gzip.open(tmp, "wt", newline="") as fh:
                writer = csv.writer(fh)
                for row in rows:
                    writer.writerow(row)
            os.replace(tmp, fn)
            fetched += 1
            if fetched % 20 == 0 or to >= end:
                print(f"  {name} {cur:%Y-%m-%d}->{to:%Y-%m-%d} rows={len(rows)}", flush=True)
        cur = to + dt.timedelta(minutes=1)
    return merge_chunks(name, token)


def main():
    t0 = time.time()
    sm = bf.load_scrip()
    tok_map = {}
    for r in sm:
        if r.get("exch_seg") == "NSE" and r.get("symbol", "").endswith("-EQ"):
            tok_map[r["symbol"][:-3]] = r["token"]

    bf.login(retries=5)
    print("SmartAPI login OK", flush=True)

    manifest = {"updated_at_ist": time.strftime("%Y-%m-%d %H:%M:%S IST"), "existing_extended": {}, "wider_universe": {}}

    # 1. Extend existing 16 symbols (NIFTY 50 + 15 mega-caps) from 2026-12-03 to 2026-12-23
    print("=== Phase 1: Extending 16 existing symbols to 2026-12-23 ===", flush=True)
    ext_targets = [("NIFTY 50", "99926000", "NSE")] + [(s, tok_map[s], "NSE") for s in EXISTING_STOCKS]
    for name, tok, exch in ext_targets:
        rec = fetch_range(name, tok, exch, EXT_START, END)
        manifest["existing_extended"][name] = rec
        print(f"  EXT {name:12s}: {rec['earliest_ts']} .. {rec['latest_ts']} ({rec['row_count']} rows)", flush=True)

    # 2. Backfill 15 wider higher-vol NSE stocks (2016-10-01 to 2026-12-23)
    print("=== Phase 2: Backfilling 15 wider higher-vol NSE stocks (2016-10-01..2026-12-23) ===", flush=True)
    for idx, sym in enumerate(WIDER_STOCKS, 1):
        ts = time.time()
        tok = tok_map[sym]
        rec = fetch_range(sym, tok, "NSE", WIDER_START, END)
        manifest["wider_universe"][sym] = rec
        with open(MANIFEST_OUT, "w") as f:
            json.dump(manifest, f, indent=2)
        print(
            f"  [{idx:2d}/15] {sym:12s}: {rec['earliest_ts']} .. {rec['latest_ts']} "
            f"({rec['row_count']} rows) in {time.time()-ts:.1f}s",
            flush=True,
        )

    print(f"ALL DONE in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
