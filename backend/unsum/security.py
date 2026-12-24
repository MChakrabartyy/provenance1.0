"""Passwords, sessions, tokens and the one stored secret (a person's Tiingo key)."""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Connection, delete, func, insert, select

from unsum.tables import attempts

SESSION_DAYS = 30
ATTEMPT_WINDOW = timedelta(minutes=15)
ATTEMPT_LIMIT = 10
TOKEN_PREFIX = "unsum_"

_hasher = PasswordHasher()
# Checked when an email is unknown, so that takes as long as a wrong password.
_DECOY = _hasher.hash(secrets.token_hex(16))
_CODE_LETTERS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"


def now() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def password_matches(stored: str | None, given: str) -> bool:
    try:
        return _hasher.verify(stored or _DECOY, given) and stored is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def digest(token: str) -> str:
    """Tokens are long and random, so a plain hash is enough to make a leaked table useless."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_recovery_code() -> str:
    letters = "".join(secrets.choice(_CODE_LETTERS) for _ in range(20))
    return "-".join(letters[i : i + 5] for i in range(0, 20, 5))


def plain_code(code: str) -> str:
    return "".join(c for c in code.upper() if c.isalnum())


def too_many_attempts(conn: Connection, key: str) -> bool:
    since = now() - ATTEMPT_WINDOW
    conn.execute(delete(attempts).where(attempts.c.at < since))
    count = conn.scalar(select(func.count()).select_from(attempts).where(attempts.c.key == digest(key)))
    return (count or 0) >= ATTEMPT_LIMIT


def record_attempt(conn: Connection, key: str) -> None:
    conn.execute(insert(attempts).values(key=digest(key), at=now()))


def _box(secret: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def seal(secret: str, text: str) -> str:
    return _box(secret).encrypt(text.encode()).decode()


def unseal(secret: str, text: str) -> str | None:
    try:
        return _box(secret).decrypt(text.encode()).decode()
    except InvalidToken:
        return None
