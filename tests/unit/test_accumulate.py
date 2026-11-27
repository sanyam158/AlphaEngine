"""Accumulate (SIP) mode: schedule anchor, sell rule, slot sizing, engine behaviour, causality."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from alphaengine.backtest.config import BacktestConfig
from alphaengine.backtest.engine import simulate
from alphaengine.backtest.vectorized import run_vectorized
from alphaengine.core.errors import StrategyError
from alphaengine.features.data import MarketData
from alphaengine.strategy.accumulate import Accumulate, SellCondition
from alphaengine.strategy.config import build_strategy, load_strategy, parse_config
from alphaengine.strategy.core import Schedule, StrategyContext
from alphaengine.strategy.pipeline import PipelineStrategy
from alphaengine.strategy.stages import FeatureFilter, FeatureScore, StaticUniverse, TopN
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
}

BELOW_SMA = SellCondition("price_to_sma", "<", -0.10, {"window": 5})


def test_schedule_first_trading_day() -> None:
    days = pd.bdate_range("2024-01-01", "2024-03-31")
    first = Schedule("monthly", "first").dates(days)
    last = Schedule("monthly").dates(days)
    assert [d.day for d in first] == [1, 1, 1]
    assert [d.day for d in last] == [31, 29, 29]
    assert Schedule("quarterly", "first").dates(days) == [pd.Timestamp("2024-01-01")]


class TestAccumulateWeights:
    def _md(self) -> MarketData:
        n = 30
        up = [100.0 + i for i in range(n)]
        crash = [100.0] * 25 + [80.0, 70.0, 60.0, 50.0, 40.0]  # far below its 5-day SMA
        return MarketData.from_bars(
            make_bars({"A": up, "B": up, "C": up, "D": up, "X": crash}),
            industries={"A": "Pharma", "B": "Pharma", "C": "Banks", "D": "IT", "X": "IT"},
        )

    def test_sell_rule_slots_rank_order_and_no_trim(self) -> None:
        md = self._md()
        acc = Accumulate(max_positions=3, sell_when=[BELOW_SMA], cash_reserve=0.0)
        # Holding A above its slot (never trimmed) and X (sell signal); 40% cash.
        ctx = StrategyContext(md.dates[-1], md, {"A": 0.5, "X": 0.1})
        w = acc.weights(ctx, ["B", "X", "C", "D"], pd.Series({"B": 3, "X": 2.5, "C": 2, "D": 1}))
        assert "X" not in w  # sold, and not bought back the same day
        assert w["A"] == pytest.approx(0.5)  # kept as is
        slot = 1 / 3
        assert w["B"] == pytest.approx(slot)  # best rank fills first
        # 0.4 cash + 0.1 from X = 0.5 available: B takes 1/3, C gets the rest; D: portfolio full
        assert w["C"] == pytest.approx(0.5 - slot)
        assert "D" not in w
        assert sum(w.values()) == pytest.approx(1.0)
        assert any("sell rule" in r for r in ctx.rationale["X"])
        assert any("new position" in r for r in ctx.rationale["B"])

    def test_top_up_industry_cap_and_cash_limit(self) -> None:
        md = self._md()
        acc = Accumulate(
            max_positions=4, sell_when=[BELOW_SMA], max_per_industry=1, cash_reserve=0.0
        )
        ctx = StrategyContext(md.dates[-1], md, {"A": 0.1})  # 90% cash
        w = acc.weights(ctx, ["A", "B", "C"], pd.Series({"A": 3, "B": 2, "C": 1}))
        assert w["A"] == pytest.approx(0.25)  # topped up to its slot
        assert "B" not in w  # Pharma already held (cap 1)
        assert w["C"] == pytest.approx(0.25)
        assert any("at the cap" in r for r in ctx.rationale["B"])
        tight = StrategyContext(md.dates[-1], md, {"A": 0.95})
        w2 = Accumulate(max_positions=4, sell_when=[BELOW_SMA], cash_reserve=0.0).weights(
            tight, ["C"], pd.Series({"C": 1.0})
        )
        assert w2["C"] == pytest.approx(0.05)  # only the cash that exists

    def test_missing_feature_never_sells(self) -> None:
        md = MarketData.from_bars(make_bars({"A": [100.0, 50.0]}))  # too short for a 5-day SMA
        acc = Accumulate(sell_when=[BELOW_SMA])
        assert acc.sell_signals(StrategyContext(md.dates[-1], md, {"A": 1.0}), ["A"]) == {}

    def test_validation(self) -> None:
        with pytest.raises(StrategyError, match="sell_when"):
            Accumulate(sell_when=[])
        with pytest.raises(StrategyError, match="max_positions"):
            Accumulate(max_positions=0, sell_when=[BELOW_SMA])
        with pytest.raises(StrategyError, match="max_weight"):
            Accumulate(sell_when=[BELOW_SMA], max_weight=0)
        assert Accumulate(max_positions=10, sell_when=[BELOW_SMA], max_weight=0.05).slot == 0.05


class TestConfig:
    def test_builtin_builds(self) -> None:
        s = load_strategy("sip_trend_accumulator")
        assert isinstance(s, PipelineStrategy)
        assert s.accumulate is not None
        assert s.accumulate.max_positions == 15
        assert s.schedule == Schedule("monthly", "first")

    def test_rejects_bad_configs(self) -> None:
        base = {"name": "x_sip", "universe": {"type": "static", "symbols": ["A"]}}
        sell = [{"feature": "price_to_sma", "op": "<", "value": -0.1}]
        with pytest.raises(StrategyError, match="not both"):
            build_strategy(
                parse_config(
                    {
                        **base,
                        "accumulate": {"sell_when": sell},
                        "exits": [{"type": "time_stop", "days": 3}],
                    }
                )
            )
        with pytest.raises(StrategyError, match="accumulate"):
            build_strategy(parse_config({**base, "accumulate": {"sell_when": []}}))
        with pytest.raises(StrategyError, match="accumulate"):
            build_strategy(parse_config({**base, "accumulate": {"sell_when": sell, "oops": 1}}))


def _sip_strategy(symbols: list[str], max_positions: int = 2) -> PipelineStrategy:
    return PipelineStrategy(
        "sip",
        StaticUniverse(symbols),
        weighter=None,  # type: ignore[arg-type]  # unused in accumulate mode
        filters=[FeatureFilter("price_to_sma", ">", 0.0, {"window": 5})],  # buy only uptrends
        scorer=FeatureScore("returns", {"window": 5}),
        selector=TopN(len(symbols)),
        schedule=Schedule("monthly", "first"),
        accumulate=Accumulate(max_positions=max_positions, sell_when=[BELOW_SMA], cash_reserve=0.0),
    )


class TestEngine:
    def _md(self) -> MarketData:
        n = 70  # ~3.5 months of business days from Jan 2024
        a = [100.0 * 1.004**i for i in range(n)]  # steady riser
        b = [100.0 * 1.002**i for i in range(n)]
        c = [100.0 * 1.003**i for i in range(30)] + [
            109.0 * 0.93 ** (i - 29) for i in range(30, n)
        ]  # rises, then rolls over hard
        return MarketData.from_bars(make_bars({"A": a, "B": b, "C": c}), execution=True)

    def test_sip_flows_monthly_buys_and_sell_rule(self) -> None:
        md = self._md()
        cfg = BacktestConfig(
            start=date(2024, 1, 1),
            initial_capital=50_000,
            sip_amount=20_000,
            benchmark="A",
            **FRICTIONLESS,
        )
        res = simulate(_sip_strategy(["A", "B", "C"], max_positions=3), md, cfg)
        t = res.trades
        eq = res.equity
        assert eq["flow"].sum() == pytest.approx(20_000 * 3)  # Feb, Mar, Apr contributions
        assert eq["contributions"].iloc[-1] == pytest.approx(110_000)
        # buys happen the day after each first-of-month signal
        signal_days = Schedule("monthly", "first").dates(md.dates)
        fill_days = {md.dates[md.dates.get_loc(d) + 1] for d in signal_days}
        assert set(t.loc[t["side"] == "BUY", "date"]) <= fill_days
        # C fell >10% below its 5-day average: sold in full by the sell rule
        sells = t[t["side"] == "SELL"]
        assert set(sells["symbol"]) == {"C"}
        assert (sells["reason"] == "exit").all()
        assert (
            sells["quantity"].sum()
            == t.loc[(t["side"] == "BUY") & (t["symbol"] == "C"), "quantity"].sum()
        )
        # once broken, C has no buy signal (below its average) so it is not bought back
        assert t.loc[t["date"] > sells["date"].max(), "symbol"].isin(["A", "B"]).all()
        # winners are never trimmed
        assert not (t["reason"] == "trim").any()
        # money is conserved: rebuild the final value from the trade list alone
        signed = t["value"].where(t["side"] == "SELL", -t["value"])
        cash = 50_000 + 60_000 + signed.sum()
        shares = t.assign(q=t["quantity"].where(t["side"] == "BUY", -t["quantity"]))
        held = shares.groupby("symbol")["q"].sum()
        last = md.raw_close.iloc[-1]
        assert eq["value"].iloc[-1] == pytest.approx(cash + (held * last[held.index]).sum())
        assert eq["cash"].iloc[-1] == pytest.approx(cash)

    def test_vectorized_rejects(self) -> None:
        md = self._md()
        with pytest.raises(ValueError, match="full engine"):
            run_vectorized(_sip_strategy(["A"]), md, date(2024, 1, 1))


def test_no_look_ahead_in_sip_target() -> None:
    """The target at date t must not change when data after t is removed."""
    rng = np.random.default_rng(7)
    n = 300
    spec = {s: list(100 * np.cumprod(1 + rng.normal(0.0005, 0.02, n))) for s in "ABCDEF"}
    full = MarketData.from_bars(make_bars(spec))
    strat = PipelineStrategy(
        "sip",
        StaticUniverse(list("ABCDEF")),
        weighter=None,  # type: ignore[arg-type]
        scorer=FeatureScore("momentum", {"lookback": 60, "skip": 5}),
        selector=TopN(3),
        accumulate=Accumulate(
            max_positions=4,
            sell_when=[SellCondition("price_to_sma", "<", -0.05, {"window": 50})],
        ),
    )
    held = {"A": 0.2, "B": 0.2, "C": 0.2}
    for k in (150, 220, 299):
        t = full.dates[k]
        cut = MarketData.from_bars(make_bars({s: v[: k + 1] for s, v in spec.items()}))
        a = strat.target(StrategyContext(t, full, held))
        b = strat.target(StrategyContext(t, cut, held))
        assert a.weights == pytest.approx(b.weights)
