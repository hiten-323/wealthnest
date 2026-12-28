#!/usr/bin/env python3
"""Gross-edge diagnostic (zero cost, zero slippage) vs Realistic After-Cost on the original 15 Nifty 50 stocks (2016-10-03..2026-12-02)."""
from __future__ import annotations
import json
import os
import sys
import time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from costs import REALISTIC_INTRADAY, ZERO_BROKERAGE_INTRADAY, GROSS_ZERO_COST, round_trip_pnl, IntradayCostSchedule
from factors import PointInTimeFactors
from validation import PRIOR_TRIALS, compute_metrics, evaluate_gate
from backtest_1m import (
    ARCHIVE_DIR, OUT_DIR, SYMBOLS, RULE_NAMES, EXIT_MIN, TOTAL_TRIALS,
    iter_days_1m, forward_fill_day, simulate_exit, load_nifty_reference,
)


def simulate_portfolio_diag(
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


def gross_metrics_on_same_trades(trades: list[dict]) -> dict:
    """Compute gross PF & avg gross trade on the exact trades executed under the realistic schedule."""
    if not trades:
        return {"trades": 0, "gross_pf": 0.0, "gross_avg_trade": 0.0, "gross_pnl_sum": 0.0, "avg_cost": 0.0}
    gp = np.array([t["gross_pnl"] for t in trades], dtype=np.float64)
    tc = np.array([t["total_cost"] for t in trades], dtype=np.float64)
    wins = gp[gp > 0].sum()
    losses = abs(gp[gp < 0].sum())
    pf = float(wins / losses) if losses > 0 else (99.0 if wins > 0 else 0.0)
    return {
        "trades": len(trades),
        "gross_win_rate": round(float((gp > 0).mean()), 4),
        "gross_pf": round(pf, 3),
        "gross_avg_trade": round(float(gp.mean()), 2),
        "gross_pnl_sum": round(float(gp.sum()), 2),
        "avg_cost": round(float(tc.mean()), 2),
    }


def main():
    t0 = time.time()
    nifty_days, trading_days = load_nifty_reference()
    # Restrict strictly to original window (<= 2026-12-02) for apples-to-apples check
    trading_days = [d for d in trading_days if d <= "2026-12-02"]
    day_to_idx = {d: i for i, d in enumerate(trading_days)}
    n_days = len(trading_days)

    pit = PointInTimeFactors()
    pit.index_announcements_for_trading_days(trading_days)
    pre_open_by_day = {d: pit.get_pre_open_context(d) for d in trading_days}

    above_vwap_count = np.zeros((n_days, 375), dtype=np.uint8)
    valid_stock_count = np.zeros((n_days, 375), dtype=np.uint8)
    candidates: dict[str, list[dict]] = {r: [] for r in RULE_NAMES}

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

    for sym in SYMBOLS:
        fpath = os.path.join(ARCHIVE_DIR, f"{sym}.csv.gz")
        prev_close = None
        vol15_hist: list[float] = []
        for d, o, h, l, c, v, valid in iter_days_1m(fpath, "2016-10-01"):
            if d > "2026-12-02":
                break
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
            orb30_hi = float(h[:30].max())
            morning_hi = float(h[:255].max())
            ann_list = pit.has_overnight_material_ann(sym, d)
            bm_list = pit.has_board_meeting(sym, d)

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

            prev_close = float(c[EXIT_MIN])
            vol15_hist.append(vol15)

    r10_raw = candidates["R10_DESK_CONFLUENCE_CHIEF"]
    candidates["R10_DESK_CONFLUENCE_CHIEF"] = [
        tr for tr in r10_raw
        if int(valid_stock_count[day_to_idx[tr["date"]], tr["sig_min"]]) >= 10
        and (int(above_vwap_count[day_to_idx[tr["date"]], tr["sig_min"]]) / int(valid_stock_count[day_to_idx[tr["date"]], tr["sig_min"]])) >= 0.60
    ]

    out = {"generated_at_ist": time.strftime("%Y-%m-%d %H:%M:%S IST"), "window": "2016-10-03..2026-12-02", "rules": {}}
    print(f"{'Rule':28s} | {'TR GrossPF':>10s} {'TR GrAvg':>8s} {'TR NetPF':>8s} {'TR NetAvg':>9s} | {'HO GrossPF':>10s} {'HO GrAvg':>8s} {'HO NetPF':>8s} {'HO NetAvg':>9s} {'HO NetPnL':>10s}")
    print("-" * 125)
    for rname in RULE_NAMES:
        tr_g = simulate_portfolio_diag(candidates[rname], GROSS_ZERO_COST, "2016-10-01", "2021-12-31")
        tr_r = simulate_portfolio_diag(candidates[rname], REALISTIC_INTRADAY, "2016-10-01", "2021-12-31")
        ho_g = simulate_portfolio_diag(candidates[rname], GROSS_ZERO_COST, "2022-01-01", "2026-12-02")
        ho_r = simulate_portfolio_diag(candidates[rname], REALISTIC_INTRADAY, "2022-01-01", "2026-12-02")
        ho_z = simulate_portfolio_diag(candidates[rname], ZERO_BROKERAGE_INTRADAY, "2022-01-01", "2026-12-02")

        m_tr_g = compute_metrics(tr_g, 25000.0, TOTAL_TRIALS)
        m_tr_r = compute_metrics(tr_r, 25000.0, TOTAL_TRIALS)
        m_ho_g = compute_metrics(ho_g, 25000.0, TOTAL_TRIALS)
        m_ho_r = compute_metrics(ho_r, 25000.0, TOTAL_TRIALS)
        m_ho_z = compute_metrics(ho_z, 25000.0, TOTAL_TRIALS)

        out["rules"][rname] = {
            "train_gross": m_tr_g,
            "train_realistic": m_tr_r,
            "train_gross_on_real_trades": gross_metrics_on_same_trades(tr_r),
            "holdout_gross": m_ho_g,
            "holdout_realistic": m_ho_r,
            "holdout_zero_brokerage": m_ho_z,
            "holdout_gross_on_real_trades": gross_metrics_on_same_trades(ho_r),
        }
        print(
            f"{rname:28s} | {m_tr_g['profit_factor']:10.2f} {m_tr_g['avg_trade']:8.2f} {m_tr_r['profit_factor']:8.2f} {m_tr_r['avg_trade']:9.2f} | "
            f"{m_ho_g['profit_factor']:10.2f} {m_ho_g['avg_trade']:8.2f} {m_ho_r['profit_factor']:8.2f} {m_ho_r['avg_trade']:9.2f} {m_ho_r['net_pnl']:10.2f}"
        )

    out_path = os.path.join(OUT_DIR, "gross_diagnostic_15.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved {out_path} in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
