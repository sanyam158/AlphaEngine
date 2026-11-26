"""``alphaengine`` command-line entry point. Later phases add ingest/backtest/signals/rebalance."""

from __future__ import annotations

import sys
from pathlib import Path

import typer
from alembic import command
from alembic.config import Config

from alphaengine import __version__
from alphaengine.cli.backtest_commands import backtest_app
from alphaengine.cli.data_commands import data_app, import_app, ingest_app
from alphaengine.cli.plan_commands import plan_app
from alphaengine.cli.portfolio_commands import notify_app, portfolio_app, scheduler_app
from alphaengine.cli.robust_commands import robust_app
from alphaengine.cli.strategy_commands import strategy_app
from alphaengine.config.settings import get_settings
from alphaengine.core.logging import configure_logging, get_logger

# Output contains ₹; a redirected Windows console defaults to cp1252 and would crash on it.
for _stream in (sys.stdout, sys.stderr):
    if getattr(_stream, "encoding", "utf-8").lower().replace("-", "") != "utf8":
        _stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

app = typer.Typer(help="AlphaEngine: research, backtesting and paper trading for NSE/BSE.")
db_app = typer.Typer(help="Database migrations.")
app.add_typer(db_app, name="db")
app.add_typer(ingest_app, name="ingest")
app.add_typer(import_app, name="import")
app.add_typer(data_app, name="data")
app.add_typer(strategy_app, name="strategy")
app.add_typer(backtest_app, name="backtest")
app.add_typer(robust_app, name="robust")
app.add_typer(portfolio_app, name="portfolio")
app.add_typer(scheduler_app, name="scheduler")
app.add_typer(notify_app, name="notify")
app.add_typer(plan_app, name="plan")

_ROOT = Path(__file__).resolve().parents[2]


@app.callback()
def _main() -> None:
    s = get_settings()
    configure_logging(s.log_level, s.log_json)


@app.command()
def version() -> None:
    """Print the AlphaEngine version."""
    typer.echo(__version__)


def _alembic_config() -> Config:
    cfg = Config(str(_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    return cfg


@db_app.command("upgrade")
def db_upgrade(revision: str = "head") -> None:
    """Apply migrations up to ``revision``."""
    command.upgrade(_alembic_config(), revision)
    get_logger(__name__).info("db upgraded", revision=revision)


@db_app.command("downgrade")
def db_downgrade(revision: str) -> None:
    """Revert migrations down to ``revision``."""
    command.downgrade(_alembic_config(), revision)


if __name__ == "__main__":  # pragma: no cover
    app()


@app.command()
def serve(
    host: str = typer.Option(
        "127.0.0.1", help="Bind address (set ALPHAENGINE_API_KEY before exposing)"
    ),
    port: int = typer.Option(8000),
) -> None:
    """Run the API and dashboard at http://HOST:PORT."""
    import uvicorn  # noqa: PLC0415

    from alphaengine.api.app import create_app  # noqa: PLC0415

    uvicorn.run(create_app(), host=host, port=port, log_level="info")
