"""Capital-gains tax on listed equity (STT paid), resident individual, by financial year.

Rules implemented (verified Nov 2026; Budget 2026 left equity rates unchanged):

=============================  ===============  ===============  =========================
Sale (transfer) date           STCG (≤12 mo)     LTCG (>12 mo)    LTCG exemption per FY
=============================  ===============  ===============  =========================
before 2018-04-01              15%               exempt           -
2018-04-01 .. 2024-07-22       15%               10%              ₹1,00,000
from 2024-07-23                20%               12.5%            ₹1,25,000 (from FY 2024-25)
=============================  ===============  ===============  =========================

- **Grandfathering** (sec 112A): for shares acquired on or before 2018-01-31, the cost for
  LTCG is ``max(actual cost, min(FMV on 2018-01-31, sale value))``. FMV is the day's highest
  traded price; supply it via ``fmv_lookup`` (``None`` means no grandfathering).
- **Set-off**: short-term losses offset STCG, then LTCG; long-term losses offset only LTCG.
  Losses are applied to the highest-rate gains first. Unused losses carry forward 8 FYs.
- **Cess** 4% (3% before FY 2018-19). Surcharge, the unused-basic-exemption adjustment for low
  incomes, and STT/expense rules for F&O are **not** modelled.

**Non-equity funds** (gold / silver / liquid / gilt ETFs; pass ``non_equity``) follow different
rules: no STT, no ₹1.25 L exemption, no grandfathering, short-term gains at the slab rate.

=====================================================  ============================================
Case                                                   Treatment
=====================================================  ============================================
bought 2023-04-01 or later and sold before 2025-04-01  always short-term, slab rate (sec 50AA)
sold 2024-07-23 or later                               long-term if held > 12 months: 12.5%
sold before 2024-07-23                                 long-term if held > 36 months: 20% on the
                                                       gain over the indexed cost (CII)
=====================================================  ============================================

This is a planning estimate, not tax advice: confirm figures with your broker's capital-gains
statement or a tax professional.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from alphaengine.portfolio.lots import Disposal, add_months

ZERO = Decimal("0")
GRANDFATHER_CUTOFF = date(2018, 1, 31)
CARRY_FORWARD_YEARS = 8

# (symbol, sale date) -> FMV per share *as lots are held on that date*: the 31-Jan-2018 high
# divided by splits between the cutoff and the sale (later splits haven't happened yet).
FmvLookup = Callable[[str, date], Decimal | None]


def split_adjusted_fmv(
    highs: dict[str, Decimal], splits: dict[str, list[tuple[date, Decimal]]]
) -> FmvLookup:
    """Build an :data:`FmvLookup` from 31-Jan-2018 highs and post-cutoff splits per symbol."""

    def lookup(symbol: str, sold: date) -> Decimal | None:
        fmv = highs.get(symbol)
        if fmv is None:
            return None
        for ex, ratio in splits.get(symbol, []):
            if ex <= sold:
                fmv = fmv / ratio
        return fmv

    return lookup


@dataclass(frozen=True)
class RateRegime:
    effective_from: date
    stcg: Decimal
    ltcg: Decimal | None  # None = exempt


REGIMES: tuple[RateRegime, ...] = (
    RateRegime(date(2004, 10, 1), Decimal("0.10"), None),
    RateRegime(date(2008, 4, 1), Decimal("0.15"), None),
    RateRegime(date(2018, 4, 1), Decimal("0.15"), Decimal("0.10")),
    RateRegime(date(2024, 7, 23), Decimal("0.20"), Decimal("0.125")),
)


def regime_on(d: date) -> RateRegime:
    applicable = [r for r in REGIMES if r.effective_from <= d]
    if not applicable:
        raise ValueError(f"no tax regime defined for {d}")
    return applicable[-1]


def financial_year(d: date) -> int:
    """Indian FY start year: 2024-04-01 .. 2025-03-31 -> 2024 (i.e. FY 2024-25)."""
    return d.year if d.month >= 4 else d.year - 1


def ltcg_exemption(fy: int) -> Decimal:
    if fy >= 2024:
        return Decimal("125000")
    if fy >= 2018:
        return Decimal("100000")
    return ZERO


def cess_rate(fy: int) -> Decimal:
    return Decimal("0.04") if fy >= 2018 else Decimal("0.03")


# Cost Inflation Index (base FY 2001-02 = 100), by FY start year. Later years use the latest.
CII: dict[int, int] = {
    2001: 100,
    2002: 105,
    2003: 109,
    2004: 113,
    2005: 117,
    2006: 122,
    2007: 129,
    2008: 137,
    2009: 148,
    2010: 167,
    2011: 184,
    2012: 200,
    2013: 220,
    2014: 240,
    2015: 254,
    2016: 264,
    2017: 272,
    2018: 280,
    2019: 289,
    2020: 301,
    2021: 317,
    2022: 331,
    2023: 348,
    2024: 363,
    2025: 376,
}
DEFAULT_SLAB = Decimal("0.30")
_NON_EQUITY_WORDS = (
    "GOLD",
    "SILVER",
    "SILV",
    "LIQUID",
    "LIQ",
    "GILT",
    "BOND",
    "BBETF",
    "GSEC",
    "SDL",
    "MONEY",
)
# Funds holding foreign equity (Nasdaq, Hang Seng, S&P 500, ...) are not equity-oriented in
# India: no STT and the same capital-gains rules as gold/debt funds.
_INTERNATIONAL_FUNDS = frozenset(
    {"N100", "MON100", "MONQ50", "MAFANG", "MASPTOP50", "MAHKTECH", "HNGSNGBEES", "NASDAQ100"}
)


def is_non_equity_fund_symbol(symbol: str) -> bool:
    """For a fund/ETF symbol: does it hold gold, silver, debt or foreign equity (not Indian
    equity)? Only meaningful for funds (ISIN INF...); stock symbols like GOLDIAM are equities."""
    s = symbol.upper()
    return s in _INTERNATIONAL_FUNDS or any(w in s for w in _NON_EQUITY_WORDS)


def cii(fy: int) -> int:
    return CII.get(fy) or CII[max(CII)] if fy >= min(CII) else CII[min(CII)]


def non_equity_rule(acquired: date, sold: date) -> tuple[bool, Decimal | None, bool]:
    """(long_term, LT rate or None for slab, indexed) for a non-equity fund disposal."""
    if acquired >= date(2023, 4, 1) and sold < date(2025, 4, 1):
        return False, None, False  # specified mutual fund: deemed short-term
    if sold >= date(2024, 7, 23):
        lt = sold > add_months(acquired, 12)
        return lt, (Decimal("0.125") if lt else None), False
    lt = sold > add_months(acquired, 36)
    return lt, (Decimal("0.20") if lt else None), lt


def taxable_gain(d: Disposal, fmv_lookup: FmvLookup | None = None) -> Decimal:
    """Gain used for tax: applies grandfathering to qualifying long-term disposals."""
    if not d.long_term or d.acquired > GRANDFATHER_CUTOFF or d.sold < date(2018, 4, 1):
        return d.gain
    fmv = fmv_lookup(d.symbol, d.sold) if fmv_lookup else None
    if fmv is None:
        return d.gain
    deemed_cost = max(d.cost, min(fmv * d.quantity, d.gross_proceeds))
    return d.net_proceeds - deemed_cost


@dataclass(frozen=True)
class CarriedLoss:
    kind: str  # "ST" | "LT"
    amount: Decimal  # positive number
    origin_fy: int


@dataclass
class FYTax:
    fy: int
    stcg: dict[Decimal, Decimal] = field(default_factory=dict)  # rate -> taxable gain
    ltcg: dict[Decimal, Decimal] = field(default_factory=dict)
    ltcg_other: dict[Decimal, Decimal] = field(default_factory=dict)  # non-equity funds
    exempt_ltcg: Decimal = ZERO  # pre-2018 exempt long-term gains (informational)
    exemption_used: Decimal = ZERO
    losses_used: Decimal = ZERO
    carried_forward: list[CarriedLoss] = field(default_factory=list)
    tax: Decimal = ZERO
    cess: Decimal = ZERO

    @property
    def total_tax(self) -> Decimal:
        return self.tax + self.cess

    @property
    def taxable_stcg(self) -> Decimal:
        return sum(self.stcg.values(), ZERO)

    @property
    def taxable_ltcg(self) -> Decimal:
        return sum(self.ltcg.values(), ZERO)


def _absorb(gains: dict[Decimal, Decimal], loss: Decimal) -> tuple[Decimal, Decimal]:
    """Offset ``loss`` against ``gains`` highest rate first. Returns (used, leftover)."""
    used = ZERO
    for rate in sorted(gains, reverse=True):
        if loss <= 0:
            break
        take = min(gains[rate], loss)
        gains[rate] -= take
        loss -= take
        used += take
    return used, loss


NonEquity = Callable[[str], bool]


def _add_non_equity(
    d: Disposal,
    slab: Decimal,
    st_gains: dict[Decimal, Decimal],
    lt_other: dict[Decimal, Decimal],
) -> tuple[Decimal, Decimal]:
    """Book a non-equity fund disposal; returns (ST loss, LT loss) it adds."""
    lt, rate, indexed = non_equity_rule(d.acquired, d.sold)
    cost = d.cost
    if indexed:
        cost = (
            cost * Decimal(cii(financial_year(d.sold))) / Decimal(cii(financial_year(d.acquired)))
        )
    g = d.net_proceeds - cost
    if lt and rate is not None:
        if g >= 0:
            lt_other[rate] = lt_other.get(rate, ZERO) + g
            return ZERO, ZERO
        return ZERO, -g
    if g >= 0:
        st_gains[slab] = st_gains.get(slab, ZERO) + g
        return ZERO, ZERO
    return -g, ZERO


def _bucket(
    disposals: Iterable[Disposal],
    fy: int,
    fmv_lookup: FmvLookup | None,
    non_equity: NonEquity | None = None,
    slab: Decimal = DEFAULT_SLAB,
) -> tuple[
    dict[Decimal, Decimal],
    dict[Decimal, Decimal],
    dict[Decimal, Decimal],
    Decimal,
    Decimal,
    Decimal,
]:
    """Split the FY's disposals into (ST gains by rate, equity LT gains by rate, non-equity LT
    gains by rate, ST loss, LT loss, exempt pre-2018 LTCG)."""
    st_gains: dict[Decimal, Decimal] = {}
    lt_gains: dict[Decimal, Decimal] = {}
    lt_other: dict[Decimal, Decimal] = {}
    st_loss = lt_loss = exempt = ZERO
    for d in disposals:
        if financial_year(d.sold) != fy:
            continue
        if non_equity is not None and non_equity(d.symbol):
            st_add, lt_add = _add_non_equity(d, slab, st_gains, lt_other)
            st_loss += st_add
            lt_loss += lt_add
            continue
        g = taxable_gain(d, fmv_lookup)
        reg = regime_on(d.sold)
        lt_rate = reg.ltcg
        if d.long_term:
            if lt_rate is None:
                exempt += g  # exempt gains and losses don't enter set-off
            elif g >= 0:
                lt_gains[lt_rate] = lt_gains.get(lt_rate, ZERO) + g
            else:
                lt_loss -= g
        elif g >= 0:
            st_gains[reg.stcg] = st_gains.get(reg.stcg, ZERO) + g
        else:
            st_loss -= g
    return st_gains, lt_gains, lt_other, st_loss, lt_loss, exempt


def _absorb_lt(pools: list[dict[Decimal, Decimal]], loss: Decimal) -> tuple[Decimal, Decimal]:
    """Offset ``loss`` against several long-term pools, highest rate first across all of them."""
    used = ZERO
    while loss > 0:
        live = [(rate, pool) for pool in pools for rate, g in pool.items() if g > 0]
        if not live:
            break
        rate, pool = max(live, key=lambda x: x[0])
        take = min(pool[rate], loss)
        pool[rate] -= take
        loss -= take
        used += take
    return used, loss


def compute_fy_tax(
    disposals: Iterable[Disposal],
    fy: int,
    carried_in: Iterable[CarriedLoss] = (),
    fmv_lookup: FmvLookup | None = None,
    *,
    non_equity: NonEquity | None = None,
    slab_rate: Decimal = DEFAULT_SLAB,
) -> FYTax:
    """Tax for disposals whose sale date falls in FY ``fy``. ``non_equity(symbol)`` marks gold /
    silver / debt funds, taxed under their own rules (see module docs)."""
    res = FYTax(fy)
    st_gains, lt_gains, lt_other, st_loss, lt_loss, res.exempt_ltcg = _bucket(
        disposals, fy, fmv_lookup, non_equity, slab_rate
    )

    # Current-year losses first, then brought-forward (oldest first, expired dropped).
    carried = sorted(
        (c for c in carried_in if fy - c.origin_fy <= CARRY_FORWARD_YEARS and c.amount > 0),
        key=lambda c: c.origin_fy,
    )
    used, st_left = _absorb(st_gains, st_loss)
    res.losses_used += used
    used, st_left = _absorb_lt([lt_gains, lt_other], st_left)
    res.losses_used += used
    used, lt_left = _absorb_lt([lt_gains, lt_other], lt_loss)
    res.losses_used += used

    for c in carried:
        left = c.amount
        if c.kind == "ST":
            used, left = _absorb(st_gains, left)
            res.losses_used += used
        used, left = _absorb_lt([lt_gains, lt_other], left)
        res.losses_used += used
        if left > 0:
            res.carried_forward.append(CarriedLoss(c.kind, left, c.origin_fy))
    if st_left > 0:
        res.carried_forward.append(CarriedLoss("ST", st_left, fy))
    if lt_left > 0:
        res.carried_forward.append(CarriedLoss("LT", lt_left, fy))

    # LTCG annual exemption (equity only, sec 112A), applied to the highest-rate gains first.
    res.exemption_used, _ = _absorb(lt_gains, ltcg_exemption(fy))

    res.stcg = {r: g for r, g in st_gains.items() if g > 0}
    res.ltcg = {r: g for r, g in lt_gains.items() if g > 0}
    res.ltcg_other = {r: g for r, g in lt_other.items() if g > 0}
    tax = sum(
        (r * g for r, g in (*res.stcg.items(), *res.ltcg.items(), *res.ltcg_other.items())),
        ZERO,
    )
    res.tax = tax.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    res.cess = (res.tax * cess_rate(fy)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return res


def compute_tax_history(
    disposals: Iterable[Disposal],
    fmv_lookup: FmvLookup | None = None,
    *,
    non_equity: NonEquity | None = None,
    slab_rate: Decimal = DEFAULT_SLAB,
) -> dict[int, FYTax]:
    """Tax for every FY with disposals, carrying losses forward year to year."""
    items = list(disposals)
    if not items:
        return {}
    years = range(
        min(financial_year(d.sold) for d in items), max(financial_year(d.sold) for d in items) + 1
    )
    out: dict[int, FYTax] = {}
    carried: list[CarriedLoss] = []
    for fy in years:
        res = compute_fy_tax(
            items, fy, carried, fmv_lookup, non_equity=non_equity, slab_rate=slab_rate
        )
        out[fy] = res
        carried = res.carried_forward
    return out
