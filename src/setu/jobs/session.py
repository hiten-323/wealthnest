from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from setu.ai.providers import ai_veto, build_provider
from setu.config import Settings
from setu.data.calendar import earliest_fill_date, expected_last_session, next_trading_day
from setu.db.models import (
    AIAnalysis,
    AuditLog,
    Company,
    CorporateEvent,
    Instrument,
    MarketBar,
    NewsItem,
    Order,
    Position,
    RiskEvent,
    StrategySignal,
    SystemHealth,
    TradeLedger,
    TradeProposal,
)
from setu.db.session import init_db, make_engine, session_factory, session_scope
from setu.events.classify import classify_text
from setu.events.dedupe import DetectedEvent, dedupe
from setu.execution.paper import PaperBroker, kill_switch_engaged
from setu.monitoring.alerts import Alert, AlertHook
from setu.quant.adjust import CorporateAction, apply_adjustments
from setu.quant.indicators import enrich, relative_strength
from setu.quant.regime import classify_regime
from setu.risk.engine import UNAFFORDABLE_REASONS, Book, Intent, PositionSnap, authorise, validate_limits
from setu.research.enablement import load_enabled_candidates
from setu.strategy.costs import execution_drag_rate, gross_two_r, round_trip_cost, variable_cost_rate
from setu.strategy.mf_trend import MAX_PAPER_CAPITAL
from setu.strategy.preservation import worst_adverse_gap
from setu.strategy.score import AI_STRATEGY_VERSION, STRATEGY_VERSION, FeatureSet, ScoreInput, score_event
from setu.timeutil import as_ist, utcnow
from setu.verification.checks import verify


