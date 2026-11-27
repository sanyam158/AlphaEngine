"""Live SIP support (deposits, monthly auto-deposit) and the daily job's corporate-action guard."""

from __future__ import annotations

from datetime import date

import pytest

from alphaengine.app import AppContext
from alphaengine.data.db import session_scope
from alphaengine.data.store import PriceStore
from alphaengine.notify.notifier import LogNotifier
from alphaengine.portfolio.service import PortfolioService
from alphaengine.portfolio.store import PortfolioError, day_change, get_portfolio, snapshots
from alphaengine.scheduler.jobs import eod_job
from tests.integration.test_paper_trading import ctx, days

__all__ = ["ctx"]


def test_deposit_is_capital_not_gain(ctx: AppContext) -> None:
    svc = PortfolioService(ctx)
    svc.create("sip1", "fixed_mix", 50_000)
    d = days(ctx)
    svc.process_day("sip1", d[300])
    svc.deposit("sip1", 20_000, d[301])
    rep = svc.process_day("sip1", d[301])
    with session_scope(ctx.session_factory) as s:
        rec = get_portfolio(s, "sip1")
        assert float(rec.initial_capital) == 70_000
        assert float(rec.cash) == pytest.approx(70_000)  # nothing bought yet
        assert rec.settings["flows"][0]["amount"] == 20_000
        snaps = snapshots(s, rec)
        assert day_change(rec, snaps) == pytest.approx(0.0, abs=1e-9)  # the ₹20k isn't a gain
    assert rep.day_change == pytest.approx(0.0, abs=1e-9)
    with pytest.raises(PortfolioError, match="positive"):
        svc.deposit("sip1", 0, d[301])


def test_monthly_sip_deposited_once_on_first_trading_day(ctx: AppContext) -> None:
    svc = PortfolioService(ctx)
    svc.create("sip2", "fixed_mix", 50_000)
    svc.set_sip("sip2", 20_000)
    d = days(ctx)
    first = next(x for i, x in enumerate(d) if i > 250 and x.month != d[i - 1].month)
    later = d[d.index(first) + 1]
    assert svc.sip_due("sip2", later) == 0.0  # not the first trading day
    assert svc.sip_due("sip2", first) == 20_000
    seen: list[list[str]] = []
    note = LogNotifier(ctx.settings.data_dir / "n.log")
    out = eod_job(
        ctx,
        first,
        ingest=False,
        notifier=note,
        service=svc,
        refresh_actions=lambda syms: seen.append(syms) or None,
    )
    assert out.status == "ok"
    assert "SIP deposit ₹20,000" in out.sections[0]
    assert svc.sip_due("sip2", first) == 0.0  # already funded this month
    with session_scope(ctx.session_factory) as s:
        assert float(get_portfolio(s, "sip2").initial_capital) == 70_000
    assert seen == []  # nothing held yet on the first run, so nothing to refresh
    with pytest.raises(PortfolioError):
        svc.set_sip("sip2", -1)


def test_unrecorded_split_is_flagged(ctx: AppContext) -> None:
    svc = PortfolioService(ctx)
    svc.create("paper3", "fixed_mix", 1_000_000)
    d = days(ctx)
    svc.process_day("paper3", d[300])
    svc.rebalance("paper3", d[300])
    svc.process_day("paper3", d[301])  # fills at the open
    held = svc.held_symbols("paper3")
    assert held
    sym = held[0]
    store = PriceStore(ctx.settings.data_dir / "curated", "equities")
    bars = store.read([sym], d[302], d[302])
    for col in ("open", "high", "low", "close"):
        bars[col] = bars[col] / 2  # a 1:2 split nobody told us about
    store.write(bars)
    rep = svc.process_day("paper3", d[302])
    assert any(f"[warning] {sym} moved -5" in n for n in rep.notes), rep.notes
    assert date(2000, 1, 1) < d[302]
