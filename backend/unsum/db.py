"""The database connection, and bringing the schema up to date when the app starts."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.config import Config
from fastapi import Depends, HTTPException, Request
from sqlalchemy import Connection, Engine, create_engine, event, text

MIGRATIONS = Path(__file__).parent / "migrations"
_MIGRATION_LOCK = 7_304_112


def connect(url: str) -> Engine:
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _enforce_foreign_keys(connection, _record) -> None:
            connection.execute("PRAGMA foreign_keys = ON")

        return engine
    # Prepared statements do not survive Neon's connection pooler.
    return create_engine(url, pool_size=3, max_overflow=2, pool_pre_ping=True, connect_args={"prepare_threshold": None})


def migrate(engine: Engine) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            # Several instances can start at once. Only one may change the schema.
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _MIGRATION_LOCK})
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def connection(request: Request) -> Iterator[Connection]:
    """One transaction per request. It is rolled back if the request fails."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise HTTPException(503, "Accounts are not switched on here yet. The sample portfolio works without one")
    with engine.begin() as conn:
        yield conn


# "function" commits before the answer is sent. By default FastAPI would commit after it, so a person could be
# told that something is saved when it is not, or not yet.
Conn = Annotated[Connection, Depends(connection, scope="function")]
