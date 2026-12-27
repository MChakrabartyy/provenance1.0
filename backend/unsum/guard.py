"""Turns away floods and oversized requests before they reach the engine, the database or another service.

Two kinds of limit work together. The ones here count requests per visitor in memory, so refusing one costs almost
nothing and never wakes the database. They start again when the app restarts. The ones that protect storage and
other people's services are kept in the database (`security.within`), so a restart does not reset them.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("unsum")

# Requests per visitor per minute. A page asks for about five things, so a person does not come near these.
PER_MINUTE: Mapping[str, int] = {"mcp": 60, "auth": 30, "write": 60, "files": 20, "history": 30, "read": 240}
BAD_TOKENS = 20
BAD_TOKENS_WINDOW = 15 * 60

SMALL = 64 * 1024
FILE = 6 * 1024 * 1024
MOST_VISITORS = 20_000

VISITOR = "x-unsum-visitor"
INSIDE = "unsum.inside"
_TOKEN = re.compile(r"unsum_[A-Za-z0-9_-]{43}")


@dataclass
class Window:
    """Counts per key, forgotten all at once when the window ends."""

    seconds: int
    ends: float = 0
    counts: Counter = field(default_factory=Counter)

    def _turn(self) -> None:
        now = time.monotonic()
        if now >= self.ends:
            self.ends = now + self.seconds
            self.counts.clear()

    def _key(self, key: tuple[str, str]) -> tuple[str, str]:
        """Past a point, new visitors share one count, so the counts cannot fill the memory."""
        return key if key in self.counts or len(self.counts) < MOST_VISITORS else (key[0], "everyone else")

    def count(self, kind: str, visitor: str) -> int:
        self._turn()
        return self.counts[self._key((kind, visitor))]

    def add(self, kind: str, visitor: str) -> int:
        self._turn()
        key = self._key((kind, visitor))
        self.counts[key] += 1
        return self.counts[key]

    def left(self) -> int:
        return max(1, int(self.ends - time.monotonic()) + 1)


def visitor(scope: Scope, header: str | None) -> str:
    """The visitor's address. Behind a proxy it is in a header, and only the host knows which one can be trusted.

    A home connection has a whole /64 of IPv6 addresses to pick from, so those count as one visitor.
    """
    sent = Headers(scope=scope).get(header, "").strip() if header else ""
    client = scope.get("client")
    for text in (sent, client[0] if client else ""):
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            continue
        if isinstance(address, ipaddress.IPv6Address):
            if address.ipv4_mapped:
                return str(address.ipv4_mapped)
            return str(ipaddress.ip_network((address, 64), strict=False))
        return str(address)
    return "unknown"


def _kind(method: str, path: str) -> str | None:
    if path.startswith("/mcp"):
        return "mcp"
    if not path.startswith("/api/"):
        return None
    if path.startswith("/api/auth/"):
        return "auth"
    if path.startswith(("/api/book/imports", "/api/book/refresh")) and method == "POST":
        return "files"
    if path.startswith("/api/book/") and method not in ("GET", "HEAD") and not path.endswith("/scenario"):
        return "write"
    if path.endswith("/history") or path == "/api/book/export":
        return "history"
    return "read"


class Guard:
    def __init__(self, app: ASGIApp, header: str | None, per_minute: Mapping[str, int] = PER_MINUTE) -> None:
        self.app = app
        self.header = header
        self.per_minute = per_minute
        self.minute = Window(60)
        self.bad_tokens = Window(BAD_TOKENS_WINDOW)
        self.warned = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path, headers = scope["path"], Headers(scope=scope)
        if scope.get(INSIDE):
            # From the MCP server, which was already counted and passes on whose request it is.
            who = headers.get(VISITOR, "unknown")
        else:
            who = visitor(scope, self.header)
            self._warn(headers)
            kind = _kind(scope["method"], path)
            if kind and self.minute.add(kind, who) > self.per_minute[kind]:
                await _refuse(429, "Too many requests. Wait a minute and try again", self.minute.left())(
                    scope, receive, send
                )
                return
            scope = {**scope, "headers": list(scope["headers"])}
            MutableHeaders(scope=scope)[VISITOR] = who
            most = FILE if path.startswith("/api/book/imports") else SMALL
            body = await _body(headers, receive, most)
            if body is None:
                await _refuse(413, "That is too large to send")(scope, receive, send)
                return
            receive = _replay(body, receive)

        if path.startswith("/api/book/"):
            refusal = self._without_asking_the_database(headers, who)
            if refusal:
                await refusal(scope, receive, send)
                return

            async def watch(message: Message) -> None:
                if message["type"] == "http.response.start" and message["status"] == 401:
                    self.bad_tokens.add("token", who)
                await send(message)

            await self.app(scope, receive, watch)
            return
        await self.app(scope, receive, send)

    def _without_asking_the_database(self, headers: Headers, who: str) -> JSONResponse | None:
        """Answers that need no lookup: nobody is logged in, or the token cannot be one of ours."""
        scheme, _, token = headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer":
            if "unsum_session=" not in headers.get("cookie", ""):
                return _refuse(401, "Log in to continue")
        elif not _TOKEN.fullmatch(token.strip()):
            return _refuse(401, "That API token is not valid")
        if self.bad_tokens.count("token", who) >= BAD_TOKENS:
            return _refuse(429, "Too many attempts. Try again in 15 minutes", self.bad_tokens.left())
        return None

    def _warn(self, headers: Headers) -> None:
        if not self.header and not self.warned and "x-forwarded-for" in headers:
            self.warned = True
            log.warning("Behind a proxy without UNSUM_VISITOR_HEADER, so all visitors share one limit")


def _refuse(status: int, message: str, wait: int | None = None) -> JSONResponse:
    headers = {"Cache-Control": "no-store", **({"Retry-After": str(wait)} if wait else {})}
    return JSONResponse({"detail": message}, status, headers=headers)


async def _body(headers: Headers, receive: Receive, most: int) -> bytes | None:
    """The whole request, or None once it is longer than allowed. The length a client claims is not trusted."""
    claimed = headers.get("content-length", "")
    if claimed.isdigit() and int(claimed) > most:
        return None
    parts, size, more = [], 0, True
    while more:
        message = await receive()
        if message["type"] != "http.request":
            break
        parts.append(message.get("body", b""))
        size += len(parts[-1])
        if size > most:
            return None
        more = message.get("more_body", False)
    return b"".join(parts)


def _replay(body: bytes, receive: Receive) -> Receive:
    sent = False

    async def again() -> Any:
        nonlocal sent
        if sent:
            return await receive()
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    return again
