"""Accumulate mode: a recurring-investment (SIP) style of running a stock strategy.

Each rebalance (normally the day new money arrives):

1. **Sell rule** – every holding is checked against ``sell_when``; if any condition is true the
   whole position is sold.
2. **Buy rule** – the pipeline's universe → filters → scorer → selector produce the ranked
   buy list (stocks with a buy signal today).
3. **Sizing** – each position may grow to ``slot`` = 1 / ``max_positions`` of the portfolio
   (optionally lower via ``max_weight``). Available cash (incl. sale proceeds) goes to the
   buy list in rank order, filling each stock up to its slot, until the cash runs out. New
   names are only added while fewer than ``max_positions`` are held and their industry has
   fewer than ``max_per_industry`` holdings.
4. Nothing else trades: holdings are **never trimmed**, so winners keep compounding and
   become long-term (lower tax). A holding without a buy signal is simply held, not topped up.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Literal

import pandas as pd

from alphaengine.core.errors import StrategyError
from alphaengine.strategy.core import StrategyContext
from alphaengine.strategy.stages import _OPS, FeatureRef


@dataclass(frozen=True)
class SellCondition:
    """Sell a holding when ``feature(params) op value`` (e.g. price_to_sma < -0.05)."""

    feature: str
    op: Literal[">", ">=", "<", "<="]
    value: float
    params: dict[str, Any] = field(default_factory=dict)

    def describe(self) -> str:
        p = ", ".join(f"{k}={v}" for k, v in self.params.items())
        return f"{self.feature}({p}) {self.op} {self.value:g}"


@dataclass(frozen=True)
class Accumulate:
    max_positions: int = 15
    sell_when: list[SellCondition] = field(default_factory=list)
    max_weight: float | None = None  # slot cap; default 1 / max_positions
    max_per_industry: int | None = None
    cash_reserve: float = 0.005  # weight left in cash for charges

    def __post_init__(self) -> None:
        if self.max_positions < 1:
            raise StrategyError("accumulate.max_positions must be >= 1")
        if not self.sell_when:
            raise StrategyError("accumulate needs at least one sell_when condition")
        if self.max_weight is not None and not 0 < self.max_weight <= 1:
            raise StrategyError("accumulate.max_weight must be in (0, 1]")
        if not 0 <= self.cash_reserve < 0.2:
            raise StrategyError("accumulate.cash_reserve must be in [0, 0.2)")
        object.__setattr__(
            self,
            "sell_when",
            [c if isinstance(c, SellCondition) else SellCondition(**c) for c in self.sell_when],
        )

    @property
    def slot(self) -> float:
        base = 1.0 / self.max_positions
        return min(base, self.max_weight) if self.max_weight else base

    def sell_signals(self, ctx: StrategyContext, held: list[str]) -> dict[str, str]:
        """Holdings whose sell rule fires today, with the reason. A missing value (no price
        today, not enough history) never triggers a sale."""
        out: dict[str, str] = {}
        for cond in self.sell_when:
            row = ctx.data.feature_row(FeatureRef(cond.feature, cond.params).spec(), ctx.as_of)
            vals = row.reindex(held).astype(float)
            fired = _OPS[cond.op](vals, cond.value)  # NaN compares False
            for sym in held:
                if sym not in out and bool(fired.get(sym, False)):
                    out[sym] = f"sell rule: {cond.describe()} (value {vals[sym]:.3f})"
        return out

    def weights(
        self, ctx: StrategyContext, ranked_buys: list[str], scores: pd.Series
    ) -> dict[str, float]:
        held = {s: w for s, w in ctx.current_weights.items() if w > 1e-9}
        sells = self.sell_signals(ctx, sorted(held))
        for sym, why in sells.items():
            ctx.explain(sym, why)
        keep = {s: w for s, w in held.items() if s not in sells}
        cash = 1.0 - sum(held.values()) + sum(held[s] for s in sells) - self.cash_reserve
        industries = ctx.data.industries
        per_industry = Counter(industries.get(s, f"?{s}") for s in keep)
        weights = dict(keep)
        slot = self.slot
        n_held = len(keep)
        skipped_full = 0
        for rank, sym in enumerate(ranked_buys, start=1):
            if cash <= 1e-6:
                break
            if sym in sells:
                continue  # never buy back what the sell rule just rejected
            cur = weights.get(sym, 0.0)
            if cur <= 0:
                ind = industries.get(sym, f"?{sym}")
                if n_held >= self.max_positions:
                    skipped_full += 1
                    continue
                if self.max_per_industry and per_industry[ind] >= self.max_per_industry:
                    ctx.explain(sym, f"buy signal (rank {rank}) but {ind} already at the cap")
                    continue
            room = slot - cur
            if room <= 1e-6:
                continue
            add = min(room, cash)
            weights[sym] = cur + add
            cash -= add
            score = float(scores.get(sym, float("nan")))
            if cur <= 0:
                n_held += 1
                per_industry[industries.get(sym, f"?{sym}")] += 1
                ctx.explain(sym, f"buy signal: rank {rank}, score {score:.2f} (new position)")
            else:
                ctx.explain(sym, f"buy signal: rank {rank}, score {score:.2f} (top-up)")
        for sym in keep:
            if sym not in ctx.rationale:
                ctx.explain(sym, "hold (no sell signal)")
        ctx.note(
            f"accumulate: {len(held)} held, {len(sells)} sell signal(s), "
            f"{n_held} after buys (max {self.max_positions}), slot {slot:.1%}"
            + (f", {skipped_full} buy signal(s) skipped (portfolio full)" if skipped_full else "")
        )
        return weights