def run_paper_session(
    settings: Settings,
    *,
    bars: dict[str, pd.DataFrame],
    benchmark: pd.DataFrame,
    events: list[DetectedEvent],
    meta: dict,
    asof: datetime,
    data_label: str,
    actions: dict[str, list[CorporateAction]] | None = None,
    notes: list[str] | None = None,
    sector_bars: dict[str, pd.DataFrame] | None = None,
    enabled_strategies: set[str] | None = None,
) -> dict:
    """Persist a session, score it, and send only risk-authorised paper orders."""
    validate_limits(settings.risk_limits())
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = session_factory(engine)
    broker = PaperBroker(
        factory,
        trading_mode=settings.trading_mode,
        live_trading_enabled=settings.live_trading_enabled,
        schedule=settings.cost_schedule(),
    )
    broker.reconcile()
    limits = settings.risk_limits()
    costs = settings.cost_schedule()
    local = as_ist(asof)
    last_session = _last_bar_session(benchmark, local)
    nxt = next_trading_day(last_session) if last_session else None
    summary: dict = {
        "data_label": data_label,
        "simulated": True,
        "broker_confirmed_fills": 0,
        "asof": local.isoformat(),
        "last_session": None if last_session is None else last_session.isoformat(),
        "next_session": None if nxt is None else nxt.isoformat(),
        "notes": list(notes or []),
        "events": [],
        "signals": [],
        "orders": [],
        "rejections": [],
        "failures": [],
        "positions": [],
        "config_digest": limits.digest(),
        "kill_switch": kill_switch_engaged(factory),
        "ai_provider": settings.ai_provider,
        "ai_calls": 0,
        "ai_accepted": 0,
        "ai_cost_usd": 0.0,
    }
    enabled = load_enabled_candidates() if enabled_strategies is None else set(enabled_strategies)
    summary["enabled_strategies"] = sorted(enabled)
    if data_label != "FIXTURE_NOT_REAL" and not (0 < float(settings.starting_equity) <= MAX_PAPER_CAPITAL):
        summary["failures"].append("capital_outside_band")
        summary["notes"].append("paper starting capital is capped at 500")
        _finalise(factory, settings, summary)
        return summary
    if last_session is None or nxt is None:
        summary["failures"].append("no complete benchmark session")
        summary["regime"] = "unknown"
        _finalise(factory, settings, summary)
        return summary

    raw = {symbol: enrich(_dates(frame)) for symbol, frame in bars.items()}
    adjusted = {
        symbol: enrich(apply_adjustments(_dates(frame), (actions or {}).get(symbol, [])))
        for symbol, frame in bars.items()
    }
    bench = enrich(_dates(benchmark))
    regime = _regime(bench, last_session)
    summary["regime"] = regime
    summary["benchmark_close"] = None if last_session not in bench.index else float(bench.loc[last_session, "close"])
    stale = _stale(bench, local)
    if stale:
        summary["failures"].append("market data is older than the last expected session; new entries are blocked")
        summary["notes"].append("stale_market_data")

    month_cost = _month_cost(factory)
    summary["ai_month_cost_usd"] = month_cost
    provider = build_provider(
        settings.ai_provider,
        settings.xai_api_key(),
        settings.ai_model,
        settings.ai_base_url,
        budget_blocked=month_cost >= settings.ai_monthly_budget_usd,
    )
    summary["ai_provider"] = provider.name

    outcomes = dedupe(events)
    with session_scope(factory) as session:
        companies = _ensure_instruments(session, meta)
        _store_bars(session, raw, companies, data_label)
        stored_events = _store_events(session, outcomes, companies, data_label, summary)
        session.add(AuditLog(action="config_loaded", detail={"digest": limits.digest(), "limits": limits.digest(), "costs": costs.name, "label": data_label}))
        book = _book(session, settings.starting_equity, broker)
        rs = {symbol: relative_strength(frame, bench) for symbol, frame in adjusted.items()}
        for outcome in outcomes:
            event = outcome.event
            if not outcome.signals:
                summary["rejections"].append({"symbol": event.symbol, "reason": "duplicate_event", "fingerprint": outcome.fingerprint})
                continue
            if event.symbol not in raw or last_session not in raw[event.symbol].index:
                summary["rejections"].append({"symbol": event.symbol, "reason": "no_bar"})
                continue
            if event.published_at and as_ist(event.published_at) > local:
                continue
            fill_on = None if event.published_at is None else earliest_fill_date(event.published_at)
            # A daily run only acts on information whose first legal fill is the next session.
            # Older filings are not re-traded.
            if fill_on != nxt:
                continue
            verification = verify([event.source_rank], event.order_value_inr, None)
            features = _features(raw[event.symbol].loc[last_session], adjusted[event.symbol].loc[last_session], rs.get(event.symbol), last_session)
            scored = score_event(
                ScoreInput(
                    event_type=event.event_type,
                    source_rank=event.source_rank,
                    sufficient_source=verification.sufficient,
                    social_only=verification.social_only,
                    materiality_ratio=verification.materiality_ratio,
                    features=features,
                    regime=regime,
                    stale=stale,
                    restricted=False,
                    entry_cost_rate=variable_cost_rate("BUY", "NSE", costs),
                    exit_cost_rate=variable_cost_rate("SELL", "NSE", costs),
                    drag_rate=execution_drag_rate(costs),
                )
            )
            ai_call = provider.analyse(
                {
                    "company_id": event.company_key,
                    "symbol": event.symbol,
                    "event_type": event.event_type,
                    "title": event.title,
                    "body": event.body,
                    "published_at": None if event.published_at is None else event.published_at.isoformat(),
                    "source": event.source,
                    "source_url": event.source_url,
                    "source_rank": event.source_rank,
                    "order_value_inr": event.order_value_inr,
                    "materiality_ratio": verification.materiality_ratio,
                }
            )
            summary["ai_calls"] += 1
            summary["ai_accepted"] += int(ai_call.accepted)
            summary["ai_cost_usd"] += float(ai_call.cost_usd or 0)
            analysis_row = AIAnalysis(
                corporate_event_id=stored_events.get(outcome.fingerprint),
                provider=ai_call.provider,
                model=ai_call.model,
                prompt_version=ai_call.prompt_version,
                accepted=ai_call.accepted,
                latency_ms=ai_call.latency_ms,
                input_tokens=ai_call.input_tokens,
                output_tokens=ai_call.output_tokens,
                cost_usd=ai_call.cost_usd,
                error=ai_call.error,
                payload=None if ai_call.analysis is None else ai_call.analysis.model_dump(mode="json"),
            )
            session.add(analysis_row)
            session.flush()
            veto = ai_veto(ai_call.analysis, ai_call.provider)
            baseline_state = "NO_TRADE" if veto else scored.state
            baseline_reasons = list(scored.reasons) + ([veto] if veto else [])
            created = _add_signal(session, summary, event, outcome.fingerprint, STRATEGY_VERSION, baseline_state, scored, baseline_reasons, limits.digest(), last_session, data_label, analysis_row.id, stored_events.get(outcome.fingerprint))
            ai_state, ai_reasons = _ai_state(settings, provider.name, ai_call.accepted, veto, scored.state)
            _add_signal(session, summary, event, outcome.fingerprint, AI_STRATEGY_VERSION, ai_state, scored, ai_reasons, limits.digest(), last_session, data_label, analysis_row.id, stored_events.get(outcome.fingerprint))
            if not created:
                continue
            if baseline_state != "BUY_CANDIDATE" or scored.estimated_entry is None or scored.stop is None:
                summary["rejections"].append({"symbol": event.symbol, "state": baseline_state, "score": scored.score, "reasons": baseline_reasons})
                continue
            if summary["kill_switch"]:
                summary["rejections"].append({"symbol": event.symbol, "state": "NO_TRADE", "reasons": ["kill_switch"]})
                continue
            candidate_id = _EVENT_CANDIDATE.get(event.event_type)
            if candidate_id not in enabled:
                summary["rejections"].append(
                    {
                        "symbol": event.symbol,
                        "state": "NO_TRADE",
                        "reasons": ["strategy_not_enabled"],
                        "candidate": candidate_id,
                    }
                )
                continue
            info = meta[event.symbol]
            corr = None if not book.positions else 0.0
            if book.positions and event.symbol in raw:
                from setu.quant.indicators import return_correlation

                values = []
                for snap in book.positions:
                    if snap.symbol not in raw:
                        values = []
                        break
                    value = return_correlation(raw[event.symbol]["close"].loc[:last_session], raw[snap.symbol]["close"].loc[:last_session])
                    if value is None:
                        values = []
                        break
                    values.append(value)
                corr = max(values) if values else None
            decision = authorise(
                Intent(
                    symbol=event.symbol,
                    company_id=info.company_id,
                    sector=info.sector,
                    side="BUY",
                    is_entry=True,
                    instrument_type="EQ",
                    entry=scored.estimated_entry,
                    stop=scored.stop,
                    adtv_inr=float(features.adtv20 or 0),
                    correlation_to_book=corr,
                    adverse_gap=worst_adverse_gap(raw.get(event.symbol), last_session),
                ),
                book,
                limits,
                buy_variable_rate=variable_cost_rate("BUY", "NSE", costs),
            )
            proposal = TradeProposal(
                symbol=event.symbol,
                side="BUY",
                is_entry=True,
                state=baseline_state,
                score=scored.score,
                quantity=decision.quantity,
                estimated_entry=scored.estimated_entry,
                stop=scored.stop,
                risk_authorised=decision.authorised,
                risk_reasons=decision.reasons,
                config_digest=decision.config_digest,
                strategy_version=STRATEGY_VERSION,
                prompt_version=ai_call.prompt_version,
                evidence={"source_url": event.source_url, "fingerprint": outcome.fingerprint, "event_type": event.event_type},
                data_label=data_label,
            )
            session.add(proposal)
            session.flush()
            session.add(RiskEvent(kind="ENTRY_DECISION", symbol=event.symbol, authorised=decision.authorised, reasons=decision.reasons, config_digest=decision.config_digest, detail={"qty": decision.quantity}))
            if not decision.authorised:
                summary["rejections"].append({"symbol": event.symbol, "state": "RISK_REJECT", "reasons": decision.reasons})
                continue
            gross = gross_two_r(scored.estimated_entry, scored.stop, decision.quantity)
            trade_cost = round_trip_cost(scored.estimated_entry * decision.quantity, "NSE", costs)
            if gross <= trade_cost:
                summary["rejections"].append({"symbol": event.symbol, "state": "RISK_REJECT", "reasons": ["fixed_costs_exceed_gross"]})
                continue
            client_id = f"setu-{proposal.id}-1"
            session.commit()
            try:
                order = broker.submit(
                    client_order_id=client_id,
                    proposal_id=proposal.id,
                    symbol=event.symbol,
                    side="BUY",
                    quantity=decision.quantity,
                    is_entry=True,
                    stop_price=scored.stop,
                    scheduled_session=nxt,
                    company_id=info.company_id,
                    sector=info.sector,
                )
            except Exception as exc:
                summary["failures"].append(f"broker:{event.symbol}:{exc.__class__.__name__}")
                broker.halted = True
                continue
            _match_if_bar(broker, raw, event.symbol, nxt)
            book.pending_entry_symbols.append(event.symbol)
            book.pending_entry_companies.append(info.company_id)
            book.pending_entry_notional += decision.quantity * scored.estimated_entry
            book.trades_today += 1
            book.cash -= decision.quantity * scored.estimated_entry
            summary["orders"].append(_order_dict(order))
        _manage_exits(session, broker, raw, adjusted, last_session, limits, summary)
        session.add(SystemHealth(component="paper_session", status="ok" if not summary["failures"] else "degraded", detail=data_label))
    _finalise(factory, settings, summary)
    if summary["failures"] or summary["kill_switch"]:
        AlertHook(settings.alert_email, settings.telegram_bot_token, settings.telegram_chat_id).send(
            Alert("warning", "Setu paper session", "; ".join(summary["failures"]) or "kill switch engaged")
        )
    engine.dispose()
    return summary


