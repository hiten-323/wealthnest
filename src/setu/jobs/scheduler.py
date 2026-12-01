from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger("setu.scheduler")


def start_scheduler(job=None) -> BackgroundScheduler:
    """Weekday 16:10 IST, after the NSE cash close.

    The active book screens cash equities. The trading float stays in the broker.
    The direct-plan switch stays registered and does not place a fund order.
    A caller may still pass a job; the existing test uses that hook.
    """
    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    if job is None:
        from setu.jobs.daily_equity import run_daily_equity

        _add_close_job(scheduler, run_daily_equity, "equity-paper-session")
        _add_close_job(scheduler, _dormant_mf_book, "mf-paper-session")
        _add_pilot_jobs(scheduler)
    else:
        _add_close_job(scheduler, job, "mf-paper-session")
    for phase, hour, minute in (("pre_market", 8, 45), ("intraday", 12, 0), ("post_close", 16, 20)):
        scheduler.add_job(
            _cycle_job,
            "cron",
            args=[phase],
            day_of_week="mon-fri",
            hour=hour,
            minute=minute,
            id=f"cycle-{phase}",
            misfire_grace_time=6 * 3600,
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
    scheduler.start()
    logger.info("scheduler started for the daily cash-equity paper book at 16:10 Asia/Kolkata")
    return scheduler


def _add_pilot_jobs(scheduler: BackgroundScheduler) -> None:
    """09:16 decides from the prior close. 16:12 settles the official open and close."""
    scheduler.add_job(
        _paper_pilot_job,
        "cron",
        day_of_week="mon-fri",
        hour=9,
        minute=16,
        id="paper-pilot-open",
        misfire_grace_time=6 * 3600,
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.add_job(
        _paper_pilot_job,
        "cron",
        day_of_week="mon-fri",
        hour=16,
        minute=12,
        id="paper-pilot-settle",
        misfire_grace_time=6 * 3600,
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )


def _paper_pilot_job() -> None:
    try:
        from setu.jobs.paper_pilot import run_paper_pilot

        run_paper_pilot()
    except Exception:
        logger.exception("paper pilot failed closed")


def _add_close_job(scheduler: BackgroundScheduler, job, job_id: str) -> None:
    scheduler.add_job(
        job,
        "cron",
        day_of_week="mon-fri",
        hour=16,
        minute=10,
        id=job_id,
        misfire_grace_time=6 * 3600,
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )


def _dormant_mf_book() -> dict:
    """The direct-plan switch is not the active book. Cash is not parked in a fund."""
    logger.info("mf_nifty_trend dormant; unused cash stays cash; orders=0")
    return {
        "strategy_id": "mf_nifty_trend",
        "active": False,
        "decision": "NO_TRADE",
        "orders": [],
        "live_order_sent": False,
        "cash_policy": "unused cash stays cash",
    }


def _cycle_job(phase: str) -> None:
    """Status only. A failure is logged and no order is sent."""
    try:
        from setu.config import get_settings
        from setu.db.session import init_db, make_engine, session_factory
        from setu.jobs.cycle import run_phase

        settings = get_settings()
        engine = make_engine(settings.database_url)
        init_db(engine)
        run_phase(phase, settings, session_factory(engine))
    except Exception:
        logger.exception("cycle %s failed closed", phase)
