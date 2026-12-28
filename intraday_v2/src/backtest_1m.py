#!/usr/bin/env python3
"""WealthNest Intraday v2 — Point-in-Time 1-Minute After-Cost Backtester.

Runs 10 pre-declared intraday rules across 15 liquid Nifty 50 equities + NIFTY 50
(Oct 2016 - Dec 2026) using the 1-minute archive and free point-in-time factors.

HARD CONSTRAINTS:
- Paper simulation only. Zero leverage, 100% cash-backed within INR 25,000.
- Hard daily loss limit: 1% / INR 250.
- Mandatory same-day square-off by 15:15 IST.
- Entry signal at minute m -> fill at minute m+1 open + execution drag (no lookahead).
- Validation gate UNCHANGED: train 2016-2021, holdout 2022+, holdout PF > 1.30,
  max DD >= -25%, >= 30 trades, >= 60% walk-forward positive, DSR >= 0.95 (824 + 10 = 834 trials).
"""
from __future__ import annotations
import gzip
import json
import os
import sys
import time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from costs import REALISTIC_INTRADAY, ZERO_BROKERAGE_INTRADAY, round_trip_pnl, IntradayCostSchedule
from factors import PointInTimeFactors
from validation import PRIOR_TRIALS, compute_metrics, evaluate_gate

ARCHIVE_DIR = "/workspace/wealthnest-data/smartapi_1m"
OUT_DIR = "/workspace/wealthnest-intraday-v2/artifacts"
os.makedirs(OUT_DIR, exist_ok=True)

SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY",
    "SBIN", "BHARTIARTL", "ITC", "LT", "AXISBANK",
    "KOTAKBANK", "BAJFINANCE", "MARUTI", "SUNPHARMA", "TATASTEEL",
]

RULE_NAMES = [
    "R01_ORB15_VOL_VIX",
    "R02_ORB30_GLOBAL_TAILWIND",
    "R03_VWAP_PULLBACK_TREND",
    "R04_GAP_AND_GO_GLOBAL",
    "R05_GAP_FADE_OVEREXTENDED",
    "R06_RS_DOWN_MARKET",
    "R07_POST_ANN_MOMENTUM",
    "R08_BOARD_MEETING_DRIFT",
    "R09_AFTERNOON_BREAKOUT_TOD",
    "R10_DESK_CONFLUENCE_CHIEF",
]

EXIT_MIN = 360  # 15:15 IST (09:15 + 360 min)
TOTAL_TRIALS = PRIOR_TRIALS + len(RULE_NAMES)  # 824 + 10 = 834


def iter_days_1m(filepath: str, min_date: str = "2016-10-01"):
    """Stream a 1m .csv.gz file, yielding (date_str, o, h, l, c, v, valid) arrays of len 375."""
    cur_date = None
    o = np.zeros(375, dtype=np.float64)
    h = np.zeros(375, dtype=np.float64)
    l = np.zeros(375, dtype=np.float64)
    c = np.zeros(375, dtype=np.float64)
    v = np.zeros(375, dtype=np.float64)
    valid = np.zeros(375, dtype=np.bool_)

    with gzip.open(filepath, "rt", encoding="ascii", errors="ignore") as f:
        header = f.readline()
        for line in f:
            if len(line) < 25:
                continue
            d = line[:10]
            if d < min_date:
                continue
            if d != cur_date:
                if cur_date is not None and valid.any():
                    yield cur_date, o, h, l, c, v, valid
                cur_date = d
                o = np.zeros(375, dtype=np.float64)
                h = np.zeros(375, dtype=np.float64)
                l = np.zeros(375, dtype=np.float64)
                c = np.zeros(375, dtype=np.float64)
                v = np.zeros(375, dtype=np.float64)
                valid = np.zeros(375, dtype=np.bool_)
            # Fast time parse: YYYY-MM-DDTHH:MM:SS+05:30
            hh = (ord(line[11]) - 48) * 10 + (ord(line[12]) - 48)
            mm = (ord(line[14]) - 48) * 10 + (ord(line[15]) - 48)
            idx = hh * 60 + mm - 555  # 09:15 = 555
            if 0 <= idx < 375:
                parts = line.split(",")
                if len(parts) >= 6:
                    try:
                        o[idx] = float(parts[1])
                        h[idx] = float(parts[2])
                        l[idx] = float(parts[3])
                        c[idx] = float(parts[4])
                        v[idx] = float(parts[5])
                        valid[idx] = True
                    except ValueError:
                        pass
    if cur_date is not None and valid.any():
        yield cur_date, o, h, l, c, v, valid


