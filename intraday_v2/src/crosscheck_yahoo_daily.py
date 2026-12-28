#!/usr/bin/env python3
"""Cross-check SmartAPI 1m daily closes against free Yahoo daily closes to find adjustment discontinuities."""
import datetime as dt, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest_1m import ARCHIVE_DIR, iter_days_1m, OUT_DIR
YDIR = "/workspace/wealthnest-intraday-v2/data/yahoo_daily_check"
syms = sys.argv[1:] or ["ADANIENT","ADANIPORTS","BANKBARODA","BEL","BHEL","CANBK","DLF","HINDALCO",
            "INDUSINDBK","JINDALSTEL","JSWSTEEL","PFC","PNB","RECLTD","VEDL"]
res = {}
for s in syms:
    p = os.path.join(ARCHIVE_DIR, s + ".csv.gz")
    yp = os.path.join(YDIR, s + ".json")
    if not os.path.exists(p) or not os.path.exists(yp):
        continue
    sm = {}
    for d, o, h, l, c, v, valid in iter_days_1m(p, "2016-10-01"):
        idx = np.where(valid & (c > 0))[0]
        if len(idx): sm[d] = float(c[idx[-1]])
    y = json.load(open(yp))["chart"]["result"][0]
    yc = {}
    for i, t in enumerate(y["timestamp"]):
        cl = y["indicators"]["quote"][0]["close"][i]
        if cl: yc[dt.datetime.fromtimestamp(t + 19800, dt.UTC).strftime("%Y-%m-%d")] = float(cl)
    common = sorted(set(sm) & set(yc))
    ratio = np.array([sm[d] / yc[d] for d in common])
    bad = []
    for i in range(1, len(common)):
        ch = ratio[i] / ratio[i - 1]
        if abs(ch - 1) > 0.08:
            bad.append({"date": common[i], "ratio_change": round(float(ch), 4),
                        "smartapi_prev_close": sm[common[i-1]], "smartapi_close": sm[common[i]],
                        "yahoo_prev_close": round(yc[common[i-1]], 2), "yahoo_close": round(yc[common[i]], 2)})
    res[s] = {"common_days": len(common), "ratio_median": round(float(np.median(ratio)), 4),
              "ratio_min": round(float(ratio.min()), 4), "ratio_max": round(float(ratio.max()), 4),
              "discontinuities": bad}
    print(f"{s:12s} common={len(common)} ratio med={np.median(ratio):.3f} min={ratio.min():.3f} max={ratio.max():.3f} discontinuities={[(b['date'], b['ratio_change']) for b in bad]}")
outp = os.path.join(OUT_DIR, "wider_yahoo_crosscheck.json")
old = json.load(open(outp)) if os.path.exists(outp) else {}
old.update(res)
json.dump(old, open(outp, "w"), indent=2)
