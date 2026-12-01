from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta

from setu.config import get_settings
from setu.data.fixture_book import demo_fixture
from setu.db.session import init_db, make_engine
from setu.jobs.acquire import default_window, load_announcements, load_prices
from setu.jobs.session import run_paper_session
from setu.logging import configure_logging
from setu.monitoring.reports import write_backtest_report, write_daily_report
from setu.paths import artifact_dir
from setu.timeutil import now_ist
import pandas as pd


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(prog="setu", description="Paper-only NSE/BSE research desk")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    scan = sub.add_parser("scan", help="Fetch prices and NSE/BSE announcements, then run the paper session")
    paper = sub.add_parser("paper", help="Run a paper session")
    paper.add_argument("--fixture", action="store_true", help="Use the labelled synthetic book. Not market data.")
    scan.add_argument("--fixture", action="store_true")
    backtest = sub.add_parser("backtest", help="Run the Nifty 50 event backtest")
    backtest.add_argument("--refresh", action="store_true")
    edge = sub.add_parser("edge", help="Run the pre-registered strategy gate")
    edge.add_argument("--prepare", action="store_true", help="Download validation-window filings and statements first")
    edge.add_argument("--workers", type=int, default=4)
    round2 = sub.add_parser("edge-round2", help="Re-score the original seven and the nine new ideas")
    round2.add_argument("--workers", type=int, default=4)
    sub.add_parser("edge-round3", help="Run the three round-3 trials and the direct-fund account")
    sub.add_parser("edge-confluence", help="Run the pre-registered evidence search")
    sub.add_parser("edge-institutional", help="Score bulk, block, and AMC holding rules through 2021")
    sub.add_parser("cycle", help="Record the daily cycle phase. Sends no order.")
    sub.add_parser("project", help="Write labelled capital scenarios. Not a forecast.")
    sub.add_parser("mf-paper", help="The direct-plan switch is dormant. Cash stays cash.")
    sub.add_parser("equity-paper", help="Screen the last closed cash session and record NO TRADE or a paper intent")
    sub.add_parser("paper-pilot", help="Run today's paper pilot: open screen before 15:30, settle the official tape after the close")
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=43123)
    serve.add_argument("--schedule", action="store_true")
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.command == "init-db":
        init_db(make_engine(settings.database_url))
        print(settings.database_url)
        return 0
    if args.command == "serve":
        return _serve(args.host, args.port, args.schedule)
    if args.command == "backtest":
        return _backtest(args.refresh)
    if args.command == "edge":
        return _edge(args.prepare, args.workers)
    if args.command == "edge-round2":
        from setu.jobs.edge_round2 import run_round2

        payload = run_round2(workers=args.workers)
        print(f"original_enabled={payload['original_seven']['enabled']} new_enabled={payload['new_ideas']['enabled']}")
        return 0
    if args.command == "edge-round3":
        from setu.jobs.edge_round3 import run_round3

        payload = run_round3()
        print(f"enabled={payload['enabled']}")
        return 0
    if args.command == "edge-confluence":
        from setu.jobs.edge_confluence import run_confluence

        payload = run_confluence()
        print(f"enabled={payload['enabled']} trials={payload['trials']}")
        return 0
    if args.command == "edge-institutional":
        from setu.jobs.edge_institutional import run_institutional

        payload = run_institutional()
        print(f"enabled={payload['enabled']} trials={payload['trials']} new={payload['new_trials']}")
        return 0
    if args.command == "cycle":
        from setu.jobs.cycle import phase_for, run_phase
        from setu.timeutil import now_ist

        phase = phase_for(now_ist())
        payload = run_phase(phase, settings)
        print(f"phase={payload['phase']} action={payload['action']} orders_sent={payload['orders_sent']}")
        return 0
    if args.command == "project":
        from setu.research.projection import default_scenarios, project_scenario
        import json

        rows = [project_scenario(item) for item in default_scenarios()]
        path = artifact_dir() / "projection_scenarios.json"
        path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"scenarios={len(rows)} path={path}")
        return 0
    if args.command == "mf-paper":
        print("mf_nifty_trend dormant; unused cash stays cash; orders=0; live_order_sent=False")
        return 0
    if args.command == "paper-pilot":
        from setu.jobs.paper_pilot import run_paper_pilot

        payload = run_paper_pilot()
        print(
            f"session={payload['session']} phase={payload['phase']} decision={payload['decision']} "
            f"pnl={payload.get('pnl')} ending_balance={payload.get('ending_balance')} "
            f"orders={len(payload.get('orders') or [])} live_order_sent={payload.get('live_order_sent')}"
        )
        return 0
    if args.command == "equity-paper":
        from setu.jobs.daily_equity import run_daily_equity

        payload = run_daily_equity()
        sweep = payload.get("sweep") or {}
        booked = sweep.get("booked_gain_per_day_inr") or {}
        print(
            f"session={payload['session']} decision={payload['decision']} "
            f"names={payload['names_in_file']} orders={len(payload['orders'])} "
            f"live_order_sent={payload['live_order_sent']} idempotent={payload['idempotent']} "
            f"sweep_variant={sweep.get('variant')} works_for_0915={sweep.get('works_for_0915')} "
            f"booked_gain_per_day_500={booked.get('500')} booked_gain_per_day_25000={booked.get('25000')}"
        )
        return 0
    fixture = bool(getattr(args, "fixture", False))
    summary = _paper(settings, fixture)
    print(f"data_label={summary['data_label']} regime={summary.get('regime')} equity={summary.get('equity')} orders={len(summary.get('orders') or [])}")
    return 0


