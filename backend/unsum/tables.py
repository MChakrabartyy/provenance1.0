"""Database tables. Migrations in migrations/ are the record of how they got here."""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s",
        "pk": "pk_%(table_name)s",
    }
)


def _owner(**extra) -> Column:
    return Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **extra)


users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("email", String(254), nullable=False, unique=True),
    Column("password_hash", String(200), nullable=False),
    Column("recovery_hash", String(200), nullable=False),
    Column("default_volatility", String(12), nullable=False, server_default="0.30"),
    Column("default_rate", String(12), nullable=False, server_default="0.04"),
    Column("tiingo_key", Text),  # encrypted
    Column("created_at", DateTime(timezone=True), nullable=False),
)

sessions = Table(
    "sessions",
    metadata,
    Column("token_hash", String(64), primary_key=True),
    _owner(index=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

api_tokens = Table(
    "api_tokens",
    metadata,
    Column("id", Integer, primary_key=True),
    _owner(index=True),
    Column("name", String(60), nullable=False),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("hint", String(12), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
)

attempts = Table(
    "attempts",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("key", String(64), nullable=False),
    Column("at", DateTime(timezone=True), nullable=False),
    Index("ix_attempts_key_at", "key", "at"),
)

imports = Table(
    "imports",
    metadata,
    Column("id", Integer, primary_key=True),
    _owner(index=True),
    Column("filename", String(200), nullable=False),
    Column("kind", String(12), nullable=False),
    Column("as_of", Date, nullable=False),
    Column("content_hash", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("user_id", "content_hash"),
)

rows = Table(
    "rows",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("import_id", Integer, ForeignKey("imports.id", ondelete="CASCADE"), nullable=False, index=True),
    _owner(index=True),
    Column("account", String(80), nullable=False),
    Column("line", Integer, nullable=False),
    Column("text", Text, nullable=False),
    Column("fields", JSON, nullable=False),  # what the file said
    Column("data", JSON, nullable=False),  # what Unsum read from it
    Column("status", String(10), nullable=False),  # ok | held | ignored | dismissed | duplicate
    Column("rule", String(30)),
    Column("reason", Text),
    Column("trade_key", String(32)),
    Column("edited", Boolean, nullable=False, default=False),
    Index("ix_rows_user_id_trade_key", "user_id", "trade_key"),
)

prices = Table(
    "prices",
    metadata,
    _owner(primary_key=True),
    Column("symbol", String(60), primary_key=True),
    Column("as_of", Date, primary_key=True),
    Column("value", String(32), nullable=False),
    Column("source", String(10), nullable=False),
)

sectors = Table(
    "sectors",
    metadata,
    _owner(primary_key=True),
    Column("symbol", String(20), primary_key=True),
    Column("sector", String(60), nullable=False),
)

looked_up_sectors = Table(
    "looked_up_sectors",
    metadata,
    Column("symbol", String(20), primary_key=True),
    Column("sector", String(60), nullable=False),
    Column("detail", String(200)),
)

rates = Table(
    "rates",
    metadata,
    Column("on", Date, primary_key=True),
    Column("tenor", String(4), primary_key=True),
    Column("value", String(12), nullable=False),
)

limits = Table(
    "limits",
    metadata,
    Column("id", Integer, primary_key=True),
    _owner(),
    Column("measure", String(10), nullable=False),
    Column("percent", String(12), nullable=False),
    UniqueConstraint("user_id", "measure"),
)

scenarios = Table(
    "scenarios",
    metadata,
    Column("id", Integer, primary_key=True),
    _owner(index=True),
    Column("name", String(80), nullable=False),
    Column("spec", JSON, nullable=False),
)
