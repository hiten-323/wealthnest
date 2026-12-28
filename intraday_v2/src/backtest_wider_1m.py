#!/usr/bin/env python3
"""WealthNest Intraday v2 — Wider-Universe 1-Minute Backtester (R01..R10 unchanged + R11..R14 pre-declared).

Evaluates:
  A) Wider-15 higher-volatility NSE universe (14 rules)
  B) Combined-30 NSE universe (15 mega-caps + 15 higher-vol stocks, 14 rules)
Reports Gross (zero cost/slippage), Realistic After-Cost (INR 61.57 RT @ 25k), and Zero-Brokerage (INR 43.87 RT @ 25k).
Validation gate UNCHANGED; cumulative trials counted strictly (834 + 14 + 14 = 862).
"""
from __future__ import annotations
import json
import os
import sys
import time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from costs import REALISTIC_INTRADAY, ZERO_BROKERAGE_INTRADAY, GROSS_ZERO_COST, round_trip_pnl, IntradayCostSchedule
from factors import PointInTimeFactors
from validation import compute_metrics, evaluate_gate
from backtest_1m import (
    ARCHIVE_DIR, OUT_DIR, SYMBOLS as ORIG_15, EXIT_MIN,
    iter_days_1m, forward_fill_day, simulate_exit, load_nifty_reference,
)

WIDER_15 = [
    "ADANIENT", "ADANIPORTS", "BANKBARODA", "BEL", "BHEL",
    "CANBK", "DLF", "HINDALCO", "INDUSINDBK", "JINDALSTEL",
    "JSWSTEEL", "PFC", "PNB", "RECLTD", "VEDL",
]
ALL_30 = ORIG_15 + WIDER_15

RULES_14 = [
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
    "R11_HIGH_VOL_ORB15_WIDE_STOP",
    "R12_EVENT_GAP_ORB15_CONTINUATION",
    "R13_OPENING_RANGE_EXPANSION_RS",
    "R14_BOARD_MEETING_HIGH_VOL_ORB",
]

PRIOR_CUMULATIVE = 834
TOTAL_TRIALS = PRIOR_CUMULATIVE + len(RULES_14) * 2  # 834 + 28 = 862


