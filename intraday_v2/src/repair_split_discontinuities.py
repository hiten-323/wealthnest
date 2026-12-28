#!/usr/bin/env python3
"""Repair SmartAPI 1m split/bonus adjustment discontinuities found by crosscheck_yahoo_daily.py.

BEL  : bars before 2020-09-10 are NOT adjusted for the 15-Sep-2022 bonus 2:1 (prices x3 vs adjusted Yahoo);
       volume scale is consistent across the break, so only OHLC / 3.
CANBK: bars before 2022-05-10 are NOT adjusted for the 15-May-2024 5:1 split (prices x5, volume /5 vs adjusted Yahoo);
       OHLC / 5 and volume x 5.
PFC  : bars before 2021-09-16 are NOT adjusted for the 21-Sep-2023 bonus 1:4 (price x1.25, volume x0.8);
       OHLC / 1.25 and volume x 1.25.
RECLTD: bars before 2020-08-13 are NOT adjusted for the 17-Aug-2022 bonus 1:3 (price x4/3, volume x0.75);
       OHLC / (4/3) and volume x 4/3.
Raw files are backed up to data/raw_unadjusted_backup/ before rewriting. Idempotent (marker file).
"""
import csv, gzip, json, os, shutil
ARCHIVE = "/workspace/wealthnest-data/smartapi_1m"
BASE = "/workspace/wealthnest-intraday-v2"
BK = os.path.join(BASE, "data", "raw_unadjusted_backup")
MARK = os.path.join(BASE, "artifacts", "split_repair_log.json")
FIXES = {
    "BEL": {"before": "2020-09-10", "price_div": 3.0, "vol_mul": 1.0, "event": "Bonus 2:1 ex 15-Sep-2022; pre-2020-09-10 segment unadjusted"},
    "CANBK": {"before": "2022-05-10", "price_div": 5.0, "vol_mul": 5.0, "event": "Split 5:1 ex 15-May-2024; pre-2022-05-10 segment unadjusted"},
    "PFC": {"before": "2021-09-16", "price_div": 1.25, "vol_mul": 1.25, "event": "Bonus 1:4 ex 21-Sep-2023; pre-2021-09-16 segment unadjusted (price x1.25, volume x0.8)"},
    "RECLTD": {"before": "2020-08-13", "price_div": 4.0 / 3.0, "vol_mul": 4.0 / 3.0, "event": "Bonus 1:3 ex 17-Aug-2022; pre-2020-08-13 segment unadjusted (price x4/3, volume x0.75)"},
}
os.makedirs(BK, exist_ok=True)
log = json.load(open(MARK)) if os.path.exists(MARK) else {}
for s, fx in FIXES.items():
    if s in log:
        print(s, "already repaired"); continue
    src = os.path.join(ARCHIVE, s + ".csv.gz")
    bk = os.path.join(BK, s + ".csv.gz")
    if not os.path.exists(bk):
        shutil.copy2(src, bk)
    n = 0; changed = 0
    tmp = src + ".repair.tmp"
    with gzip.open(bk, "rt") as fi, gzip.open(tmp, "wt", newline="") as fo:
        w = csv.writer(fo)
        for row in csv.reader(fi):
            if not row or row[0] == "timestamp":
                w.writerow(row); continue
            n += 1
            if row[0][:10] < fx["before"]:
                row = [row[0]] + [f"{float(x) / fx['price_div']:.4f}" for x in row[1:5]] + [f"{float(row[5]) * fx['vol_mul']:.0f}"]
                changed += 1
            w.writerow(row)
    os.replace(tmp, src)
    log[s] = {**fx, "rows": n, "rows_adjusted": changed, "backup": bk}
    print(s, "rows", n, "adjusted", changed)
json.dump(log, open(MARK, "w"), indent=2)
