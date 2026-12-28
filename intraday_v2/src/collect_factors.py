#!/usr/bin/env python3
"""Collect free, point-in-time factor datasets for WealthNest Intraday v2.

Sources (all free, no credentials, no paid subscriptions):
1. Yahoo Finance v8 chart API (2015-01-01 to 2026-12-23):
   - ^INDIAVIX, ^GSPC, ^IXIC, BZ=F, INR=X, ^TNX, ^NSEI
2. NSE India public API (2016-10-01 to 2026-12-23) for the 15 equities in the 1m archive:
   - corporate-announcements (exact broadcast timestamp an_dt)
   - corporate-board-meetings (bm_date, bm_purpose, bm_desc, bm_timestamp)
   - corporates-corporateActions (exDate, subject)
   - fiidiiTradeReact (latest trading session FII/DII cash flows)
3. Known India macro calendar dates (Union Budget days, RBI MPC policy days, General Election result days).
"""
import csv
import datetime
import json
import os
import time
import requests

OUT_DIR = "/workspace/wealthnest-intraday-v2/data"
os.makedirs(OUT_DIR, exist_ok=True)

SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY",
    "SBIN", "BHARTIARTL", "ITC", "LT", "AXISBANK",
    "KOTAKBANK", "BAJFINANCE", "MARUTI", "SUNPHARMA", "TATASTEEL",
]

YF_SERIES = {
    "INDIAVIX": "^INDIAVIX",
    "SP500": "^GSPC",
    "NASDAQ": "^IXIC",
    "BRENT": "BZ=F",
    "USDINR": "INR=X",
    "US10Y": "^TNX",
    "NIFTY50": "^NSEI",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://www.nseindia.com/",
}

manifest = {
    "collected_at_ist": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S IST"),
    "yahoo_finance": {},
    "nse_announcements": {},
    "nse_board_meetings": {},
    "nse_corporate_actions": {},
    "nse_fiidii_latest": {},
    "unavailable": {
        "nse_historical_bulk_deals": "HTTP 503 Service Unavailable on https://www.nseindia.com/api/historical/bulk-deals",
        "nse_historical_fiidii_series": "NSE public fiidiiTradeReact returns only the latest trading day; multi-year daily FII/DII archive not exposed on free NSE JSON endpoint",
    },
}

# 1. Yahoo Finance daily series
print("Downloading Yahoo Finance series...")
yf_by_date = {}  # date_str -> {col: val}
for name, ticker in YF_SERIES.items():
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?period1=1420070400&period2=1798761600&interval=1d"
    r = requests.get(url, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=20)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    ts = res.get("timestamp", [])
    q = res["indicators"]["quote"][0]
    closes = q.get("close", [])
    opens = q.get("open", [])
    highs = q.get("high", [])
    lows = q.get("low", [])
    rows = 0
    dates = []
    for i, t in enumerate(ts):
        c = closes[i] if i < len(closes) else None
        if c is None:
            continue
        d = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d")
        dates.append(d)
        rec = yf_by_date.setdefault(d, {"date": d})
        rec[f"{name}_open"] = round(float(opens[i]), 4) if opens[i] is not None else ""
        rec[f"{name}_high"] = round(float(highs[i]), 4) if highs[i] is not None else ""
        rec[f"{name}_low"] = round(float(lows[i]), 4) if lows[i] is not None else ""
        rec[f"{name}_close"] = round(float(c), 4)
        rows += 1
    manifest["yahoo_finance"][name] = {
        "ticker": ticker,
        "rows": rows,
        "start": min(dates) if dates else None,
        "end": max(dates) if dates else None,
    }
    print(f"  {name} ({ticker}): {rows} rows ({min(dates)} to {max(dates)})")