def simulate_portfolio(
    rule_candidates: list[dict],
    sched: IntradayCostSchedule,
    start_date: str,
    end_date: str,
    initial_capital: float = 25000.0,
) -> list[dict]:
    cands = [c for c in rule_candidates if start_date <= c["date"] <= end_date]
    cands.sort(key=lambda x: (x["date"], x["entry_min"], -x["score"], x["symbol"]))

    equity = initial_capital
    closed = []
    cur_date = None
    daily_pnl = 0.0
    busy_until = -1
    is_gross = (sched.name == "gross_zero_cost_zero_slippage")

    for tr in cands:
        if tr["date"] != cur_date:
            cur_date = tr["date"]
            daily_pnl = 0.0
            busy_until = -1
        if daily_pnl <= -250.0:
            continue
        if tr["entry_min"] <= busy_until:
            continue
        raw_entry = tr["raw_entry"]
        stop_px = tr["stop_px"]
        cash_budget = min(equity, 25000.0) if equity > 0 else 0.0
        if cash_budget < raw_entry * (1.0 if is_gross else 1.005):
            continue
        qty_cash = int(cash_budget // (raw_entry * (1.0 if is_gross else 1.003)))
        risk_per_share = (raw_entry - stop_px) + (0.0 if is_gross else raw_entry * 0.0025)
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


def run_universe(label: str, symbols: list[str], nifty_days, trading_days, day_to_idx, pit, pre_open_by_day):
    t0 = time.time()
    n_days = len(trading_days)
    above_vwap_count = np.zeros((n_days, 375), dtype=np.uint8)
    valid_stock_count = np.zeros((n_days, 375), dtype=np.uint8)
    candidates: dict[str, list[dict]] = {r: [] for r in RULES_14}

    def add_cand(rule, d, sig_m, sym, o, h, l, c, valid, stop_px, target_px, score):
        entry_m = sig_m + 1
        if entry_m >= EXIT_MIN - 2:
            return
        raw_entry = float(o[entry_m])
        if raw_entry <= 0 or stop_px >= raw_entry:
            return
        if (raw_entry - stop_px) / raw_entry < 0.0025:
            stop_px = raw_entry * 0.9975
        exit_m, raw_exit, reason = simulate_exit(o, h, l, c, valid, entry_m, stop_px, target_px)
        candidates[rule].append({
            "date": d, "sig_min": sig_m, "entry_min": entry_m, "exit_min": exit_m,
            "symbol": sym, "raw_entry": raw_entry, "stop_px": float(stop_px),
            "target_px": float(target_px) if target_px is not None else None,
            "raw_exit": float(raw_exit), "exit_reason": reason, "score": float(score),
        })

    loaded_syms = []
    for sym in symbols:
        fpath = os.path.join(ARCHIVE_DIR, f"{sym}.csv.gz")
        if not os.path.exists(fpath):
            print(f"  WARN: missing {fpath}, skipping", flush=True)
            continue
        loaded_syms.append(sym)
        prev_close = None
        vol15_hist: list[float] = []
        for d, o, h, l, c, v, valid in iter_days_1m(fpath, "2016-10-01"):
            d_idx = day_to_idx.get(d)
            if d_idx is None:
                continue
            o, h, l, c, v = forward_fill_day(o, h, l, c, v, valid)
            if o[0] <= 0 or c[EXIT_MIN] <= 0:
                continue
            tp = (h + l + c) / 3.0
            cum_v = np.cumsum(v)
            cum_pv = np.cumsum(tp * v)
            vwap = np.where(cum_v > 0, cum_pv / np.where(cum_v > 0, cum_v, 1.0), c)
            above_vwap_count[d_idx] += (c > vwap)
            valid_stock_count[d_idx] += 1

            n_ret, n_above_twap = nifty_days[d]
            ctx = pre_open_by_day[d]
            vix, sp_ret, brent_ret, usdinr_ret = ctx["vix"], ctx["sp500_ret"], ctx["brent_ret"], ctx["usdinr_ret"]
            gap = ((o[0] / prev_close) - 1.0) if (prev_close and prev_close > 0) else 0.0
            vol15 = float(v[:15].sum())
            avg_vol15 = (sum(vol15_hist[-20:]) / len(vol15_hist[-20:])) if len(vol15_hist) >= 5 else None
            vol15_ratio = (vol15 / avg_vol15) if (avg_vol15 and avg_vol15 > 0) else 1.0
            orb15_hi, orb15_lo = float(h[:15].max()), float(l[:15].min())
            orb15_rng = (orb15_hi - orb15_lo) / o[0]
            orb30_hi = float(h[:30].max())
            morning_hi = float(h[:255].max())
            ann_list = pit.has_overnight_material_ann(sym, d)
            bm_list = pit.has_board_meeting(sym, d)

            # --- R01..R10 UNCHANGED ---
            if vix is not None and vix < 20.0 and vol15_ratio > 1.5:
                for m in range(15, 136):
                    if c[m] > orb15_hi and n_ret[m] > 0.0 and c[m] > vwap[m]:
                        add_cand("R01_ORB15_VOL_VIX", d, m, sym, o, h, l, c, valid, max(orb15_lo, c[m] * 0.990), None, vol15_ratio)
                        break

            if sp_ret is not None and sp_ret > 0.003:
                for m in range(30, 166):
                    if c[m] > orb30_hi and c[m] > vwap[m]:
                        add_cand("R02_ORB30_GLOBAL_TAILWIND", d, m, sym, o, h, l, c, valid, c[m] * 0.992, None, sp_ret)
                        break

            touched_vwap = False
            for m in range(45, 256):
                ret_open = (c[m] / o[0]) - 1.0
                if not touched_vwap:
                    if ret_open > 0.005 and abs(l[m] - vwap[m]) / vwap[m] <= 0.0015:
                        touched_vwap = True
                else:
                    if c[m] > vwap[m] and c[m] > o[m] and n_above_twap[m] and v[m] > v[m - 1]:
                        add_cand("R03_VWAP_PULLBACK_TREND", d, m, sym, o, h, l, c, valid, c[m] * 0.993, c[m] * 1.014, ret_open)
                        break

            if (0.008 <= gap <= 0.030) and (sp_ret is not None and sp_ret > 0.0) and (brent_ret is None or brent_ret < 0.025):
                if c[14] > orb15_lo:
                    for m in range(15, 76):
                        if c[m] > orb15_hi and c[m] > vwap[m]:
                            add_cand("R04_GAP_AND_GO_GLOBAL", d, m, sym, o, h, l, c, valid, max(orb15_lo, c[m] * 0.990), None, gap)
                            break

            if (-0.040 <= gap <= -0.015) and (not ann_list) and (vix is not None and vix < 22.0) and prev_close:
                for m in range(30, 136):
                    if c[m - 1] <= vwap[m - 1] and c[m] > vwap[m]:
                        day_lo = float(l[:m + 1].min())
                        stop = max(day_lo, c[m] * 0.990)
                        if prev_close > c[m] * 1.004:
                            add_cand("R05_GAP_FADE_OVEREXTENDED", d, m, sym, o, h, l, c, valid, stop, prev_close, -gap)
                        break

            run_hi = float(h[:45].max())
            for m in range(45, 226):
                ret_open = (c[m] / o[0]) - 1.0
                if n_ret[m] <= -0.004 and ret_open >= 0.005 and c[m] > vwap[m] and c[m] > run_hi:
                    add_cand("R06_RS_DOWN_MARKET", d, m, sym, o, h, l, c, valid, c[m] * 0.992, None, ret_open - n_ret[m])
                    break
                if h[m] > run_hi:
                    run_hi = float(h[m])

            if ann_list:
                if c[14] > o[0] * 1.005 and c[14] > vwap[14]:
                    add_cand("R07_POST_ANN_MOMENTUM", d, 14, sym, o, h, l, c, valid, max(orb15_lo, c[14] * 0.990), None, (c[14] / o[0]) - 1.0)

            if bm_list:
                for m in range(15, 136):
                    if c[m] > orb15_hi and c[m] > vwap[m]:
                        add_cand("R08_BOARD_MEETING_DRIFT", d, m, sym, o, h, l, c, valid, c[m] * 0.992, None, (c[m] / o[0]) - 1.0)
                        break

            for m in range(255, 316):
                if c[m] > morning_hi and c[m] > vwap[m] and n_ret[m] > 0.0:
                    add_cand("R09_AFTERNOON_BREAKOUT_TOD", d, m, sym, o, h, l, c, valid, c[m] * 0.994, None, (c[m] / morning_hi) - 1.0)
                    break

            global_ok = (
                (sp_ret is not None and sp_ret > 0.002)
                and (brent_ret is None or brent_ret < 0.020)
                and (usdinr_ret is None or usdinr_ret <= 0.003)
            )
            if (bool(ann_list) or global_ok) and (vix is not None and vix < 20.0):
                for m in range(15, 196):
                    rs = ((c[m] / o[0]) - 1.0) - float(n_ret[m])
                    if c[m] > orb15_hi and c[m] > vwap[m] and rs > 0.003:
                        add_cand("R10_DESK_CONFLUENCE_CHIEF", d, m, sym, o, h, l, c, valid, max(orb15_lo, c[m] * 0.992), c[m] * 1.015, rs)
                        break

            # --- R11..R14 PRE-DECLARED HIGHER-VOL / EVENT RULES ---
            # R11: High-Vol 15m ORB with active range expansion (>=0.8%) & 2x volume & 1.5% stop
            if vix is not None and vix < 22.0 and vol15_ratio >= 2.0 and orb15_rng >= 0.008:
                for m in range(15, 106):  # 09:30..11:00
                    if c[m] > orb15_hi and n_ret[m] > 0.0 and c[m] > vwap[m]:
                        add_cand("R11_HIGH_VOL_ORB15_WIDE_STOP", d, m, sym, o, h, l, c, valid, max(orb15_lo, c[m] * 0.985), None, vol15_ratio * orb15_rng)
                        break

            # R12: Overnight Material Announcement + Gap (+0.5%..+5.0%) + 1.5x Vol + 15m ORB
            if ann_list and (0.005 <= gap <= 0.050) and vol15_ratio >= 1.5:
                for m in range(15, 106):
                    if c[m] > orb15_hi and c[m] > vwap[m]:
                        add_cand("R12_EVENT_GAP_ORB15_CONTINUATION", d, m, sym, o, h, l, c, valid, max(orb15_lo, c[m] * 0.985), None, gap * vol15_ratio)
                        break

            # R13: High-Beta RS Expansion Breakout (+1.5% from open, +1.0% RS vs Nifty, 1.8x Vol, 09:45..11:30)
            if vol15_ratio >= 1.8:
                run_hi13 = float(h[:30].max())
                for m in range(30, 136):
                    ret_open = (c[m] / o[0]) - 1.0
                    rs = ret_open - float(n_ret[m])
                    if ret_open >= 0.015 and rs >= 0.010 and c[m] > vwap[m] and c[m] > run_hi13:
                        add_cand("R13_OPENING_RANGE_EXPANSION_RS", d, m, sym, o, h, l, c, valid, c[m] * 0.985, None, rs)
                        break
                    if h[m] > run_hi13:
                        run_hi13 = float(h[m])

            # R14: Board Meeting Day + 1.5x Vol + Nifty > -0.3% + 15m ORB + 1.5% stop
            if bm_list and vol15_ratio >= 1.5:
                for m in range(15, 136):
                    if c[m] > orb15_hi and c[m] > vwap[m] and n_ret[m] > -0.003:
                        add_cand("R14_BOARD_MEETING_HIGH_VOL_ORB", d, m, sym, o, h, l, c, valid, max(orb15_lo, c[m] * 0.985), None, vol15_ratio)
                        break

            prev_close = float(c[EXIT_MIN])
            vol15_hist.append(vol15)

    min_breadth_n = max(10, int(len(loaded_syms) * 0.65))
    r10_raw = candidates["R10_DESK_CONFLUENCE_CHIEF"]
    candidates["R10_DESK_CONFLUENCE_CHIEF"] = [
        tr for tr in r10_raw
        if int(valid_stock_count[day_to_idx[tr["date"]], tr["sig_min"]]) >= min_breadth_n
        and (int(above_vwap_count[day_to_idx[tr["date"]], tr["sig_min"]]) / int(valid_stock_count[day_to_idx[tr["date"]], tr["sig_min"]])) >= 0.60
    ]

    res = {"label": label, "symbols": loaded_syms, "rules": {}}
    print(f"\n=== {label} ({len(loaded_syms)} symbols, scanned in {time.time()-t0:.1f}s) ===", flush=True)
    print(f"{'Rule':32s} | {'TR GrPF':>7s} {'TR NetPF':>8s} | {'HO GrPF':>7s} {'HO GrAvg':>8s} | {'HO n':>4s} {'HO NetPF':>8s} {'HO NetPnL':>10s} {'HO DD':>7s} {'WF%':>4s} {'DSR':>5s} {'Gate':>5s}")
    print("-" * 128)
    for rname in RULES_14:
        tr_g = simulate_portfolio(candidates[rname], GROSS_ZERO_COST, "2016-10-01", "2021-12-31")
        tr_r = simulate_portfolio(candidates[rname], REALISTIC_INTRADAY, "2016-10-01", "2021-12-31")
        ho_g = simulate_portfolio(candidates[rname], GROSS_ZERO_COST, "2022-01-01", "2026-12-31")
        ho_r = simulate_portfolio(candidates[rname], REALISTIC_INTRADAY, "2022-01-01", "2026-12-31")
        ho_z = simulate_portfolio(candidates[rname], ZERO_BROKERAGE_INTRADAY, "2022-01-01", "2026-12-31")

        m_tr_g = compute_metrics(tr_g, 25000.0, TOTAL_TRIALS)
        m_tr_r = compute_metrics(tr_r, 25000.0, TOTAL_TRIALS)
        m_ho_g = compute_metrics(ho_g, 25000.0, TOTAL_TRIALS)
        m_ho_r = compute_metrics(ho_r, 25000.0, TOTAL_TRIALS)
        m_ho_z = compute_metrics(ho_z, 25000.0, TOTAL_TRIALS)
        g_r = evaluate_gate(m_ho_r)
        g_z = evaluate_gate(m_ho_z)

        res["rules"][rname] = {
            "train_gross": m_tr_g,
            "train_realistic": m_tr_r,
            "holdout_gross": m_ho_g,
            "holdout_realistic": m_ho_r,
            "holdout_zero_brokerage": m_ho_z,
            "gate_realistic": g_r,
            "gate_zero_brokerage": g_z,
        }
        st = "PASS" if g_r["passed"] else "FAIL"
        print(
            f"{rname:32s} | {m_tr_g['profit_factor']:7.2f} {m_tr_r['profit_factor']:8.2f} | "
            f"{m_ho_g['profit_factor']:7.2f} {m_ho_g['avg_trade']:8.2f} | "
            f"{m_ho_r['trades']:4d} {m_ho_r['profit_factor']:8.2f} {m_ho_r['net_pnl']:10.2f} "
            f"{m_ho_r['max_drawdown']*100:6.1f}% {m_ho_r['wf_pos_share']*100:3.0f}% {m_ho_r['deflated_sharpe']:5.3f} {st:>5s}"
        )
    return res


def main():
    t0 = time.time()
    nifty_days, trading_days = load_nifty_reference()
    day_to_idx = {d: i for i, d in enumerate(trading_days)}
    pit = PointInTimeFactors()
    pit.index_announcements_for_trading_days(trading_days)
    pre_open_by_day = {d: pit.get_pre_open_context(d) for d in trading_days}

    out = {
        "generated_at_ist": time.strftime("%Y-%m-%d %H:%M:%S IST"),
        "train_window": "2016-10-03 to 2021-12-31",
        "holdout_window": f"2022-01-01 to {trading_days[-1]}",
        "prior_trials": PRIOR_CUMULATIVE,
        "new_trials": len(RULES_14) * 2,
        "total_trials": TOTAL_TRIALS,
        "universes": {},
    }
    out["universes"]["wider_15"] = run_universe("Wider-15 Higher-Vol NSE", WIDER_15, nifty_days, trading_days, day_to_idx, pit, pre_open_by_day)
    out["universes"]["combined_30"] = run_universe("Combined-30 NSE (15 Mega-Cap + 15 Higher-Vol)", ALL_30, nifty_days, trading_days, day_to_idx, pit, pre_open_by_day)

    out_path = os.path.join(OUT_DIR, "backtest_wider_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved {out_path} in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
