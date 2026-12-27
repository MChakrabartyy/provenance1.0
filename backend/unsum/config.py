"""Settings, all from environment variables. See .env.example."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from unsum.guard import PER_MINUTE


@dataclass(frozen=True)
class Settings:
    database_url: str | None
    secret: str | None
    secure_cookies: bool
    sec_user_agent: str | None
    visitor_header: str | None = None
    site: Path | None = None
    per_minute: Mapping[str, int] = field(default_factory=lambda: PER_MINUTE)

    @property
    def accounts_enabled(self) -> bool:
        return bool(self.database_url)


def _database_url() -> str | None:
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not url:
        return None
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def _visitor_header() -> str | None:
    name = (os.environ.get("UNSUM_VISITOR_HEADER") or "").strip()
    if name.lower() in ("x-forwarded-for", "forwarded"):
        raise ValueError(f"UNSUM_VISITOR_HEADER cannot be {name}, because visitors can write in it themselves")
    return name or None


def load() -> Settings:
    return Settings(
        database_url=_database_url(),
        secret=os.environ.get("UNSUM_SECRET"),
        secure_cookies=os.environ.get("UNSUM_INSECURE_COOKIES") != "1",
        sec_user_agent=os.environ.get("UNSUM_SEC_USER_AGENT"),
        visitor_header=_visitor_header(),
        site=Path(site) if (site := os.environ.get("UNSUM_SITE")) else None,
    )
