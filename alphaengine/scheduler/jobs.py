"""The end-of-day job and a minimal scheduler loop.

``eod_job`` is idempotent per date. It:

1. ingests bhavcopies up to the run date (``waiting`` if today's file isn't published yet)
2. refreshes corporate actions (Yahoo) for every held stock, so a split isn't mistaken for a
   crash; a >25% move with no recorded action is flagged in the summary
3. for every active portfolio: deposits its monthly SIP on the first trading day of the month,
   applies corporate actions, fills paper orders at today's open, marks to market, snapshots
3. on each portfolio's rebalance day (and on its first day) computes the target and the trade
   list, runs risk checks, and creates orders (paper: filled tomorrow; manual: your checklist)
4. sends one summary message (Telegram or the notifications log)

Run it once a day after ~19:00 IST with ``alphaengine scheduler run-eod`` (Windows Task
Scheduler / cron), or keep ``alphaengine scheduler start`` running.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from alphaengine.app import AppContext
from alphaengine.core.clock import IST, Clock, SystemClock
from alphaengine.core.logging import get_logger
from alphaengine.core.types import make_symbol
from alphaengine.data.db import session_scope
from alphaengine.data.models import JobRun
from alphaengine.data.pipeline import BhavcopyIngestor
from alphaengine.data.sources.nse_bhavcopy import NseBhavcopySource
from alphaengine.notify.notifier import Notifier, build_notifier
from alphaengine.portfolio.service import PortfolioService
from alphaengine.portfolio.store import list_portfolios

log = get_logger(__name__)
JOB = "eod"


@dataclass
class JobOutcome:
    run_date: date
    status: str  # ok | waiting | skipped | error
    message: str = ""
    sections: list[str] = field(default_factory=list)


def _record(ctx: AppContext, run_date: date, status: str, message: str) -> None:
    with session_scope(ctx.session_factory) as s:
        row = s.scalars(
            select(JobRun).where(JobRun.job == JOB, JobRun.run_date == run_date)
        ).one_or_none()
        if row is None:
            row = JobRun(job=JOB, run_date=run_date, status=status, attempts=0)
            s.add(row)
        row.status, row.message, row.attempts = status, message[:4000], (row.attempts or 0) + 1


def _already_done(ctx: AppContext, run_date: date) -> bool:
    with session_scope(ctx.session_factory) as s:
        row = s.scalars(
            select(JobRun).where(JobRun.job == JOB, JobRun.run_date == run_date)
        ).one_or_none()
        return row is not None and row.status == "ok"


def eod_job(
    ctx: AppContext,
    run_date: date | None = None,
    *,
    force: bool = False,
    ingest: bool = True,
    ingestor: BhavcopyIngestor | None = None,
    notifier: Notifier | None = None,
    service: PortfolioService | None = None,
    clock: Clock | None = None,
    refresh_actions: Callable[[list[str]], str | None] | None = None,
) -> JobOutcome:
    day = run_date or (clock or SystemClock()).today()
    notify = notifier or build_notifier(ctx.settings)
    if not force and _already_done(ctx, day):
        return JobOutcome(day, "skipped", "already done")
    try:
        if ingest:
            last = (
                ctx.equities.date_range() or (day - timedelta(days=7), day - timedelta(days=7))
            )[1]
            ing = ingestor or BhavcopyIngestor(
                NseBhavcopySource(), ctx.raw, ctx.equities, ctx.session_factory
            )
            ing.run(min(last + timedelta(days=1), day), day, include_weekends=True)
        if day not in set(ctx.equities.trading_days()):
            is_weekday = day.weekday() < 5
            status = "waiting" if is_weekday else "ok"
            msg = (
                "no bhavcopy for today yet (holiday or not published)" if is_weekday else "weekend"
            )
            _record(ctx, day, status, msg)
            return JobOutcome(day, status, msg)

        svc = service or PortfolioService(ctx)
        with session_scope(ctx.session_factory) as s:
            names = [p.name for p in list_portfolios(s, active_only=True)]
        sections = []
        refresh = refresh_actions or (
            _refresh_actions_yahoo(ctx) if ingest and not ingestor else None
        )
        if refresh is not None:
            held = sorted({sym for name in names for sym in svc.held_symbols(name)})
            problem = refresh(held) if held else None
            if problem:
                sections.append(f"[warning] corporate-action refresh: {problem}")
        for name in names:
            sip = svc.sip_due(name, day)
            if sip:
                svc.deposit(name, sip, day, note="sip")
            report = svc.process_day(name, day)
            if sip:
                report.notes.insert(0, f"SIP deposit ₹{sip:,.0f}")
            text = report.describe()
            if svc.is_rebalance_day(name, day):
                res = svc.rebalance(name, day)
                text += "\n" + res.describe()
            sections.append(text)
        message = f"AlphaEngine EOD {day}\n\n" + ("\n\n".join(sections) or "no active portfolios")
        notify.send(message)
        _record(ctx, day, "ok", f"{len(names)} portfolio(s)")
        return JobOutcome(day, "ok", f"{len(names)} portfolio(s)", sections)
    except Exception as exc:
        log.error("eod job failed", day=str(day), error=repr(exc))
        _record(ctx, day, "error", repr(exc))
        try:
            notify.send(f"AlphaEngine EOD {day} FAILED: {exc!r}")
        except Exception as nexc:
            log.error("notification failed", error=repr(nexc))
        return JobOutcome(day, "error", repr(exc))


def _repair_actions(ctx: AppContext, symbols: list[str]) -> int:
    """Check the held stocks' splits/bonuses against their prices (feeds get same-day split +
    bonus wrong) and store corrections. Returns how many were written."""
    from alphaengine.data.action_repair import as_action_rows, find_repairs  # noqa: PLC0415
    from alphaengine.data.prices import load_prices  # noqa: PLC0415
    from alphaengine.data.repositories import (  # noqa: PLC0415
        load_corporate_actions,
        upsert_corporate_actions,
    )

    bars = load_prices(
        ctx.equities,
        ctx.session_factory,
        symbols,
        adjust="none",
        columns=["open", "close", "value"],
    )
    with session_scope(ctx.session_factory) as s:
        acts = load_corporate_actions(s, symbols)
    repairs = find_repairs(bars, acts) if not bars.empty and not acts.empty else []
    if repairs:
        with session_scope(ctx.session_factory) as s:
            upsert_corporate_actions(s, as_action_rows(repairs), source="price_check")
        for r in repairs:
            log.warning("corporate action repaired", detail=r.describe())
    return len(repairs)


def _refresh_actions_yahoo(ctx: AppContext) -> Callable[[list[str]], str | None]:
    def run(symbols: list[str]) -> str | None:
        try:
            from alphaengine.data.pipeline import ingest_corporate_actions  # noqa: PLC0415
            from alphaengine.data.sources.yahoo import YahooSource  # noqa: PLC0415

            _, failed = ingest_corporate_actions(
                YahooSource(), ctx.session_factory, [make_symbol(x) for x in symbols], pause=0.3
            )
            _repair_actions(ctx, symbols)
        except Exception as exc:  # optional dependency / network: never block the job
            log.warning("corporate action refresh failed", error=repr(exc))
            return repr(exc)
        return f"failed for {', '.join(failed)}" if failed else None

    return run


class AlreadyRunningError(RuntimeError):
    pass


@contextmanager
def single_instance(lock: Path, stale_after: timedelta = timedelta(hours=3)) -> Iterator[None]:
    """Let only one EOD job run at a time. When a PC that was off comes back, Task Scheduler
    starts the missed 19:45 run *and* the 21:30 retry together; both would pass the
    "already done" check and could fill the same paper orders twice. A lock older than
    ``stale_after`` is from a crashed run and is taken over."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        age = datetime.now(tz=IST) - datetime.fromtimestamp(lock.stat().st_mtime, tz=IST)
        if age < stale_after:
            raise AlreadyRunningError(f"another EOD job is running (lock {lock})") from None
        lock.unlink(missing_ok=True)
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def next_run(now: datetime, at: str = "19:30") -> datetime:
    """Next weekday at ``at`` (IST) strictly after ``now``."""
    hh, mm = (int(x) for x in at.split(":"))
    cand = now.astimezone(IST).replace(hour=hh, minute=mm, second=0, microsecond=0)
    if cand <= now:
        cand += timedelta(days=1)
    while cand.weekday() >= 5:
        cand += timedelta(days=1)
    return cand


def run_scheduler(
    ctx: AppContext,
    *,
    at: str = "19:30",
    retry_minutes: int = 30,
    give_up_at: str = "23:30",
    clock: Clock | None = None,
    sleep: Callable[[float], None] = time.sleep,
    max_cycles: int | None = None,
    job: Callable[..., JobOutcome] = eod_job,
) -> None:
    """Blocking loop: run the EOD job each weekday evening, retrying while data is pending."""
    clk = clock or SystemClock()
    cycles = 0
    while max_cycles is None or cycles < max_cycles:
        cycles += 1
        target = next_run(clk.now(), at)
        sleep(max((target - clk.now()).total_seconds(), 0))
        gh, gm = (int(x) for x in give_up_at.split(":"))
        deadline = target.replace(hour=gh, minute=gm)
        while True:
            outcome = job(ctx, target.date())
            log.info("eod job", status=outcome.status, message=outcome.message)
            if (
                outcome.status != "waiting"
                or clk.now() + timedelta(minutes=retry_minutes) > deadline
            ):
                break
            sleep(retry_minutes * 60)