_EVENT_CANDIDATE = {
    "results": "positive_quarter_drift",
    "order_win": "material_order",
    "buyback": "buyback_uptrend",
    "dividend": "dividend_uptrend",
}


def _ai_state(settings: Settings, provider_name: str, accepted: bool, veto: str | None, baseline: str) -> tuple[str, list[str]]:
    if provider_name == "disabled":
        return "NO_TRADE", ["ai_unavailable"]
    if provider_name == "deterministic_stub" and not settings.allow_stub_ai_entries:
        return "NO_TRADE", ["stub_cannot_authorise_entries"]
    if not accepted:
        return "NO_TRADE", ["ai_call_rejected"]
    if veto:
        return "NO_TRADE", [veto]
    if baseline != "BUY_CANDIDATE":
        return baseline, ["ai_cannot_upgrade_baseline"]
    return baseline, ["ai_confirmed_no_upgrade"]


def _add_signal(session, summary, event, fingerprint, version, state, scored, reasons, digest, session_date, label, analysis_id, event_id) -> bool:
    existing = session.scalar(select(StrategySignal).where(StrategySignal.fingerprint == fingerprint, StrategySignal.strategy_version == version))
    if existing:
        summary["rejections"].append({"symbol": event.symbol, "reason": "signal_already_recorded", "strategy": version})
        return False
    row = StrategySignal(
        corporate_event_id=event_id,
        ai_analysis_id=analysis_id,
        symbol=event.symbol or "",
        strategy_version=version,
        prompt_version=scored.strategy_version,
        config_digest=digest,
        fingerprint=fingerprint,
        state=state,
        score=scored.score,
        components=scored.components,
        reasons=reasons,
        session_date=session_date,
        data_label=label,
    )
    session.add(row)
    summary["signals"].append(
        {"symbol": event.symbol, "strategy_version": version, "state": state, "score": scored.score, "reasons": reasons}
    )
    return True