def forward_fill_day(o, h, l, c, v, valid):
    """Fill occasional missing 1m bars conservatively with previous close and 0 volume."""
    if valid.all():
        return o, h, l, c, v
    last_c = 0.0
    for i in range(375):
        if valid[i] and c[i] > 0:
            last_c = c[i]
        elif last_c > 0:
            o[i] = h[i] = l[i] = c[i] = last_c
            v[i] = 0.0
    return o, h, l, c, v


def simulate_exit(o, h, l, c, valid, entry_min: int, stop_px: float, target_px: float | None):
    """Simulate causal bar-by-bar exit from entry_min+1 through EXIT_MIN (15:15 IST)."""
    # Entry happens at o[entry_min] (which is already signal_min + 1)
    # Check stop/target starting from entry_min itself (conservative: intrabar stop on entry bar)
    for k in range(entry_min, EXIT_MIN + 1):
        if not valid[k] and c[k] <= 0:
            continue
        # Conservative tie-break: stop checked before target
        if l[k] <= stop_px:
            # If bar opened below stop, fill at bar open
            exit_px = o[k] if o[k] < stop_px else stop_px
            return k, exit_px, "STOP"
        if target_px is not None and h[k] >= target_px:
            exit_px = o[k] if o[k] > target_px else target_px
            return k, exit_px, "TARGET"
    # Mandatory square-off at 15:15 IST
    exit_px = c[EXIT_MIN] if c[EXIT_MIN] > 0 else c[np.where(c > 0)[0][-1]]
    return EXIT_MIN, exit_px, "EOD_1515"


def load_nifty_reference():
    """Load NIFTY 50 1m bars from 2016-10-01 onward into compact per-day dict."""
    print("Loading NIFTY_50 1m reference...")
    t0 = time.time()
    nifty_days = {}
    dates_list = []
    for d, o, h, l, c, v, valid in iter_days_1m(os.path.join(ARCHIVE_DIR, "NIFTY_50.csv.gz"), "2016-10-01"):
        o, h, l, c, v = forward_fill_day(o, h, l, c, v, valid)
        if o[0] <= 0:
            continue
        # Intraday return from open & causal TWAP
        ret = (c / o[0]) - 1.0
        twap = np.cumsum(c) / np.arange(1, 376, dtype=np.float64)
        nifty_days[d] = (ret.astype(np.float32), (c > twap))
        dates_list.append(d)
    print(f"  NIFTY_50 loaded: {len(dates_list)} trading days in {time.time()-t0:.1f}s")
    return nifty_days, dates_list


