#!/usr/bin/env python3
"""Build markdown tables from artifacts/backtest_wider_results.json (simulated results)."""
import json
B = "/workspace/wealthnest-intraday-v2/artifacts/"
d = json.load(open(B + "backtest_wider_results.json"))
def pct(x): return f"{x*100:.1f}%"
def rs(x): return f"Rs {x:,.2f}"
out = []
for u, title in [("wider_15", "Wider-15 higher-volatility universe"), ("combined_30", "Combined-30 universe")]:
    uv = d["universes"][u]
    rules = uv["rules"]
    out.append(f"### {title} ({len(uv['symbols'])} stocks): Holdout 2022-01-01 to 2026-12-23\n")
    out.append("| Rule | HO Gross PF | HO Gross avg/trade | HO trades | HO win rate | HO after-cost PF | HO net P&L | HO max DD | HO WF positive | HO DSR | Gate (after cost) |")
    out.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r, v in rules.items():
        g, n = v["holdout_gross"], v["holdout_realistic"]
        out.append(f"| `{r}` | {g['profit_factor']:.2f} | {rs(g['avg_trade'])} | {n['trades']} | {pct(n['win_rate'])} | {n['profit_factor']:.2f} | {rs(n['net_pnl'])} | {pct(n['max_drawdown'])} | {n['wf_pos_share']*100:.0f}% ({n['wf_windows']}w) | {n['deflated_sharpe']:.3f} | **{'PASS' if v['gate_realistic']['passed'] else 'FAIL'}** |")
    out.append("")
    out.append(f"### {title}: Train 2016-10-03 to 2021-12-31 (gross and realistic after cost)\n")
    out.append("| Rule | Train trades | Train Gross PF | Train Gross net | Train after-cost PF | Train after-cost win rate | Train after-cost net | Train after-cost max DD | Train WF positive |")
    out.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r, v in rules.items():
        g, n = v["train_gross"], v["train_realistic"]
        out.append(f"| `{r}` | {n['trades']} | {g['profit_factor']:.2f} | {rs(g['net_pnl'])} | {n['profit_factor']:.2f} | {pct(n['win_rate'])} | {rs(n['net_pnl'])} | {pct(n['max_drawdown'])} | {n['wf_pos_share']*100:.0f}% ({n['wf_windows']}w) |")
    out.append("")
    out.append(f"### {title}: Holdout at zero brokerage (Rs 43.87 RT, sensitivity only)\n")
    out.append("| Rule | Trades | PF | Net P&L | Max DD | WF positive | DSR | Gate |")
    out.append("|---|---:|---:|---:|---:|---:|---:|---|")
    for r, v in rules.items():
        z = v["holdout_zero_brokerage"]
        out.append(f"| `{r}` | {z['trades']} | {z['profit_factor']:.2f} | {rs(z['net_pnl'])} | {pct(z['max_drawdown'])} | {z['wf_pos_share']*100:.0f}% | {z['deflated_sharpe']:.3f} | {'PASS' if v['gate_zero_brokerage']['passed'] else 'FAIL'} |")
    out.append("")
    out.append(f"#### {title}: gate failure reasons (realistic after cost)\n")
    for r, v in rules.items():
        out.append(f"- `{r}`: " + "; ".join(v["gate_realistic"]["reasons"]))
    out.append("")
open(B + "wider_results_tables.md", "w").write("\n".join(out))
print("\n".join(out))