def _ensure_instruments(session: Session, meta: dict) -> dict[str, int]:
    ids: dict[str, int] = {}
    for symbol, info in meta.items():
        company = session.scalar(select(Company).where(Company.isin == info.company_id))
        if company is None:
            company = Company(name=info.name or symbol, isin=info.company_id, sector=info.sector)
            session.add(company)
            session.flush()
        instrument = session.scalar(select(Instrument).where(Instrument.exchange == "NSE", Instrument.symbol == symbol))
        if instrument is None:
            instrument = Instrument(
                company_id=company.id,
                exchange="NSE",
                token=None,
                symbol=symbol,
                series="EQ",
                instrument_type="EQ",
                status="active",
                tick_size=None,
                tick_size_source="unset_until_broker_master",
                liquidity_class=None,
                restrictions=None,
                yfinance_symbol=getattr(info, "yfinance_symbol", None),
            )
            session.add(instrument)
            session.flush()
        ids[symbol] = instrument.id
    return ids


def _store_bars(session, raw, instruments, label: str) -> None:
    for symbol, frame in raw.items():
        instrument_id = instruments.get(symbol)
        if instrument_id is None or frame.empty:
            continue
        last = frame.index[-1]
        row = frame.loc[last]
        exists = session.scalar(
            select(MarketBar).where(MarketBar.instrument_id == instrument_id, MarketBar.trade_date == last, MarketBar.source == label)
        )
        if exists:
            continue
        session.add(
            MarketBar(
                instrument_id=instrument_id,
                trade_date=last,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row["volume"]),
                source=label,
                source_url=None,
                source_timestamp=utcnow(),
                provisional=False,
            )
        )


