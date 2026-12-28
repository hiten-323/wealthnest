#!/usr/bin/env python3
"""Parallel (WAF-safe rate-limited) Angel One SmartAPI 1m backfill for 15 liquid higher-vol NSE stocks.
Resumable (skips existing chunk files). Read-only. Never prints or logs credentials."""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, "/workspace/wealthnest-data")
import backfill_smartapi_1m as bf

OUT = bf.OUT
CH = bf.CH
END = dt.datetime(2026, 12, 23, 15, 30)
WIDER_START = dt.datetime(2016, 10, 1, 9, 15)
CHUNK_DAYS = 30
WORKERS = int(os.environ.get("WORKERS", "3"))
MIN_GAP = float(os.environ.get("MIN_GAP", "0.55"))

WIDER_STOCKS = [
    "ADANIENT", "ADANIPORTS", "BANKBARODA", "BEL", "BHEL",
    "CANBK", "DLF", "HINDALCO", "INDUSINDBK", "JINDALSTEL",
    "JSWSTEEL", "PFC", "PNB", "RECLTD", "VEDL",
]
MANIFEST_OUT = "/workspace/wealthnest-intraday-v2/data/smartapi_wider_manifest.json"

_rate_lock = threading.Lock()
_last_req = 0.0
_auth_lock = threading.Lock()


def paced_post_candles(token: str, exch: str, frm: dt.datetime, to: dt.datetime) -> list:
    global _last_req
    body = {
        "exchange": exch,
        "symboltoken": token,
        "interval": "ONE_MINUTE",
        "fromdate": frm.strftime("%Y-%m-%d %H:%M"),
        "todate": to.strftime("%Y-%m-%d %H:%M"),
    }
    for attempt in range(30):
        with _rate_lock:
            now = time.monotonic()
            wait = MIN_GAP - (now - _last_req)
            if wait > 0:
                time.sleep(wait)
            _last_req = time.monotonic()

        st, resp = bf.post("/rest/secure/angelbroking/historical/v1/getCandleData", body, bf._jwt)
        msg = str(resp.get("message") or "")
        ec = str(resp.get("errorcode") or "")
        low = msg.lower()
        if resp.get("status") is True:
            return resp.get("data") or []
        # WAF 403 with empty JSON body or 429 or AB1004/AB1021 -> rate limit, NOT expired JWT!
        rate_limited = (
            st == 429
            or (st == 403 and not ec)
            or ec in ("AB1004", "AB1021")
            or "rate" in low
            or "too many" in low
            or "access denied" in low
        )
        if rate_limited:
            time.sleep(min(45, 2 * (2 ** min(attempt, 4))))
            continue
        expired = st == 401 or ec in ("AG8001", "AG8002", "AB8050", "AB8051") or (
            "token" in low and "too many" not in low
        )
        if expired:
            with _auth_lock:
                try:
                    bf.login(retries=3)
                except RuntimeError:
                    time.sleep(min(60, 5 * (attempt + 1)))
            continue
        if st >= 500 or st == 0 or not resp:
            time.sleep(min(45, 2 ** min(attempt, 5)))
            continue
        raise RuntimeError(f"api error st={st} ec={ec} msg={msg[:80]}")
    raise RuntimeError("retries exhausted")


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


def fetch_symbol_parallel(sym: str, token: str) -> dict:
    out_path = os.path.join(OUT, sym + ".csv.gz")
    folder = os.path.join(CH, sym)
    os.makedirs(folder, exist_ok=True)
    jobs = []
    cur = WIDER_START
    while cur < END:
        to = min(cur + dt.timedelta(days=CHUNK_DAYS), END)
        fn = os.path.join(folder, f"{cur:%Y%m%d}.csv.gz")
        if not os.path.exists(fn):
            jobs.append((cur, to, fn))
        cur = to + dt.timedelta(minutes=1)

    if not jobs and os.path.exists(out_path):
        # Already fully downloaded & merged
        mp = bf.manifest_path(sym)
        if os.path.exists(mp):
            rec = json.load(open(mp)).get(sym)
            if rec:
                return rec

    if jobs:
        def work(job):
            frm, to, fn = job
            rows = paced_post_candles(token, "NSE", frm, to)
            tmp = fn + ".tmp"
            with gzip.open(tmp, "wt", newline="") as fh:
                writer = csv.writer(fh)
                for row in rows:
                    writer.writerow(row)
            os.replace(tmp, fn)
            return len(rows)

        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(work, j) for j in jobs]
            for f in as_completed(futs):
                f.result()

    return merge_chunks(sym, token)


def main():
    t0 = time.time()
    sm = bf.load_scrip()
    tok_map = {}
    for r in sm:
        if r.get("exch_seg") == "NSE" and r.get("symbol", "").endswith("-EQ"):
            tok_map[r["symbol"][:-3]] = r["token"]

    bf.login(retries=5)
    print(f"SmartAPI parallel backfill login OK (workers={WORKERS}, min_gap={MIN_GAP}s)", flush=True)

    manifest = {"updated_at_ist": time.strftime("%Y-%m-%d %H:%M:%S IST"), "wider_universe": {}}
    if os.path.exists(MANIFEST_OUT):
        try:
            manifest = json.load(open(MANIFEST_OUT))
        except Exception:
            pass
    manifest.setdefault("wider_universe", {})

    for idx, sym in enumerate(WIDER_STOCKS, 1):
        ts = time.time()
        rec = fetch_symbol_parallel(sym, tok_map[sym])
        manifest["wider_universe"][sym] = rec
        manifest["updated_at_ist"] = time.strftime("%Y-%m-%d %H:%M:%S IST")
        with open(MANIFEST_OUT, "w") as f:
            json.dump(manifest, f, indent=2)
        print(
            f"  [{idx:2d}/15] {sym:12s}: {rec['earliest_ts']} .. {rec['latest_ts']} "
            f"({rec['row_count']} rows) in {time.time()-ts:.1f}s",
            flush=True,
        )

    print(f"ALL 15 WIDER STOCKS DONE in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