def _paper(settings, fixture: bool) -> dict:
    if fixture:
        book = demo_fixture()
        summary = run_paper_session(
            settings,
            bars=book["bars"],
            benchmark=book["benchmark"],
            events=book["events"],
            meta=book["meta"],
            asof=book["asof"],
            data_label="FIXTURE_NOT_REAL",
            notes=["Prices, filings, and company identifiers in this run are synthetic. They are not NSE or BSE facts."],
        )
        path = artifact_dir() / "fixture_paper_report.md"
    else:
        start, end = default_window(2)
        try:
            prices = load_prices(start, end)
        except Exception as exc:
            prices = {"bars": {}, "benchmark": pd.DataFrame(), "actions": {}, "meta": {}, "notes": [], "errors": [f"prices:{exc.__class__.__name__}"]}
        ann_start = date.today() - timedelta(days=14)
        try:
            filings = load_announcements(ann_start, end)
        except Exception as exc:
            filings = {"detected": [], "notes": [], "errors": [f"announcements:{exc.__class__.__name__}"]}
        notes = list(prices.get("notes", [])) + list(filings.get("notes", [])) + list(prices.get("errors", [])) + list(filings.get("errors", []))
        summary = run_paper_session(
            settings,
            bars=prices.get("bars") or {},
            benchmark=prices.get("benchmark") if prices.get("benchmark") is not None else pd.DataFrame(),
            events=filings.get("detected") or [],
            meta=prices.get("meta") or {},
            asof=now_ist(),
            data_label="MARKET",
            actions=prices.get("actions"),
            notes=notes,
            sector_bars=prices.get("sector_bars"),
        )
        path = artifact_dir() / "daily_report.md"
    write_daily_report(summary, path)
    print(path)
    return summary


def _edge(prepare: bool, workers: int) -> int:
    if prepare:
        from setu.jobs.edge_data import prepare_edge_data

        manifest = prepare_edge_data(workers=workers)
        print(f"edge data complete={manifest.get('complete')} statements={manifest.get('statements')}")
    from setu.jobs.edge_study import run_edge_study

    payload = run_edge_study(workers=workers)
    print(f"enabled={payload['enabled']} report={artifact_dir() / 'strategy_gate.md'}")
    return 0