all_cols = ["date"] + [f"{n}_{f}" for n in YF_SERIES for f in ("open", "high", "low", "close")]
with open(os.path.join(OUT_DIR, "global_macro_daily.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=all_cols)
    w.writeheader()
    for d in sorted(yf_by_date.keys()):
        w.writerow(yf_by_date[d])

# 2. Latest FII/DII from NSE
print("Fetching latest NSE FII/DII...")
try:
    r = requests.get("https://www.nseindia.com/api/fiidiiTradeReact", headers=HEADERS, timeout=15)
    if r.status_code == 200:
        fiidii = r.json()
        with open(os.path.join(OUT_DIR, "nse_fiidii_latest.json"), "w") as f:
            json.dump(fiidii, f, indent=2)
        manifest["nse_fiidii_latest"] = {"status": "ok", "rows": len(fiidii), "data": fiidii}
        print("  FII/DII latest:", fiidii)
except Exception as e:
    manifest["nse_fiidii_latest"] = {"status": f"error: {e}"}

# 3. NSE Corporate Board Meetings & Corporate Actions (2016-01-01 to 2026-12-23)
print("Fetching NSE board meetings & corporate actions for 15 symbols...")
all_bm = []
all_ca = []
sess = requests.Session()
sess.headers.update(HEADERS)

for sym in SYMBOLS:
    # Board meetings
    bm_url = f"https://www.nseindia.com/api/corporate-board-meetings?index=equities&symbol={sym}&from_date=01-01-2016&to_date=23-12-2026"
    try:
        r = sess.get(bm_url, timeout=20)
        if r.status_code == 200:
            items = r.json()
            for it in items:
                all_bm.append({
                    "symbol": sym,
                    "bm_date": it.get("bm_date", ""),
                    "bm_timestamp": it.get("bm_timestamp", ""),
                    "bm_purpose": it.get("bm_purpose", ""),
                    "bm_desc": (it.get("bm_desc") or "").replace("\n", " ").strip(),
                })
            manifest["nse_board_meetings"][sym] = len(items)
        else:
            manifest["nse_board_meetings"][sym] = f"HTTP {r.status_code}"
    except Exception as e:
        manifest["nse_board_meetings"][sym] = f"ERR {e}"
    time.sleep(0.15)

    # Corporate actions
    ca_url = f"https://www.nseindia.com/api/corporates-corporateActions?index=equities&symbol={sym}&from_date=01-01-2016&to_date=23-12-2026"
    try:
        r = sess.get(ca_url, timeout=20)
        if r.status_code == 200:
            items = r.json()
            for it in items:
                all_ca.append({
                    "symbol": sym,
                    "exDate": it.get("exDate", ""),
                    "subject": (it.get("subject") or "").replace("\n", " ").strip(),
                    "faceVal": it.get("faceVal", ""),
                })
            manifest["nse_corporate_actions"][sym] = len(items)
        else:
            manifest["nse_corporate_actions"][sym] = f"HTTP {r.status_code}"
    except Exception as e:
        manifest["nse_corporate_actions"][sym] = f"ERR {e}"
    time.sleep(0.15)

with open(os.path.join(OUT_DIR, "nse_board_meetings.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["symbol", "bm_date", "bm_timestamp", "bm_purpose", "bm_desc"])
    w.writeheader()
    w.writerows(all_bm)

with open(os.path.join(OUT_DIR, "nse_corporate_actions.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["symbol", "exDate", "subject", "faceVal"])
    w.writeheader()
    w.writerows(all_ca)

print(f"  Total board meetings: {len(all_bm)}, corporate actions: {len(all_ca)}")

# 4. NSE Corporate Announcements (chunked by 2-year windows across 2016-2026 to avoid truncation)
print("Fetching NSE corporate announcements (point-in-time timestamps) for 15 symbols...")
all_ann = []
windows = [
    ("01-10-2016", "31-12-2018"),
    ("01-01-2019", "31-12-2020"),
    ("01-01-2021", "31-12-2022"),
    ("01-01-2023", "31-12-2024"),
    ("01-01-2025", "23-12-2026"),
]
for sym in SYMBOLS:
    sym_count = 0
    seen = set()
    for fd, td in windows:
        url = f"https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={sym}&from_date={fd}&to_date={td}"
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
                    all_ann.append({
                        "symbol": sym,
                        "an_dt": an_dt,
                        "desc": desc,
                        "text": text[:400],
                    })
                    sym_count += 1
        except Exception as e:
            print(f"  WARN {sym} {fd}-{td}: {e}")
        time.sleep(0.12)
    manifest["nse_announcements"][sym] = sym_count
    print(f"  {sym}: {sym_count} announcements")

with open(os.path.join(OUT_DIR, "nse_announcements.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["symbol", "an_dt", "desc", "text"])
    w.writeheader()
    w.writerows(all_ann)

# 5. India Macro Calendar (verifiable Union Budget, General Election result days)
macro_events = [
    # Union Budget presentation dates (announced 11:00 IST in Parliament)
    {"date": "2017-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2018-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2019-02-01", "event": "UNION_BUDGET_INTERIM", "time_ist": "11:00"},
    {"date": "2019-07-05", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2020-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2021-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2022-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2023-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2024-02-01", "event": "UNION_BUDGET_INTERIM", "time_ist": "11:00"},
    {"date": "2024-07-23", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2025-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    {"date": "2026-02-01", "event": "UNION_BUDGET", "time_ist": "11:00"},
    # Lok Sabha General Election Counting Days
    {"date": "2019-05-23", "event": "LOK_SABHA_ELECTION_RESULTS", "time_ist": "08:00"},
    {"date": "2024-06-04", "event": "LOK_SABHA_ELECTION_RESULTS", "time_ist": "08:00"},
]
with open(os.path.join(OUT_DIR, "india_macro_calendar.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["date", "event", "time_ist"])
    w.writeheader()
    w.writerows(macro_events)

manifest["india_macro_calendar"] = {"rows": len(macro_events), "note": "Verifiable Union Budget & Lok Sabha election result dates (2017-2026)"}

with open(os.path.join(OUT_DIR, "factor_manifest.json"), "w") as f:
    json.dump(manifest, f, indent=2)

print(f"DONE! Total announcements: {len(all_ann)}, board meetings: {len(all_bm)}, corporate actions: {len(all_ca)}")