def _store_events(session, outcomes, instruments, label, summary) -> dict[str, int]:
    ids: dict[str, int] = {}
    for outcome in outcomes:
        event = outcome.event
        existing = session.scalar(select(CorporateEvent).where(CorporateEvent.source == event.source, CorporateEvent.source_id == event.source_id))
        if existing:
            ids[outcome.fingerprint] = existing.id
            continue
        company = session.scalar(select(Company).where(Company.isin == event.company_key))
        row = CorporateEvent(
            company_id=None if company is None else company.id,
            symbol=event.symbol,
            isin=event.isin,
            event_type=event.event_type,
            title=event.title,
            summary=event.body,
            published_at=event.published_at,
            source=event.source,
            source_rank=event.source_rank,
            source_url=event.source_url,
            source_id=event.source_id,
            fingerprint=outcome.fingerprint,
            dedupe_role=outcome.role,
            duplicate_of=outcome.duplicate_of,
            signals=outcome.signals,
            order_value_inr=event.order_value_inr,
            materiality_ratio=None,
            materiality_note="annual revenue not available; materiality ratio not computed",
            raw_payload=event.raw,
            data_label=label,
        )
        session.add(row)
        session.flush()
        ids[outcome.fingerprint] = row.id
        if event.source_rank == "social":
            session.add(
                NewsItem(
                    company_id=None if company is None else company.id,
                    symbol=event.symbol,
                    headline=event.title,
                    body=event.body,
                    published_at=event.published_at,
                    source=event.source,
                    source_rank=event.source_rank,
                    source_url=event.source_url,
                    data_label=label,
                )
            )
        summary["events"].append(
            {
                "symbol": event.symbol,
                "event_type": event.event_type,
                "role": outcome.role,
                "source_rank": event.source_rank,
                "source_url": event.source_url,
                "published_at": None if event.published_at is None else event.published_at.isoformat(),
            }
        )
    return ids


def _book(session: Session, starting_equity: float, broker: PaperBroker) -> Book:
    ledger = session.scalars(select(TradeLedger)).all()
    cash = starting_equity
    realised = 0.0
    for row in ledger:
        notional = row.price * row.quantity
        if row.side == "BUY":
            cash -= notional + row.cost_total
        else:
            cash += notional - row.cost_total
            realised += row.realised_pnl or 0
    positions = []
    market = 0.0
    for position in session.scalars(select(Position).where(Position.status == "open")).all():
        positions.append(PositionSnap(position.symbol, position.company_id, position.sector, position.quantity, position.avg_price))
        market += position.quantity * position.avg_price
    equity = cash + market
    return Book(
        equity=equity,
        cash=cash,
        peak_equity=max(equity, starting_equity),
        day_start_equity=equity,
        week_start_equity=equity,
        month_start_equity=equity,
        positions=positions,
        kill_switch=False,
    )


def _manage_exits(session, broker, raw, adjusted, last_session, limits, summary) -> None:
    for position in session.scalars(select(Position).where(Position.status == "open")).all():
        if position.symbol not in raw or last_session not in raw[position.symbol].index:
            continue
        bar = raw[position.symbol].loc[last_session]
        adj = adjusted[position.symbol].loc[last_session]
        divisor = float(adj["adj_divisor"]) if "adj_divisor" in adj and adj["adj_divisor"] == adj["adj_divisor"] else 1.0
        atr = float(adj["atr14"]) * divisor if adj["atr14"] == adj["atr14"] else None
        if position.stop and float(bar["low"]) <= position.stop:
            _exit(session, broker, position, "stop", summary)
            continue
        if atr:
            trailed = float(bar["close"]) - limits.atr_stop_mult * atr
            if position.stop is None or trailed > position.stop:
                position.stop = trailed
        position.sessions_held += 1
        dma50 = float(adj["dma50"]) * divisor if adj["dma50"] == adj["dma50"] else None
        if (dma50 is not None and float(bar["close"]) < dma50) or position.sessions_held >= limits.max_hold_sessions:
            _exit(session, broker, position, "deterministic_exit", summary)


