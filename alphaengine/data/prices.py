"""High-level price loading for research: curated bars + symbol-rename resolution + adjustment."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from alphaengine.core.logging import get_logger
from alphaengine.data.adjust import Adjust, apply_adjustment
from alphaengine.data.db import session_scope
from alphaengine.data.models import Instrument, SymbolHistory
from alphaengine.data.repositories import isin_to_current_symbol, load_corporate_actions
from alphaengine.data.schema import KEY
from alphaengine.data.store import PriceStore
from alphaengine.market.tax import split_adjusted_fmv

log = get_logger(__name__)

_BUFFER = timedelta(days=15)  # history before `start` needed for dividend prev-close lookup


def _symbols_to_read(
    session: Session, symbols: Sequence[str], mapping: dict[str, str]
) -> tuple[list[str], set[str]]:
    """(symbols to read from the store, requested symbols as labelled after resolution).

    Reads every former symbol of every ISIN in the requested symbols' ISIN chains, so a split
    that changed the ISIN, or a rename, doesn't cut the history short."""
    req_isins = set(
        session.scalars(select(Instrument.isin).where(Instrument.symbol.in_(list(symbols))))
    )
    finals = {mapping.get(i) for i in req_isins} - {None}
    labelled = {str(s) for s in finals} | set(symbols)
    isins = {i for i, sym in mapping.items() if sym in labelled}
    former = session.scalars(select(SymbolHistory.symbol).where(SymbolHistory.isin.in_(isins)))
    current = session.scalars(select(Instrument.symbol).where(Instrument.isin.in_(isins)))
    return sorted(set(symbols) | set(former) | set(current)), labelled


def _earliest_isin_by_symbol(session: Session) -> dict[str, str]:
    """symbol -> ISIN it had when first seen with an ISIN. Rows without an ISIN predate that,
    so this is the best available identity for them (renames before then can't be detected)."""
    out: dict[str, str] = {}
    rows = session.execute(
        select(SymbolHistory.symbol, SymbolHistory.isin).order_by(SymbolHistory.valid_from.desc())
    )
    for sym, isin in rows:
        out[sym] = isin  # descending order: earliest valid_from wins
    return out


def load_prices(
    store: PriceStore,
    session_factory: sessionmaker[Session],
    symbols: Sequence[str] | None = None,
    start: date | None = None,
    end: date | None = None,
    *,
    adjust: Adjust = "split",
    resolve_renames: bool = True,
    columns: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Long bars frame. With ``resolve_renames`` rows are labelled with the ISIN's *current*
    symbol, so a renamed company has one continuous history."""
    with session_scope(session_factory) as s:
        mapping = isin_to_current_symbol(s) if resolve_renames else {}
        labelled: set[str] = set(symbols or [])
        read_syms: Sequence[str] | None = symbols
        if symbols and resolve_renames:
            read_syms, labelled = _symbols_to_read(s, symbols, mapping)
        earliest_isin = _earliest_isin_by_symbol(s) if resolve_renames else {}
        actions = load_corporate_actions(s)
    read_start = start - _BUFFER if start else None
    cols = None
    if columns is not None:  # always keep what renames/adjustment need
        cols = sorted(
            set(columns)
            | {"isin", "close"}
            | ({"prev_close"} if "prev_close" in columns else set())
        )
    bars = store.read(read_syms, read_start, end, columns=cols)
    if resolve_renames and not bars.empty and mapping:
        missing_isin = bars["isin"].isna()
        if missing_isin.any():  # pre-2012 files carry no ISIN: infer it from the symbol
            bars.loc[missing_isin, "isin"] = bars.loc[missing_isin, "symbol"].map(earliest_isin)
        current = bars["isin"].map(mapping)
        bars["symbol"] = current.fillna(bars["symbol"]).astype("string")
        bars = bars.drop_duplicates(KEY, keep="last")
        if symbols:
            bars = bars[bars["symbol"].isin(sorted(labelled))]
    bars = apply_adjustment(bars.reset_index(drop=True), actions, adjust)
    if start is not None:
        bars = bars[bars["date"] >= pd.Timestamp(start)]
    return bars.sort_values(KEY).reset_index(drop=True)


def to_panel(bars: pd.DataFrame, field: str = "close") -> pd.DataFrame:
    """Wide date × symbol frame for vectorized research."""
    return bars.pivot(index="date", columns="symbol", values=field).sort_index()


def grandfather_fmv_lookup(
    store: PriceStore, actions: pd.DataFrame | None = None
) -> Callable[[str, date], Decimal | None]:
    """FMV for LTCG grandfathering: highest price traded on 2018-01-31 (sec 112A), per share
    *as lots are held today*.

    Splits after that date multiply lot quantities, so the FMV is divided by the ratios of the
    splits that happened by the sale date;
    bonuses leave existing lots alone (bonus shares are new zero-cost lots). A symbol with an
    unclassified ``SPLIT_OR_BONUS`` after the cutoff gets no FMV (``None``): tax is then
    computed without grandfathering, which errs on the high side, and a warning is logged.
    """
    day = date(2018, 1, 31)
    bars = store.read(start=day, end=day, columns=["high"])
    highs = {str(s): Decimal(str(h)) for s, h in zip(bars["symbol"], bars["high"], strict=True)}
    splits: dict[str, list[tuple[date, Decimal]]] = {}
    if actions is not None and not actions.empty:
        later = actions[pd.to_datetime(actions["ex_date"]) > pd.Timestamp(day)]
        later = later.sort_values("ex_date")
        cols = (later["symbol"], later["kind"], later["ratio"], later["ex_date"])
        for sym, kind, ratio, ex in zip(*cols, strict=True):
            if sym not in highs:
                continue
            if kind == "SPLIT":
                ex_d = pd.Timestamp(ex).date()
                splits.setdefault(str(sym), []).append((ex_d, Decimal(str(ratio))))
            elif kind == "SPLIT_OR_BONUS":
                log.warning(
                    "unclassified split/bonus after 2018-01-31; grandfathering skipped",
                    symbol=sym,
                )
                del highs[sym]
    return split_adjusted_fmv(highs, splits)
