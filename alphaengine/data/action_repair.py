"""Check recorded splits/bonuses against the prices themselves, and repair what's clearly wrong.

Yahoo's split history has one number per day, so a split and a bonus on the same day (Bajaj
Finance, June 2025: 1:2 split + 4:1 bonus = 10x shares) comes through as just one of them
(2x). Yahoo also has nothing for many smaller or delisted stocks. Either error makes a held
stock look like it crashed in a backtest or a paper portfolio.

The check uses the **overnight gap** on the ex-date: previous close ÷ the ex-date's open. A
share event moves the open by its ratio (plus ordinary overnight noise of a few percent):

- **correct**: a recorded event whose ratio disagrees with the gap by more than 25% while the
  gap matches a standard split/bonus ratio within ``tolerance`` -> use the gap's ratio.
- **add**: no event recorded, but the gap is >= 1.5x and matches a standard ratio within
  ``tolerance``. Smaller ratios (1.25x, 1.33x) are left alone: a genuine crash can gap that
  much, and inventing a bonus would hide a real loss.

Everything else (demergers, real crashes) is left as is; demergers stay a known gap.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import pandas as pd

# Share multipliers produced by common splits (face value 10->5, 10->2, 10->1 ...), bonuses
# (1:1 = 2x, 1:2 = 1.5x, 4:1 = 5x ...) and both at once (split 2x + bonus 1:1 = 4x ...).
STANDARD_RATIOS: tuple[Fraction, ...] = tuple(
    sorted(
        {
            Fraction(5, 4),
            Fraction(4, 3),
            Fraction(3, 2),
            Fraction(5, 3),
            Fraction(2),
            Fraction(5, 2),
            Fraction(3),
            Fraction(4),
            Fraction(5),
            Fraction(6),
            Fraction(8),
            Fraction(10),
            Fraction(15),
            Fraction(20),
            Fraction(25),
            Fraction(50),
            Fraction(100),
        }
    )
)
MIN_ADD_RATIO = 1.45
WIDE_TOLERANCE = 0.06  # for additions of 2x or more
CORRECT_TOLERANCE = 0.08  # for correcting a recorded event's ratio
DISAGREE = 0.25


@dataclass(frozen=True)
class Repair:
    symbol: str
    ex_date: pd.Timestamp
    action: str  # "correct" | "add"
    old_ratio: float | None
    new_ratio: float
    gap: float  # previous close / ex-date open

    def describe(self) -> str:
        was = f"{self.old_ratio:g}x" if self.old_ratio else "nothing"
        return (
            f"{self.symbol} {self.ex_date.date()}: recorded {was}, prices gapped "
            f"{self.gap:.2f}x -> {self.new_ratio:g}x"
        )


def standard_ratio(gap: float, tolerance: float) -> float | None:
    """The standard ratio within ``tolerance`` of ``gap``, if any."""
    if not np.isfinite(gap) or gap <= 1:
        return None
    best = min(STANDARD_RATIOS, key=lambda r: abs(gap / float(r) - 1))
    return float(best) if abs(gap / float(best) - 1) <= tolerance else None


LIQUID_TOP_N = 1000  # additions only for stocks a strategy could actually hold
PERSIST = 0.20  # the new price level must hold (5-day medians before/after vs the ratio)


def find_repairs(
    bars: pd.DataFrame,
    actions: pd.DataFrame,
    *,
    tolerance: float = 0.04,
    liquid_top_n: int = LIQUID_TOP_N,
) -> list[Repair]:
    """``bars``: long raw bars (date, symbol, open, close, value) with symbols as resolved for
    research. ``actions``: the corporate action table (symbol, ex_date, kind, ratio)."""
    b = bars.sort_values(["symbol", "date"])[["date", "symbol", "open", "close", "value"]].copy()
    b["date"] = pd.to_datetime(b["date"])
    g = b.groupby("symbol")["close"]
    b["prev_close"] = g.shift(1)
    b["gap"] = b["prev_close"] / b["open"]
    # level shift: median of the 5 closes before vs the 5 closes from this day on
    b["before"] = g.transform(lambda s: s.shift(1).rolling(5, min_periods=3).median())
    b["after"] = g.transform(lambda s: s[::-1].rolling(5, min_periods=3).median()[::-1])
    year = b["date"].dt.year
    med = b.groupby([year, "symbol"])["value"].median()
    rank = med.groupby(level=0).rank(ascending=False)
    liquid = set(rank[rank <= liquid_top_n].index)
    share = actions[actions["kind"] != "DIVIDEND"].copy()
    share["ex_date"] = pd.to_datetime(share["ex_date"])
    recorded = {
        (str(s), d): float(r)
        for s, d, r in share[["symbol", "ex_date", "ratio"]].itertuples(index=False)
    }

    out: list[Repair] = []
    # 1) recorded events whose ratio the prices contradict
    gaps = b.set_index(["symbol", "date"])["gap"]
    for (sym, d), ratio in recorded.items():
        gap = gaps.get((sym, d), np.nan)
        # An event is known to have happened here, so allow more slack for the day's own move
        # (CUPID, 4 Apr 2024: 1:10 split + 1:1 bonus = 20x, gap 19.05x, Yahoo says 2x).
        std = standard_ratio(float(gap), CORRECT_TOLERANCE)
        if std is not None and abs(std / ratio - 1) > DISAGREE:
            out.append(Repair(sym, d, "correct", ratio, std, float(gap)))
    # 2) big clean gaps with nothing recorded within 3 days
    near: dict[str, list[pd.Timestamp]] = {}
    for sym, d in recorded:
        near.setdefault(sym, []).append(d)
    cand = b[b["gap"] >= MIN_ADD_RATIO * (1 - tolerance)]
    cols = zip(
        cand["symbol"].astype(str),
        pd.DatetimeIndex(cand["date"]),
        cand["gap"].to_numpy(dtype=float),
        cand["before"].to_numpy(dtype=float),
        cand["after"].to_numpy(dtype=float),
        strict=True,
    )
    for sym, d, gap, before, after in cols:
        if any(abs((d - x).days) <= 3 for x in near.get(sym, [])):
            continue
        std = standard_ratio(gap, tolerance)
        if std is None and gap >= 2 * (1 - WIDE_TOLERANCE):
            # A bonus/split day can also carry news (Mindtree, 9 Mar 2016: 1:1 bonus and a 5%
            # fall). A genuine -50% overnight gap is rare enough to allow more slack at >= 2x.
            std = standard_ratio(gap, WIDE_TOLERANCE)
            std = std if std is not None and std >= 2 else None
        if std is None or std < MIN_ADD_RATIO or (d.year, sym) not in liquid:
            continue
        shift = before / after if after else np.nan
        if np.isfinite(shift) and abs(shift / std - 1) <= PERSIST:
            out.append(Repair(sym, d, "add", None, std, gap))
    # Several "splits" in a few weeks is noise in a thin stock, not corporate actions.
    adds = [r for r in out if r.action == "add"]
    noisy = {
        (a.symbol, a.ex_date)
        for a in adds
        for o in adds
        if a is not o and a.symbol == o.symbol and abs((a.ex_date - o.ex_date).days) <= 30
    }
    out = [r for r in out if (r.symbol, r.ex_date) not in noisy]
    return sorted(out, key=lambda r: (r.ex_date, r.symbol))


def as_action_rows(repairs: list[Repair]) -> pd.DataFrame:
    """Rows for ``upsert_corporate_actions`` (kind SPLIT_OR_BONUS, source price_check)."""
    return pd.DataFrame(
        [
            {
                "symbol": r.symbol,
                "ex_date": r.ex_date.date(),
                "kind": "SPLIT_OR_BONUS",
                "ratio": r.new_ratio,
                "amount": None,
                "source": "price_check",
            }
            for r in repairs
        ],
        columns=["symbol", "ex_date", "kind", "ratio", "amount", "source"],
    )
