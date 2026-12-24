"""Settings, all from environment variables. See .env.example."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str | None
    secret: str | None
    secure_cookies: bool
    sec_user_agent: str | None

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


def load() -> Settings:
    return Settings(
        database_url=_database_url(),
        secret=os.environ.get("UNSUM_SECRET"),
        secure_cookies=os.environ.get("UNSUM_INSECURE_COOKIES") != "1",
        sec_user_agent=os.environ.get("UNSUM_SEC_USER_AGENT"),
    )
