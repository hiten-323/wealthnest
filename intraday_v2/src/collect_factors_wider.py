#!/usr/bin/env python3
"""Collect NSE announcements, board meetings, and corporate actions for the 15 wider higher-vol NSE stocks
and merge (deduplicated) into /workspace/wealthnest-intraday-v2/data/nse_*.csv."""
import csv
import datetime
import json
import os
import time
import requests

OUT_DIR = "/workspace/wealthnest-intraday-v2/data"
WIDER_SYMBOLS = [
    "ADANIENT", "ADANIPORTS", "BANKBARODA", "BEL", "BHEL",
    "CANBK", "DLF", "HINDALCO", "INDUSINDBK", "JINDALSTEL",
    "JSWSTEEL", "PFC", "PNB", "RECLTD", "VEDL",
]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://www.nseindia.com/",
}

sess = requests.Session()
sess.headers.update(HEADERS)
# Warm up NSE cookies
try:
    sess.get("https://www.nseindia.com/", timeout=15)
except Exception:
    pass

manifest = {
    "collected_at_ist": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
    "wider_symbols": WIDER_SYMBOLS,
    "nse_board_meetings": {},
    "nse_corporate_actions": {},
    "nse_announcements": {},
}

new_bm, new_ca, new_ann = [], [], []

print("Fetching NSE board meetings & corporate actions for 15 wider symbols...", flush=True)
for sym in WIDER_SYMBOLS:
    for kind, url, bucket, mkey in [
        ("bm", f"https://www.nseindia.com/api/corporate-board-meetings?index=equities&symbol={sym}&from_date=01-01-2016&to_date=23-12-2026", new_bm, "nse_board_meetings"),
        ("ca", f"https://www.nseindia.com/api/corporates-corporateActions?index=equities&symbol={sym}&from_date=01-01-2016&to_date=23-12-2026", new_ca, "nse_corporate_actions"),
    ]:
        ok = False
        for attempt in range(3):
            try:
                r = sess.get(url, timeout=20)
                if r.status_code == 200:
                    items = r.json()
                    for it in items:
                        if kind == "bm":
                            bucket.append({
                                "symbol": sym,
                                "bm_date": it.get("bm_date", ""),
                                "bm_timestamp": it.get("bm_timestamp", ""),
                                "bm_purpose": it.get("bm_purpose", ""),
                                "bm_desc": (it.get("bm_desc") or "").replace("\n", " ").strip(),
                            })
                        else:
                            bucket.append({
                                "symbol": sym,
                                "exDate": it.get("exDate", ""),
                                "subject": (it.get("subject") or "").replace("\n", " ").strip(),
                                "faceVal": it.get("faceVal", ""),
                            })
                    manifest[mkey][sym] = len(items)
                    ok = True
                    break
                time.sleep(0.5 * (attempt + 1))
            except Exception as e:
                manifest[mkey][sym] = f"ERR {e}"
                time.sleep(0.5 * (attempt + 1))
        if not ok and sym not in manifest[mkey]:
            manifest[mkey][sym] = "FAILED"
        time.sleep(0.15)

windows = [
    ("01-10-2016", "31-12-2018"),
    ("01-01-2019", "31-12-2020"),
    ("01-01-2021", "31-12-2022"),
    ("01-01-2023", "31-12-2024"),
    ("01-01-2025", "23-12-2026"),
]
print("Fetching NSE corporate announcements for 15 wider symbols...", flush=True)
for sym in WIDER_SYMBOLS:
    sym_count = 0
    seen = set()
    for fd, td in windows:
        url = f"https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={sym}&from_date={fd}&to_date={td}"
        for attempt in range(3):
            try:
                r = sess.get(url, timeout=25)
                if r.status_code == 200:
                    items = r.json()
                    for it in items:
                        an_dt = (it.get("an_dt") or "").strip()
                        desc = (it.get("desc") or "").replace("\n", " ").strip()
                        text = (it.get("attchmntText") or "").replace("\n", " ").strip()
                        key = (sym, an_dt, desc)
                        if key in seen:
                            continue
                        seen.add(key)
                        new_ann.append({"symbol": sym, "an_dt": an_dt, "desc": desc, "text": text[:400]})
                        sym_count += 1
                    break
                time.sleep(0.4 * (attempt + 1))
            except Exception:
                time.sleep(0.4 * (attempt + 1))
        time.sleep(0.12)
    manifest["nse_announcements"][sym] = sym_count
    print(f"  {sym:12s}: ann={sym_count}, bm={manifest['nse_board_meetings'].get(sym)}, ca={manifest['nse_corporate_actions'].get(sym)}", flush=True)

def merge_csv(filename: str, fieldnames: list[str], new_rows: list[dict], key_cols: tuple[str, ...]):
    path = os.path.join(OUT_DIR, filename)
    existing = []
    seen = set()
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                k = tuple(row.get(c, "") for c in key_cols)
                if k not in seen:
                    seen.add(k)
                    existing.append({c: row.get(c, "") for c in fieldnames})
    added = 0
    for row in new_rows:
        k = tuple(row.get(c, "") for c in key_cols)
        if k not in seen:
            seen.add(k)
            existing.append({c: row.get(c, "") for c in fieldnames})
            added += 1
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(existing)
    os.replace(tmp, path)
    return len(existing), added

tot_bm, add_bm = merge_csv("nse_board_meetings.csv", ["symbol", "bm_date", "bm_timestamp", "bm_purpose", "bm_desc"], new_bm, ("symbol", "bm_date", "bm_timestamp", "bm_purpose"))
tot_ca, add_ca = merge_csv("nse_corporate_actions.csv", ["symbol", "exDate", "subject", "faceVal"], new_ca, ("symbol", "exDate", "subject"))
tot_ann, add_ann = merge_csv("nse_announcements.csv", ["symbol", "an_dt", "desc", "text"], new_ann, ("symbol", "an_dt", "desc"))

manifest["totals_after_merge"] = {
    "announcements": {"total": tot_ann, "added": add_ann},
    "board_meetings": {"total": tot_bm, "added": add_bm},
    "corporate_actions": {"total": tot_ca, "added": add_ca},
}
with open(os.path.join(OUT_DIR, "factor_manifest_wider.json"), "w") as f:
    json.dump(manifest, f, indent=2)

print(f"MERGED DONE: ann=+{add_ann} (total {tot_ann}), bm=+{add_bm} (total {tot_bm}), ca=+{add_ca} (total {tot_ca})")