def _backtest(refresh: bool) -> int:
    from setu.backtest.engine import run_backtest
    from setu.research.capital import BREAKEVEN_GRID, COMPARISON_CAPITALS, census_affordability, render_capital_report, result_row

    settings = get_settings()
    limits = settings.risk_limits()
    costs = settings.cost_schedule()
    _start, end = default_window(2)
    prices = load_prices(date(2024, 6, 1), end, refresh=refresh)
    filings = load_announcements(date(2025, 1, 1), end, refresh=refresh)
    if prices["benchmark"] is None or prices["benchmark"].empty:
        print("Backtest aborted: benchmark bars were not available.", file=sys.stderr)
        return 1
    sector_bars = {key: frame for key, frame in (prices.get("sector_bars") or {}).items() if frame is not None and not frame.empty}
    capitals = list(BREAKEVEN_GRID)
    if settings.starting_equity not in capitals:
        capitals.append(settings.starting_equity)
    runs = {}
    for capital in capitals:
        runs[float(capital)] = run_backtest(
            bars=prices["bars"],
            benchmark=prices["benchmark"],
            events=filings["events"],
            meta=prices["meta"],
            actions=prices["actions"],
            sector_bars=sector_bars,
            limits=limits,
            costs=costs,
            start=date(2025, 6, 1),
            end=end,
            starting_equity=float(capital),
            profit_lock=True,
        )
    result = runs[float(settings.starting_equity)]
    context = {
        "universe": "Nifty 50 constituents as of the 2026-10-19 NSE archive file",
        "window": f"2025-06-01 to {end.isoformat()}, features warmed up from 2024-06-01",
        "starting_equity": settings.starting_equity,
        "compounding": "previous session close, after realised profit and costs",
        "risk": f"preservation {limits.equity_risk_pct:.4%} equity risk, profit-locking stops on",
        "events": f"{len(filings['events'])} deduped primary/update filings",
        "announcement_errors": len(filings["errors"]),
        "price_errors": len(prices["errors"]),
        "bse": "reachable" if filings.get("bse_ok") else "blocked_or_failed",
        "ai": "disabled for the historical run; the harness below is not an alpha claim",
        "generated_at": now_ist().isoformat(),
    }
    for note in prices["notes"] + filings["notes"]:
        context.setdefault("source_notes", [])
    context["source_notes"] = prices["notes"] + filings["notes"] + prices["errors"][:15] + filings["errors"][:15]
    path = artifact_dir() / "backtest_report.md"
    write_backtest_report(result, path, context)
    census = census_affordability(
        prices["bars"],
        prices["meta"],
        limits,
        costs,
        COMPARISON_CAPITALS,
        start=date(2025, 6, 1),
        end=end,
    )
    capital_path = artifact_dir() / "capital_comparison.md"
    capital_path.write_text(
        render_capital_report(
            [result_row(runs[float(capital)]) for capital in capitals],
            census,
            limits,
            costs,
            context["window"],
        ),
        encoding="utf-8",
    )
    capital_path.with_suffix(".json").write_text(
        __import__("json").dumps(
            {
                "rows": [result_row(runs[float(capital)]) for capital in capitals],
                "census": {str(key): value for key, value in census.items()},
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    print(capital_path)
    harness = artifact_dir() / "ai_harness_note.md"
    harness.write_text(
        "\n".join(
            [
                "# AI incremental-value note",
                "",
                "This historical backtest did not call a language model. There is no point-in-time archive of model outputs.",
                "AI-assisted entries are therefore not comparable on this sample.",
                "The software harness, covered by pytest, reruns an identical book with a veto set.",
                "A veto can remove a baseline trade. It cannot add a trade or change quantity.",
                f"Baseline closed trades in the market run: {result.metrics.get('trades')}.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(path)
    print(f"trades={result.metrics.get('trades')} net_return={result.metrics.get('net_return')} max_drawdown={result.metrics.get('max_drawdown')}")
    return 0


def _serve(host: str, port: int, schedule: bool) -> int:
    import uvicorn

    from setu.monitoring.app import create_app

    app = create_app()
    if schedule:
        from setu.jobs.scheduler import start_scheduler

        start_scheduler()
    uvicorn.run(app, host=host, port=port)
    return 0
