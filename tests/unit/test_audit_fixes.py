"""Regression tests for bugs found in the Nov 2026 system audit."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from alphaengine.backtest.config import BacktestConfig
from alphaengine.backtest.engine import simulate
from alphaengine.core.errors import StrategyError
from alphaengine.data.repositories import isin_chains
from alphaengine.features.data import MarketData
from alphaengine.strategy.config import build_strategy, config_hash, load_config, parse_config
from alphaengine.strategy.core import Schedule
from alphaengine.strategy.pipeline import PipelineStrategy
from alphaengine.strategy.stages import FixedWeights, StaticUniverse
from tests.helpers import make_bars

FRICTIONLESS = {
    "broker": "none",
    "statutory_costs": False,
    "slippage": "fixed",
    "slippage_bps": 0,
    "taxes": False,
    "cash_rate": 0.0,
    "cash_buffer": 0.0,
    "min_trade_value": 0.0,
    "max_participation": 1.0,
    "benchmark": "B",
}


# ---------------------------------------------------------------- strategy configs
def test_unknown_stage_parameter_is_an_error() -> None:
    """A typo used to fall back silently to the default (``bufer: 40`` -> no buffer)."""
    raw = {
        "name": "x_typo",
        "universe": {"type": "static", "symbols": ["A"]},
        "selector": {"type": "top_n", "n": 5, "bufer": 40},
    }
    with pytest.raises(StrategyError, match="unknown parameter"):
        build_strategy(parse_config(raw))


def test_config_hash_ignores_fields_added_later_at_defaults() -> None:
    """Adding optional config fields must not change existing strategies' hashes (they link
    stored backtest runs and portfolios to their exact config)."""
    cfg = load_config("low_vol_momentum")
    assert config_hash(cfg) == "f01b1274acfec8b7"  # hash stored with the Nov 2026 runs
    changed = cfg.model_copy(update={"cooldown_days": 6})
    assert config_hash(changed) != config_hash(cfg)


# ---------------------------------------------------------------- data identity
def test_isin_chains_follow_contiguous_isin_changes_only() -> None:
    d = date
    rows = [
        # face-value split: new ISIN the next day, later renamed
        ("INE192B01023", "WELSPUNIND", d(2011, 6, 22), d(2016, 3, 21)),
        ("INE192B01031", "WELSPUNLIV", d(2016, 3, 22), d(2026, 11, 26)),
        # same issuer, relisted years later: a different shareholding
        ("INE202B01012", "DHFL", d(2011, 6, 22), d(2021, 6, 11)),
        ("INE202B01020", "PIRAMALFIN", d(2025, 11, 7), d(2026, 11, 26)),
        # overlapping lines (e.g. ordinary + DVR) are never merged
        ("INE224E01010", "GATECH", d(2016, 7, 1), d(2026, 11, 26)),
        ("INE224E01028", "GATECHDVR", d(2017, 10, 1), d(2026, 11, 26)),
        ("INF204K01EY0", "NIFTYBEES", d(2011, 6, 22), d(2026, 11, 26)),
    ]
    m = isin_chains(rows)
    assert m["INE192B01023"] == m["INE192B01031"] == "WELSPUNLIV"
    assert m["INE202B01012"] == "DHFL"
    assert m["INE202B01020"] == "PIRAMALFIN"
    assert m["INE224E01010"] == "GATECH"
    assert m["INE224E01028"] == "GATECHDVR"
    assert m["INF204K01EY0"] == "NIFTYBEES"


# ---------------------------------------------------------------- engine
def _buy_and_hold(symbols: dict[str, float]) -> PipelineStrategy:
    return PipelineStrategy(
        "hold", StaticUniverse(list(symbols)), FixedWeights(symbols), schedule=Schedule("yearly")
    )


def test_delisted_holding_is_settled_not_frozen() -> None:
    a = [100.0] * 5 + [float("nan")] * 10  # stops trading after day 5
    b = [50.0] * 15
    md = MarketData.from_bars(make_bars({"A": a, "B": b}), execution=True)
    cfg = BacktestConfig(start=date(2024, 1, 1), initial_capital=10_000, **FRICTIONLESS)
    res = simulate(_buy_and_hold({"A": 0.5, "B": 0.5}), md, cfg)
    t = res.trades
    settled = t[t["reason"].str.startswith("delisted")]
    assert list(settled["symbol"]) == ["A"]
    assert settled["date"].iloc[0] == md.dates[5]  # the first day without a bar
    assert settled["price"].iloc[0] == pytest.approx(100.0)
    assert any("stopped trading" in n for n in res.notes)
    # nothing is left at a stale price; value is conserved
    assert res.equity["value"].iloc[-1] == pytest.approx(10_000)
    assert not any("dropped SELL A" in n for n in res.notes)


def test_split_between_signal_and_fill_scales_the_sell() -> None:
    """An exit queued the evening before a 1:2 split must sell all post-split shares."""
    n = 30
    a = [100.0] * 10 + [50.0] * (n - 10)  # 2-for-1 split on day 10
    b = [50.0] * n
    md = MarketData.from_bars(
        make_bars({"A": a, "B": b}),
        actions=pd.DataFrame(
            [
                {
                    "symbol": "A",
                    "ex_date": pd.bdate_range("2024-01-01", periods=n)[10],
                    "kind": "SPLIT",
                    "ratio": 2.0,
                    "amount": None,
                }
            ]
        ),
        execution=True,
    )

    class SwitchOnDay9:
        name = "switch"

        def rebalance_dates(self, dates: pd.DatetimeIndex) -> list[pd.Timestamp]:
            return [dates[9]]

        def target(self, ctx):  # type: ignore[no-untyped-def]
            from alphaengine.strategy.core import TargetPortfolio

            w = {"A": 1.0} if ctx.as_of < md.dates[9] else {"B": 1.0}
            return TargetPortfolio(ctx.as_of, w)

    cfg = BacktestConfig(start=date(2024, 1, 1), initial_capital=10_000, **FRICTIONLESS)
    res = simulate(SwitchOnDay9(), md, cfg)
    t = res.trades
    bought = int(t.loc[(t["symbol"] == "A") & (t["side"] == "BUY"), "quantity"].sum())
    sold = int(t.loc[(t["symbol"] == "A") & (t["side"] == "SELL"), "quantity"].sum())
    assert sold == 2 * bought  # whole position, in post-split shares
    assert res.equity["value"].iloc[-1] == pytest.approx(10_000)


# ---------------------------------------------------------------- corporate-action repair
def _bars(prices: dict[str, list[float]]) -> pd.DataFrame:
    dates = pd.bdate_range("2024-01-01", periods=len(next(iter(prices.values()))))
    rows = [
        {"date": d, "symbol": s, "open": p, "close": p, "value": 1e9 if s != "THIN" else 1.0}
        for s, ps in prices.items()
        for d, p in zip(dates, ps, strict=True)
    ]
    return pd.DataFrame(rows)


def test_action_repair_corrects_adds_and_leaves_crashes_alone() -> None:
    from alphaengine.data.action_repair import find_repairs, standard_ratio

    n = 20
    combo = [1000.0] * 10 + [100.0] * (n - 10)  # split 2x + bonus 5x = 10x on day 10
    missing = [400.0] * 12 + [200.0] * (n - 12)  # 2x split nobody recorded
    crash = [300.0] * 8 + [225.0] * (n - 8)  # a real -25% fall (gap 1.33x)
    noisy = [90.0, 60.0] * (n // 2)  # alternating 1.5x "gaps": noise
    thin = [400.0] * 12 + [200.0] * (n - 12)  # clean 2x, but illiquid
    bars = _bars({"COMBO": combo, "MISS": missing, "CRASH": crash, "NOISY": noisy, "THIN": thin})
    d = pd.bdate_range("2024-01-01", periods=n)
    acts = pd.DataFrame(
        [{"symbol": "COMBO", "ex_date": d[10], "kind": "SPLIT_OR_BONUS", "ratio": 2.0}]
    )
    reps = {(r.symbol, r.action): r for r in find_repairs(bars, acts, liquid_top_n=4)}
    assert reps[("COMBO", "correct")].new_ratio == 10
    assert reps[("MISS", "add")].new_ratio == 2 and reps[("MISS", "add")].ex_date == d[12]
    assert not any(s in {"CRASH", "NOISY", "THIN"} for s, _ in reps)
    assert standard_ratio(1.97, 0.04) == 2 and standard_ratio(1.8, 0.04) is None


@pytest.mark.parametrize(
    ("kind", "ratio", "qty", "want"),
    [
        ("bonus", 4 / 3, 300, 400),  # 1:3 bonus; the float product is 399.99999999999994
        ("bonus", 4 / 3, 3, 4),
        ("split", 4 / 3, 3, 4),
        ("bonus", 5 / 3, 30, 50),
        ("bonus", 1.5, 3, 4),  # 1:2 bonus on 3 shares: 1.5 extra, fraction paid in cash
        ("split", 10.0, 7, 70),
    ],
)
def test_share_entitlements_use_exact_ratios(kind: str, ratio: float, qty: int, want: int) -> None:
    from decimal import Decimal

    from alphaengine.portfolio.lots import LotBook

    book = LotBook()
    book.buy("X", qty, Decimal("100"), date(2024, 1, 1))
    if kind == "bonus":
        book.apply_bonus("X", ratio, date(2024, 6, 1))
    else:
        book.apply_split("X", ratio)
    assert book.quantity("X") == want


# ---------------------------------------------------------------- non-equity funds (gold ETFs)
def _disp(sym: str, acquired: date, sold: date, cost: float, proceeds: float):  # type: ignore[no-untyped-def]
    from decimal import Decimal

    from alphaengine.portfolio.lots import Disposal

    return Disposal(
        sym, 100, acquired, sold, Decimal(str(cost)), Decimal(str(proceeds)), Decimal(0), Decimal(0)
    )


def _gold(s: str) -> bool:
    return s == "GOLDBEES"


@pytest.mark.parametrize(
    ("acquired", "sold", "cost", "proceeds", "fy", "expected"),
    [
        # > 36 months before Jul 2024: 20% on the gain over indexed cost (CII 264 -> 289)
        # 150000 - 100000 * 289 / 264 = 40530.30 -> 8106 + 4% cess 324
        (date(2016, 6, 1), date(2020, 1, 15), 100_000, 150_000, 2019, 8106 + 324),
        # 24 months before Jul 2024: short-term at the 30% slab: 15000 + 600
        (date(2018, 1, 15), date(2020, 1, 15), 100_000, 150_000, 2019, 15_600),
        # bought after 1 Apr 2023, sold before 1 Apr 2025: always slab (sec 50AA)
        (date(2023, 6, 1), date(2024, 12, 2), 100_000, 110_000, 2024, 3_120),
        # bought before Apr 2023, sold after 23 Jul 2024 after > 12 months: 12.5%, no exemption
        (date(2023, 1, 2), date(2025, 2, 3), 100_000, 200_000, 2024, 12_500 + 500),
    ],
)
def test_gold_etf_tax_rules(
    acquired: date, sold: date, cost: float, proceeds: float, fy: int, expected: int
) -> None:
    from alphaengine.market.tax import compute_fy_tax

    d = _disp("GOLDBEES", acquired, sold, cost, proceeds)
    assert int(compute_fy_tax([d], fy, non_equity=_gold).total_tax) == expected
    # without the classifier it would wrongly be taxed as equity
    assert int(compute_fy_tax([d], fy).total_tax) != expected


def test_equity_exemption_not_used_by_gold_and_no_stt_on_gold() -> None:
    from decimal import Decimal

    from alphaengine.core.types import Side
    from alphaengine.market.costs import CostModel
    from alphaengine.market.tax import compute_fy_tax, is_non_equity_fund_symbol

    eq = _disp("INFY", date(2022, 1, 3), date(2025, 2, 3), 100_000, 200_000)  # 100k LTCG
    gold = _disp("GOLDBEES", date(2023, 1, 2), date(2025, 2, 3), 100_000, 200_000)  # 100k
    res = compute_fy_tax([eq, gold], 2024, non_equity=_gold)
    assert res.exemption_used == Decimal("100000")  # equity gain fully exempt (limit 1.25 L)
    assert int(res.total_tax) == 13_000  # gold: 12.5% + cess, no exemption
    cm = CostModel(stt_exempt=_gold)
    assert cm.charges(Side.BUY, 100, Decimal("80"), date(2025, 1, 6), symbol="GOLDBEES").stt == 0
    assert cm.charges(Side.BUY, 100, Decimal("280"), date(2025, 1, 6), symbol="NIFTYBEES").stt > 0
    assert is_non_equity_fund_symbol("GOLDBEES") and is_non_equity_fund_symbol("LIQUIDBEES")
    assert not is_non_equity_fund_symbol("NIFTYBEES")
    assert is_non_equity_fund_symbol("N100") and is_non_equity_fund_symbol("HNGSNGBEES")


def test_grandfathering_fmv_only_divided_by_splits_before_the_sale() -> None:
    """NIFTYBEES split 1:10 in Dec 2019: a July 2018 sale must use the full 2018 FMV (the
    engine used to divide by every later split, overstating tax and peeking at the future)."""
    from decimal import Decimal

    from alphaengine.market.tax import split_adjusted_fmv

    f = split_adjusted_fmv(
        {"NIFTYBEES": Decimal("1150")}, {"NIFTYBEES": [(date(2019, 12, 19), Decimal(10))]}
    )
    assert f("NIFTYBEES", date(2018, 7, 2)) == Decimal("1150")
    assert f("NIFTYBEES", date(2019, 12, 19)) == Decimal("115")
    assert f("OTHER", date(2020, 1, 1)) is None


def test_feed_refresh_never_overwrites_a_correction(session_factory) -> None:  # type: ignore[no-untyped-def]
    """Yahoo says TITAN's 2011 event was 10x; the prices say 20x. Re-downloading from Yahoo
    (the daily job does it for held stocks) used to put the wrong 10x back."""
    from alphaengine.data.db import session_scope
    from alphaengine.data.repositories import load_corporate_actions, upsert_corporate_actions

    row = {
        "symbol": "TITAN",
        "ex_date": date(2011, 6, 23),
        "kind": "SPLIT_OR_BONUS",
        "amount": None,
    }
    with session_scope(session_factory) as s:
        upsert_corporate_actions(s, pd.DataFrame([{**row, "ratio": 10.0}]), source="yahoo")
        upsert_corporate_actions(s, pd.DataFrame([{**row, "ratio": 20.0}]), source="price_check")
        upsert_corporate_actions(s, pd.DataFrame([{**row, "ratio": 10.0}]), source="yahoo")
    with session_scope(session_factory) as s:
        acts = load_corporate_actions(s, ["TITAN"])
    assert list(acts["ratio"]) == [20.0]


def test_eod_single_instance_lock(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Both scheduled tasks start together after the PC was off: only one may run."""
    import os
    import time

    from alphaengine.scheduler.jobs import AlreadyRunningError, single_instance

    lock = tmp_path / "eod.lock"
    with single_instance(lock):
        assert lock.exists()
        with pytest.raises(AlreadyRunningError), single_instance(lock):
            pass
    assert not lock.exists()  # released
    lock.write_text("999")  # a crashed run's lock, 4 hours old
    old = time.time() - 4 * 3600
    os.utime(lock, (old, old))
    with single_instance(lock):
        pass
    assert not lock.exists()