def _exit(session, broker, position, reason, summary) -> None:
    proposal = TradeProposal(
        symbol=position.symbol,
        side="SELL",
        is_entry=False,
        state="SELL_CANDIDATE",
        quantity=position.quantity,
        stop=position.stop,
        risk_authorised=True,
        risk_reasons=[reason],
        config_digest="exit",
        strategy_version=STRATEGY_VERSION,
        evidence={"reason": reason},
        data_label="MANAGED",
    )
    session.add(proposal)
    session.flush()
    session.commit()
    order = broker.submit(
        client_order_id=f"setu-exit-{proposal.id}-1",
        proposal_id=proposal.id,
        symbol=position.symbol,
        side="SELL",
        quantity=position.quantity,
        is_entry=False,
        stop_price=position.stop,
        scheduled_session=None,
        company_id=position.company_id,
        sector=position.sector,
    )
    summary["orders"].append(_order_dict(order))
    summary["signals"].append({"symbol": position.symbol, "strategy_version": STRATEGY_VERSION, "state": "SELL_CANDIDATE", "score": None, "reasons": [reason]})


def _match_if_bar(broker: PaperBroker, raw, symbol: str, session_date) -> None:
    frame = raw.get(symbol)
    if frame is None or session_date not in frame.index:
        return
    prev = [day for day in frame.index if day < session_date]
    if not prev:
        return
    previous = prev[-1]
    bar = frame.loc[session_date]
    broker.match_session(
        session_date,
        {
            symbol: {
                "open": float(bar["open"]),
                "high": float(bar["high"]),
                "low": float(bar["low"]),
                "close": float(bar["close"]),
                "previous_close": float(frame.loc[previous, "close"]),
                "previous_volume": float(frame.loc[previous, "volume"]),
            }
        },
    )


def _is_unaffordable(row: dict) -> bool:
    reasons = list(row.get("reasons") or [])
    if row.get("reason"):
        reasons.append(row["reason"])
    return any(reason in UNAFFORDABLE_REASONS for reason in reasons)


def _finalise(factory, settings: Settings, summary: dict) -> None:
    with session_scope(factory) as session:
        ledger = session.scalars(select(TradeLedger)).all()
        orders = session.scalars(select(Order)).all()
        positions = session.scalars(select(Position).where(Position.status == "open")).all()
        summary["costs"] = round(sum(row.cost_total for row in ledger), 4)
        summary["realised_pnl"] = round(sum(row.realised_pnl or 0 for row in ledger), 4)
        summary["broker_confirmed_fills"] = sum(1 for row in ledger if row.broker_confirmed)
        cash = settings.starting_equity
        for row in ledger:
            notional = row.price * row.quantity
            cash += (notional - row.cost_total) if row.side == "SELL" else -(notional + row.cost_total)
        market = sum(position.quantity * position.avg_price for position in positions)
        summary["starting_equity"] = settings.starting_equity
        summary["cash"] = round(cash, 2)
        summary["equity"] = round(cash + market, 2)
        summary["cost_drag_pct_of_start"] = None if settings.starting_equity <= 0 else summary["costs"] / settings.starting_equity
        summary["unaffordable_signals"] = sum(1 for row in summary.get("rejections") or [] if _is_unaffordable(row))
        summary["positions"] = [
            {"symbol": position.symbol, "quantity": position.quantity, "avg_price": position.avg_price, "stop": position.stop, "simulated": position.simulated}
            for position in positions
        ]
        summary["orders"] = [
            {
                "client_order_id": order.client_order_id,
                "side": order.side,
                "symbol": order.symbol,
                "quantity": order.quantity,
                "filled_quantity": order.filled_quantity,
                "status": order.status,
                "simulated": order.simulated,
                "broker_confirmed": False,
            }
            for order in orders
        ]
        summary["kill_switch"] = kill_switch_engaged(factory)
        summary["ai_versus_baseline"] = (
            "Baseline quant-and-event orders are independent of the model. "
            "AI-assisted entries stay blocked while the provider is disabled, stubbed, or over budget. "
            "A live model may veto a baseline candidate. It cannot create one or set quantity."
        )
        session.add(
            AuditLog(
                action="daily_report",
                detail={
                    "label": summary["data_label"],
                    "regime": summary.get("regime"),
                    "equity": summary.get("equity"),
                    "starting_equity": summary.get("starting_equity"),
                    "cost_drag_pct_of_start": summary.get("cost_drag_pct_of_start"),
                    "unaffordable_signals": summary.get("unaffordable_signals"),
                },
            )
        )


