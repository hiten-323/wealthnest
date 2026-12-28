"""Six-Role Indian Intraday Paper Desk (Scanner, Events, Sentiment, Skeptic, Risk, Chief).

Paper-only decision engine. Never places or stages any broker order.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import json
import os
from costs import REALISTIC_INTRADAY, flat_round_trip_cost


@dataclass
class RoleVerdict:
    role: str
    status: str  # "BULLISH" | "NEUTRAL" | "CAUTION" | "APPROVE" | "VETO"
    summary: str
    details: dict

    def to_dict(self) -> dict:
        return asdict(self)


class ScannerRole:
    """Scans 1-minute price/volume structure: gaps, ORB, VWAP, relative strength vs Nifty."""

    def evaluate(self, date: str, intraday_snapshots: list[dict]) -> RoleVerdict:
        if not intraday_snapshots:
            return RoleVerdict(
                role="Scanner",
                status="NEUTRAL",
                summary=f"No 1-minute bars loaded for {date}; pre-market or out-of-archive session.",
                details={"candidates": []},
            )
        cands = [
            s for s in intraday_snapshots
            if s.get("orb15_breakout") and s.get("above_vwap") and s.get("rs_vs_nifty", 0.0) > 0.003
        ]
        cands.sort(key=lambda x: x.get("rs_vs_nifty", 0.0), reverse=True)
        if cands:
            top = cands[0]
            return RoleVerdict(
                role="Scanner",
                status="BULLISH",
                summary=f"{len(cands)} candidate(s) with 15m ORB + VWAP + RS > +0.3%; top: {top['symbol']} (RS {top['rs_vs_nifty']*100:+.2f}%).",
                details={"candidates": cands[:5]},
            )
        return RoleVerdict(
            role="Scanner",
            status="NEUTRAL",
            summary="No stock met 15m ORB + above-VWAP + relative-strength criteria.",
            details={"candidates": []},
        )


class EventsAnalystRole:
    """Evaluates point-in-time NSE corporate announcements, board meetings, macro calendar, global cues."""

    def evaluate(self, date: str, pre_open_ctx: dict, overnight_ann: dict, board_meetings: dict) -> RoleVerdict:
        sp = pre_open_ctx.get("sp500_ret")
        brent = pre_open_ctx.get("brent_ret")
        usdinr = pre_open_ctx.get("usdinr_ret")
        macro = pre_open_ctx.get("macro_event")

        ann_syms = sorted(overnight_ann.keys())
        bm_syms = sorted(board_meetings.keys())

        caution_flags = []
        if macro:
            caution_flags.append(f"Macro event day: {macro}")
        if brent is not None and brent >= 0.025:
            caution_flags.append(f"Brent crude spike ({brent*100:+.2f}%)")
        if usdinr is not None and usdinr >= 0.004:
            caution_flags.append(f"INR depreciation ({usdinr*100:+.2f}%)")

        global_tailwind = (
            sp is not None and sp > 0.002
            and (brent is None or brent < 0.020)
            and (usdinr is None or usdinr <= 0.003)
        )

        if caution_flags:
            status = "CAUTION"
            summary = "; ".join(caution_flags)
        elif global_tailwind or ann_syms:
            status = "BULLISH"
            sp_s = f"S&P 500 {sp*100:+.2f}%" if sp is not None else "S&P 500 n/a"
            summary = f"Global/catalyst supportive ({sp_s}; {len(ann_syms)} overnight material filings, {len(bm_syms)} board meetings)."
        else:
            status = "NEUTRAL"
            sp_s = f"S&P 500 {sp*100:+.2f}%" if sp is not None else "S&P 500 n/a"
            summary = f"Mixed/quiet global & corporate backdrop ({sp_s}; {len(ann_syms)} filings, {len(bm_syms)} board meetings)."

        return RoleVerdict(
            role="Events/News Analyst",
            status=status,
            summary=summary,
            details={
                "sp500_ret": sp,
                "nasdaq_ret": pre_open_ctx.get("nasdaq_ret"),
                "brent_ret": brent,
                "usdinr_ret": usdinr,
                "macro_event": macro,
                "overnight_material_announcements": ann_syms,
                "board_meetings": bm_syms,
            },
        )


class SentimentFlowsRole:
    """Evaluates India VIX regime, intraday universe breadth, and latest NSE FII/DII cash flows."""

    def evaluate(self, date: str, pre_open_ctx: dict, breadth_above_vwap: float | None, latest_fiidii: list[dict]) -> RoleVerdict:
        vix = pre_open_ctx.get("vix")
        vix_regime = "UNKNOWN"
        if vix is not None:
            if vix < 15:
                vix_regime = "CALM"
            elif vix < 20:
                vix_regime = "NORMAL"
            elif vix < 25:
                vix_regime = "ELEVATED"
            else:
                vix_regime = "STRESS"

        fiidii_note = "Historical daily FII/DII archive unavailable"
        if latest_fiidii:
            # Show latest NSE FII/DII only if matching recent session
            parts = [f"{r.get('category')}: ₹{r.get('netValue')} cr ({r.get('date')})" for r in latest_fiidii]
            fiidii_note = "; ".join(parts)

        if vix is not None and vix >= 22.0:
            status = "CAUTION"
            summary = f"India VIX elevated at {vix:.2f} ({vix_regime})."
        elif vix is not None and vix < 20.0 and (breadth_above_vwap is None or breadth_above_vwap >= 0.60):
            status = "BULLISH"
            b_str = f"{breadth_above_vwap*100:.0f}% above VWAP" if breadth_above_vwap is not None else "pre-open"
            summary = f"India VIX {vix:.2f} ({vix_regime}); breadth {b_str}."
        else:
            status = "NEUTRAL"
            v_str = f"{vix:.2f}" if vix is not None else "n/a"
            b_str = f"{breadth_above_vwap*100:.0f}% above VWAP" if breadth_above_vwap is not None else "pre-open"
            summary = f"India VIX {v_str} ({vix_regime}); breadth {b_str}."

        return RoleVerdict(
            role="Sentiment/Flows",
            status=status,
            summary=summary,
            details={
                "india_vix": vix,
                "vix_regime": vix_regime,
                "breadth_above_vwap": breadth_above_vwap,
                "latest_nse_fiidii": fiidii_note,
            },
        )


class SkepticRole:
    """Checks validation gate status, multiple-testing DSR, lookahead hygiene, and cost hurdle."""

    def __init__(self, results_json_path: str = "/workspace/wealthnest-intraday-v2/artifacts/backtest_results.json"):
        self.results_json_path = results_json_path

    def evaluate(self) -> RoleVerdict:
        passed_rules = []
        total_trials = 834
        if os.path.exists(self.results_json_path):
            with open(self.results_json_path) as f:
                data = json.load(f)
            total_trials = data.get("total_trials", 834)
            for rname, rdata in data.get("rules", {}).items():
                if rdata.get("gate_realistic", {}).get("passed"):
                    passed_rules.append(rname)

        rt_cost = flat_round_trip_cost(25000.0, REALISTIC_INTRADAY)
        if not passed_rules:
            return RoleVerdict(
                role="Skeptic",
                status="VETO",
                summary=(
                    f"VETO: 0 of {total_trials} cumulative trials have passed the unchanged validation gate "
                    f"(holdout PF > 1.30, DD >= -25%, trades >= 30, WF >= 60%, DSR >= 0.95). "
                    f"After-cost hurdle is ₹{rt_cost:.2f} (24.6 bps) per ₹25,000 round trip."
                ),
                details={
                    "passed_rules": [],
                    "total_trials": total_trials,
                    "round_trip_cost_25k_inr": round(rt_cost, 2),
                },
            )
        return RoleVerdict(
            role="Skeptic",
            status="APPROVE",
            summary=f"{len(passed_rules)} rule(s) passed the validation gate: {', '.join(passed_rules)}.",
            details={"passed_rules": passed_rules, "total_trials": total_trials},
        )


class RiskManagerRole:
    """Deterministic position sizing within INR 25,000, INR 250 daily loss limit, zero leverage."""

    def __init__(self, paper_capital: float = 25000.0, daily_loss_limit: float = 250.0):
        self.paper_capital = paper_capital
        self.daily_loss_limit = daily_loss_limit

    def evaluate(self, candidate: dict | None) -> RoleVerdict:
        if not candidate:
            return RoleVerdict(
                role="Risk",
                status="NEUTRAL",
                summary=f"Standing by. Capital ₹{self.paper_capital:,.2f}, daily loss limit ₹{self.daily_loss_limit:.2f}, zero leverage.",
                details={"qty": 0, "notional": 0.0, "max_loss_inr": 0.0},
            )
        entry = float(candidate["entry_px"])
        stop = float(candidate["stop_px"])
        if entry <= 0 or stop >= entry:
            return RoleVerdict(role="Risk", status="VETO", summary="Invalid entry/stop geometry.", details={"qty": 0})
        qty_cash = int(self.paper_capital // (entry * 1.003))
        risk_per_share = (entry - stop) + entry * 0.0025
        qty_risk = int(self.daily_loss_limit // risk_per_share) if risk_per_share > 0 else 0
        qty = min(qty_cash, qty_risk)
        if qty < 1:
            return RoleVerdict(
                role="Risk",
                status="VETO",
                summary=f"1 share of {candidate['symbol']} exceeds ₹{self.daily_loss_limit:.0f} risk or ₹{self.paper_capital:,.0f} cash cap.",
                details={"qty": 0},
            )
        notional = qty * entry
        max_loss = qty * risk_per_share
        return RoleVerdict(
            role="Risk",
            status="APPROVE",
            summary=f"Approved {qty} sh of {candidate['symbol']} @ ₹{entry:.2f} (notional ₹{notional:,.2f}, stop ₹{stop:.2f}, max loss ₹{max_loss:.2f} <= ₹250).",
            details={"symbol": candidate["symbol"], "qty": qty, "notional": round(notional, 2), "max_loss_inr": round(max_loss, 2)},
        )


class ChiefRole:
    """Combines all 5 independent role verdicts; defaults to NO TRADE unless every gate agrees."""

    def decide(self, date: str, verdicts: list[RoleVerdict]) -> dict:
        by_role = {v.role: v for v in verdicts}
        skeptic = by_role["Skeptic"]
        risk = by_role["Risk"]
        scanner = by_role["Scanner"]
        events = by_role["Events/News Analyst"]
        sentiment = by_role["Sentiment/Flows"]

        vetoes = [v for v in verdicts if v.status == "VETO"]
        bullish_signals = sum(1 for v in (scanner, events, sentiment) if v.status == "BULLISH")

        if vetoes:
            decision = "NO TRADE"
            reason = "; ".join(f"{v.role}: {v.summary}" for v in vetoes)
        elif bullish_signals < 2 or risk.status != "APPROVE":
            decision = "NO TRADE"
            reason = f"Insufficient independent signal agreement ({bullish_signals}/3 bullish) or no approved candidate."
        else:
            decision = "PAPER_TRADE_CANDIDATE"
            reason = f"Independent confluence ({bullish_signals}/3 bullish) with Skeptic & Risk approval."

        return {
            "date": date,
            "mode": "PAPER_ONLY_NO_BROKER_ORDERS",
            "decision": decision,
            "reason": reason,
            "roles": [v.to_dict() for v in verdicts],
        }