def run_all_rules():
    t_start = time.time()
    nifty_days, trading_days = load_nifty_reference()
    day_to_idx = {d: i for i, d in enumerate(trading_days)}
    n_days = len(trading_days)

    print("Loading point-in-time factors...")
    pit = PointInTimeFactors()
    pit.index_announcements_for_trading_days(trading_days)
    pre_open_by_day = {d: pit.get_pre_open_context(d) for d in trading_days}

    # Cross-sectional breadth trackers for R10 (updated causally at each minute)
    above_vwap_count = np.zeros((n_days, 375), dtype=np.uint8)
    valid_stock_count = np.zeros((n_days, 375), dtype=np.uint8)

    candidates: dict[str, list[dict]] = {r: [] for r in RULE_NAMES}

    def add_cand(rule: str, d: str, sig_m: int, sym: str, o, h, l, c, valid, stop_px: float, target_px: float | None, score: float):
        entry_m = sig_m + 1
        if entry_m >= EXIT_MIN - 2:
            return
        raw_entry = float(o[entry_m])
        if raw_entry <= 0 or stop_px >= raw_entry:
            return
        # Cap stop distance to at least 0.25% so noise doesn't trigger instant zero-distance stop
        if (raw_entry - stop_px) / raw_entry < 0.0025:
            stop_px = raw_entry * 0.9975
        exit_m, raw_exit, reason = simulate_exit(o, h, l, c, valid, entry_m, stop_px, target_px)
        candidates[rule].append({
            "date": d,
            "sig_min": sig_m,
            "entry_min": entry_m,
            "exit_min": exit_m,
            "symbol": sym,
            "raw_entry": raw_entry,
            "stop_px": float(stop_px),
            "target_px": float(target_px) if target_px is not None else None,
            "raw_exit": float(raw_exit),
            "exit_reason": reason,
            "score": float(score),
        })

    for si, sym in enumerate(SYMBOLS):
        ts0 = time.time()
        fpath = os.path.join(ARCHIVE_DIR, f"{sym}.csv.gz")
        prev_close = None
        vol15_hist: list[float] = []

        for d, o, h, l, c, v, valid in iter_days_1m(fpath, "2016-10-01"):
            d_idx = day_to_idx.get(d)
            if d_idx is None:
                continue
            o, h, l, c, v = forward_fill_day(o, h, l, c, v, valid)
            if o[0] <= 0 or c[EXIT_MIN] <= 0:
                continue

            # Causal intraday VWAP
            tp = (h + l + c) / 3.0
            cum_v = np.cumsum(v)
            cum_pv = np.cumsum(tp * v)
            vwap = np.where(cum_v > 0, cum_pv / np.where(cum_v > 0, cum_v, 1.0), c)

            # Update cross-sectional breadth
            above_vwap_count[d_idx] += (c > vwap)
            valid_stock_count[d_idx] += 1

            # Nifty reference & pre-open PIT context
            n_ret, n_above_twap = nifty_days[d]
            ctx = pre_open_by_day[d]
            vix = ctx["vix"]
            sp_ret = ctx["sp500_ret"]
            brent_ret = ctx["brent_ret"]
            usdinr_ret = ctx["usdinr_ret"]

            # Stock pre-open & opening-range stats (strictly causal)
            gap = ((o[0] / prev_close) - 1.0) if (prev_close and prev_close > 0) else 0.0
            vol15 = float(v[:15].sum())
            avg_vol15 = (sum(vol15_hist[-20:]) / len(vol15_hist[-20:])) if len(vol15_hist) >= 5 else None
            vol15_ratio = (vol15 / avg_vol15) if (avg_vol15 and avg_vol15 > 0) else 1.0

            orb15_hi = float(h[:15].max())
            orb15_lo = float(l[:15].min())
            orb30_hi = float(h[:30].max())
            morning_hi = float(h[:255].max())  # 09:15..13:29 (255 mins)

            ann_list = pit.has_overnight_material_ann(sym, d)
            bm_list = pit.has_board_meeting(sym, d)

            # --- R01: 15m ORB + Vol Surge (>1.5x) + Calm VIX (<20) + Nifty > 0 ---
            if vix is not None and vix < 20.0 and vol15_ratio > 1.5:
                for m in range(15, 136):  # 09:30..11:30
                    if c[m] > orb15_hi and n_ret[m] > 0.0 and c[m] > vwap[m]:
                        stop = max(orb15_lo, c[m] * 0.990)
                        add_cand("R01_ORB15_VOL_VIX", d, m, sym, o, h, l, c, valid, stop, None, vol15_ratio)
                        break

            # --- R02: 30m ORB + Positive US Close (SP500 > +0.3%) + Above VWAP ---
            if sp_ret is not None and sp_ret > 0.003:
                for m in range(30, 166):  # 09:45..12:00
                    if c[m] > orb30_hi and c[m] > vwap[m]:
                        stop = c[m] * 0.992
                        add_cand("R02_ORB30_GLOBAL_TAILWIND", d, m, sym, o, h, l, c, valid, stop, None, sp_ret)
                        break

            # --- R03: Mid-Morning VWAP Pullback in Uptrend (10:00..13:30) ---
            touched_vwap = False
            for m in range(45, 256):  # 10:00..13:30
                ret_open = (c[m] / o[0]) - 1.0
                if not touched_vwap:
                    if ret_open > 0.005 and abs(l[m] - vwap[m]) / vwap[m] <= 0.0015:
                        touched_vwap = True
                else:
                    if c[m] > vwap[m] and c[m] > o[m] and n_above_twap[m] and v[m] > v[m - 1]:
                        stop = c[m] * 0.993
                        target = c[m] * 1.014
                        add_cand("R03_VWAP_PULLBACK_TREND", d, m, sym, o, h, l, c, valid, stop, target, ret_open)
                        break

            # --- R04: Gap-and-Go (+0.8%..+3.0%) + US > 0 + No Oil Shock (Brent < +2.5%) ---
            if (0.008 <= gap <= 0.030) and (sp_ret is not None and sp_ret > 0.0) and (brent_ret is None or brent_ret < 0.025):
                if c[14] > orb15_lo:
                    for m in range(15, 76):  # 09:30..10:30
                        if c[m] > orb15_hi and c[m] > vwap[m]:
                            stop = max(orb15_lo, c[m] * 0.990)
                            add_cand("R04_GAP_AND_GO_GLOBAL", d, m, sym, o, h, l, c, valid, stop, None, gap)
                            break

            # --- R05: Gap-Down Fade (-1.5%..-4.0%, no overnight ann, VWAP reclaim 09:45..11:30, VIX < 22) ---
            if (-0.040 <= gap <= -0.015) and (not ann_list) and (vix is not None and vix < 22.0) and prev_close:
                for m in range(30, 136):  # 09:45..11:30
                    if c[m - 1] <= vwap[m - 1] and c[m] > vwap[m]:
                        day_lo = float(l[:m + 1].min())
                        stop = max(day_lo, c[m] * 0.990)
                        target = prev_close
                        if target > c[m] * 1.004:
                            add_cand("R05_GAP_FADE_OVEREXTENDED", d, m, sym, o, h, l, c, valid, stop, target, -gap)
                        break

            # --- R06: Relative Strength on Down-Market Days (10:00..13:00) ---
            run_hi = float(h[:45].max())
            for m in range(45, 226):  # 10:00..13:00
                ret_open = (c[m] / o[0]) - 1.0
                if n_ret[m] <= -0.004 and ret_open >= 0.005 and c[m] > vwap[m] and c[m] > run_hi:
                    stop = c[m] * 0.992
                    add_cand("R06_RS_DOWN_MARKET", d, m, sym, o, h, l, c, valid, stop, None, ret_open - n_ret[m])
                    break
                if h[m] > run_hi:
                    run_hi = float(h[m])

            # --- R07: Post-Announcement Momentum (Point-in-Time overnight material NSE filing) ---
            if ann_list:
                if c[14] > o[0] * 1.005 and c[14] > vwap[14]:
                    stop = max(orb15_lo, c[14] * 0.990)
                    add_cand("R07_POST_ANN_MOMENTUM", d, 14, sym, o, h, l, c, valid, stop, None, (c[14] / o[0]) - 1.0)

            # --- R08: Board Meeting Day Breakout (PIT bm_timestamp < 09:15) ---
            if bm_list:
                for m in range(15, 136):
                    if c[m] > orb15_hi and c[m] > vwap[m]:
                        stop = c[m] * 0.992
                        add_cand("R08_BOARD_MEETING_DRIFT", d, m, sym, o, h, l, c, valid, stop, None, (c[m] / o[0]) - 1.0)
                        break

            # --- R09: Afternoon Time-of-Day Breakout (13:30..14:30 above morning high) ---
            for m in range(255, 316):  # 13:30..14:30
                if c[m] > morning_hi and c[m] > vwap[m] and n_ret[m] > 0.0:
                    stop = c[m] * 0.994
                    add_cand("R09_AFTERNOON_BREAKOUT_TOD", d, m, sym, o, h, l, c, valid, stop, None, (c[m] / morning_hi) - 1.0)
                    break

            # --- R10: Six-Role Desk Confluence (breadth >= 60% checked after all 15 stocks loaded) ---
            global_ok = (
                (sp_ret is not None and sp_ret > 0.002)
                and (brent_ret is None or brent_ret < 0.020)
                and (usdinr_ret is None or usdinr_ret <= 0.003)
            )
            events_ok = bool(ann_list) or global_ok
            vix_ok = (vix is not None and vix < 20.0)
            if events_ok and vix_ok:
                for m in range(15, 196):  # 09:30..12:30
                    rs = ((c[m] / o[0]) - 1.0) - float(n_ret[m])
                    if c[m] > orb15_hi and c[m] > vwap[m] and rs > 0.003:
                        stop = max(orb15_lo, c[m] * 0.992)
                        target = c[m] * 1.015
                        add_cand("R10_DESK_CONFLUENCE_CHIEF", d, m, sym, o, h, l, c, valid, stop, target, rs)
                        break

            # Update strictly causal rolling state AFTER day finishes
            prev_close = float(c[EXIT_MIN])
            vol15_hist.append(vol15)

        print(f"  [{si+1:2d}/15] {sym:10s} scanned in {time.time()-ts0:.1f}s")

    # Apply causal intraday breadth filter (>= 60% of stocks above VWAP at signal minute) to R10
    r10_raw = candidates["R10_DESK_CONFLUENCE_CHIEF"]
    r10_filtered = []
    for tr in r10_raw:
        di = day_to_idx[tr["date"]]
        sm = tr["sig_min"]
        vc = int(valid_stock_count[di, sm])
        if vc >= 10 and (int(above_vwap_count[di, sm]) / vc) >= 0.60:
            r10_filtered.append(tr)
    candidates["R10_DESK_CONFLUENCE_CHIEF"] = r10_filtered
    print(f"R10 breadth filter: {len(r10_raw)} -> {len(r10_filtered)} candidates")

    # Simulate INR 25,000 portfolio per rule (Train 2016-2021, Holdout 2022+)
    def simulate_portfolio(cands: list[dict], sched: IntradayCostSchedule, start_date: str, end_date: str) -> list[dict]:
        sub = [x for x in cands if start_date <= x["date"] <= end_date]
        sub.sort(key=lambda x: (x["date"], x["entry_min"], -x["score"], x["symbol"]))
        equity = 25000.0
        closed = []
        cur_day = None
        daily_pnl = 0.0
        busy_until = -1
        for tr in sub:
            if tr["date"] != cur_day:
                cur_day = tr["date"]
                daily_pnl = 0.0
                busy_until = -1
            # Hard 1% / INR 250 daily loss limit
            if daily_pnl <= -250.0:
                continue
            # Max 1 concurrent position
            if tr["entry_min"] <= busy_until:
                continue
            raw_entry = tr["raw_entry"]
            stop_px = tr["stop_px"]
            # 100% cash-backed within min(equity, 25000) — no leverage, no compounding beyond 25k cap for fair comparison?
            # Wait: allow equity up to current cash (no borrowing), capped at cash available
            cash_budget = min(equity, 25000.0) if equity > 0 else 0.0
            if cash_budget < raw_entry * 1.005:
                continue
            qty_cash = int(cash_budget // (raw_entry * 1.003))
            # Risk cap: worst-case stop + cost <= INR 250
            risk_per_share = (raw_entry - stop_px) + raw_entry * 0.0025
            qty_risk = int(250.0 // risk_per_share) if risk_per_share > 0 else 0
            qty = min(qty_cash, qty_risk)
            if qty < 1:
                continue
            pnl = round_trip_pnl(raw_entry, tr["raw_exit"], qty, sched)
            equity += pnl["net_pnl"]
            daily_pnl += pnl["net_pnl"]
            busy_until = tr["exit_min"]
            closed.append({
                "date": tr["date"],
                "symbol": tr["symbol"],
                "entry_min": tr["entry_min"],
                "exit_min": tr["exit_min"],
                "qty": qty,
                "raw_entry": raw_entry,
                "raw_exit": tr["raw_exit"],
                "exit_reason": tr["exit_reason"],
                "gross_pnl": round(pnl["gross_pnl"], 2),
                "total_cost": round(pnl["total_cost"], 2),
                "net_pnl": round(pnl["net_pnl"], 2),
            })
        return closed

    results = {
        "generated_at_ist": time.strftime("%Y-%m-%d %H:%M:%S IST"),
        "paper_capital_inr": 25000.0,
        "daily_loss_limit_inr": 250.0,
        "prior_trials": PRIOR_TRIALS,
        "new_trials": len(RULE_NAMES),
        "total_trials": TOTAL_TRIALS,
        "train_window": "2016-10-03 to 2021-12-31",
        "holdout_window": "2022-01-01 to 2026-12-02",
        "rules": {},
    }

    for rname in RULE_NAMES:
        tr_real = simulate_portfolio(candidates[rname], REALISTIC_INTRADAY, "2016-10-01", "2021-12-31")
        ho_real = simulate_portfolio(candidates[rname], REALISTIC_INTRADAY, "2022-01-01", "2026-12-31")
        ho_zero = simulate_portfolio(candidates[rname], ZERO_BROKERAGE_INTRADAY, "2022-01-01", "2026-12-31")

        m_tr = compute_metrics(tr_real, 25000.0, TOTAL_TRIALS)
        m_ho = compute_metrics(ho_real, 25000.0, TOTAL_TRIALS)
        m_ho_zero = compute_metrics(ho_zero, 25000.0, TOTAL_TRIALS)
        gate_real = evaluate_gate(m_ho)
        gate_zero = evaluate_gate(m_ho_zero)

        results["rules"][rname] = {
            "train_realistic": m_tr,
            "holdout_realistic": m_ho,
            "holdout_zero_brokerage": m_ho_zero,
            "gate_realistic": gate_real,
            "gate_zero_brokerage": gate_zero,
        }
        status = "PASS" if gate_real["passed"] else "FAIL"
        print(
            f"{rname:28s} | TR n={m_tr['trades']:4d} PF={m_tr['profit_factor']:5.2f} Net={m_tr['net_pnl']:8.1f} | "
            f"HO n={m_ho['trades']:4d} WR={m_ho['win_rate']*100:4.1f}% PF={m_ho['profit_factor']:5.2f} "
            f"DD={m_ho['max_drawdown']*100:5.1f}% WF={m_ho['wf_pos_share']*100:4.0f}% DSR={m_ho['deflated_sharpe']:.3f} -> {status}"
        )

    out_json = os.path.join(OUT_DIR, "backtest_results.json")
    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved {out_json} in {time.time()-t_start:.1f}s")


if __name__ == "__main__":
    run_all_rules()