def _features(raw_bar, adj_bar, rs, day) -> FeatureSet:
    divisor = float(adj_bar["adj_divisor"]) if "adj_divisor" in adj_bar and adj_bar["adj_divisor"] == adj_bar["adj_divisor"] else 1.0

    def scaled(column):
        value = adj_bar[column]
        if value != value:
            return None
        return float(value) * divisor

    def dim(column):
        value = adj_bar[column]
        if value != value:
            return None
        return float(value)

    rs_value = None
    if rs is not None and day in rs.index and rs.loc[day] == rs.loc[day]:
        rs_value = float(rs.loc[day])
    return FeatureSet(
        close=float(raw_bar["close"]),
        dma20=scaled("dma20"),
        dma50=scaled("dma50"),
        dma200=scaled("dma200"),
        atr14=scaled("atr14"),
        slope60=dim("slope60"),
        ret20=dim("ret20"),
        ret60=dim("ret60"),
        ret120=dim("ret120"),
        rs_nifty60=rs_value,
        rs_sector60=None,
        rel_volume20=dim("rel_volume20"),
        abnormal_traded_value=dim("abnormal_traded_value"),
        adtv20=float(raw_bar["adtv20"]) if raw_bar["adtv20"] == raw_bar["adtv20"] else None,
        hv20=dim("hv20"),
        gap_frequency60=dim("gap_frequency60"),
    )


def _regime(bench: pd.DataFrame, day) -> str:
    if day not in bench.index:
        return "range"
    row = bench.loc[day]

    def val(col):
        value = row[col]
        return float(value) if value == value else float("nan")

    return classify_regime(val("close"), val("dma200"), val("slope60"), val("ret60"), val("hv20"))


def _dates(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out.index = [_as_date(ts) for ts in out.index]
    return out[~pd.Index(out.index).duplicated(keep="last")].sort_index()


def _as_date(value):
    from datetime import date as date_cls
    from datetime import datetime as datetime_cls

    if isinstance(value, datetime_cls):
        return value.date()
    if type(value) is date_cls:
        return value
    if hasattr(value, "date"):
        return value.date()
    return value


def _last_bar_session(benchmark: pd.DataFrame, moment: datetime):
    frame = _dates(benchmark)
    expected = expected_last_session(moment)
    days = [day for day in frame.index if day <= expected]
    return days[-1] if days else None


def _stale(benchmark: pd.DataFrame, moment: datetime) -> bool:
    frame = _dates(benchmark)
    if frame.empty:
        return True
    return frame.index[-1] < expected_last_session(moment)


def _month_cost(factory) -> float:
    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with session_scope(factory) as session:
        total = session.scalar(select(func.sum(AIAnalysis.cost_usd)).where(AIAnalysis.created_at >= start))
    return float(total or 0)


def _order_dict(order: Order) -> dict:
    return {
        "client_order_id": order.client_order_id,
        "side": order.side,
        "symbol": order.symbol,
        "quantity": order.quantity,
        "status": order.status,
        "simulated": True,
        "broker_confirmed": False,
    }


def prepare_detected(raw_rows: list, listings_by_symbol: dict, listings_by_isin: dict) -> list[DetectedEvent]:
    """Turn fetched announcements into detected events. Text is classified, not trusted."""
    detected: list[DetectedEvent] = []
    for row in raw_rows:
        if row.published_at is None:
            continue
        classification = classify_text(row.title, row.body, row.title)
        isin = row.isin if row.isin in listings_by_isin else None
        symbol = row.symbol if row.symbol in listings_by_symbol else None
        if isin and symbol is None:
            symbol = listings_by_isin[isin]
        if symbol is None and isin is None:
            continue
        listing = listings_by_symbol.get(symbol) if symbol else None
        company_key = isin or (listing.isin if listing else symbol)
        detected.append(
            DetectedEvent(
                company_key=company_key,
                symbol=symbol,
                isin=isin or (listing.isin if listing else None),
                event_type=classification.event_type,
                title=row.title,
                body=row.body,
                published_at=row.published_at,
                source=row.source,
                source_rank=row.source_rank,
                source_url=row.source_url,
                source_id=row.source_id,
                exchange=row.exchange,
                order_value_inr=classification.order_value_inr,
                raw=row.raw,
            )
        )
    return detected
