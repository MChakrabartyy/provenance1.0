"""The Unsum API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Any
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import Connection

from unsum import assistant, config, db, guard, site, store
from unsum.api import accounts, writing
from unsum.api.reading import routes
from unsum.sources.treasury import Feed

ABOUT = """
Read a portfolio's exposure, and the working behind every number in it.

`/api/sample` is a sample portfolio that needs no login. `/api/book` is your own. To use it from a script,
create a token in Settings and send it as `Authorization: Bearer <token>`. Tokens can read but not change
anything.

Amounts are strings, so no digit is lost. Dates are `YYYY-MM-DD`.
"""

_SAFE = {"GET", "HEAD", "OPTIONS"}


def sample_portfolio() -> store.Portfolio:
    return store.Sample()


def own_portfolio(
    user: Annotated[Any, Depends(accounts.reader)], conn: Annotated[Connection, Depends(db.connection)]
) -> store.Portfolio:
    return store.Saved(conn, user)


def create_app(settings: config.Settings | None = None, http: httpx.Client | None = None) -> FastAPI:
    settings = settings or config.load()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.database_url:
            app.state.engine = db.connect(settings.database_url)
            db.migrate(app.state.engine)
        async with tools.session_manager.run():
            yield
        if app.state.engine is not None:
            app.state.engine.dispose()
        app.state.http.close()

    app = FastAPI(
        title="Unsum",
        version="1.0",
        description=ABOUT,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = None
    app.state.http = http or httpx.Client(timeout=10, follow_redirects=False)
    app.state.treasury = Feed(app.state.http)
    tools, tools_app = assistant.create(app)

    @app.middleware("http")
    async def protect(request: Request, call_next: Any) -> Any:
        """Refuses changes sent from other sites, and keeps private answers out of shared caches."""
        origin = request.headers.get("origin")
        if request.method not in _SAFE and origin and urlsplit(origin).netloc != _host(request):
            return JSONResponse({"detail": "This request came from another site"}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith(("/api/", "/mcp")) and not request.url.path.startswith("/api/sample"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def explain(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        where = [str(p) for p in first["loc"] if p not in ("body", "query", "path")]
        message = first["msg"].removeprefix("Value error, ")
        named = f"{' '.join(where).replace('_', ' ')}: {message}" if where else message
        text = message if first["type"] == "value_error" else named[:1].upper() + named[1:]
        return JSONResponse({"detail": text}, 422)

    @app.get("/api/health", tags=["Service"])
    def health(request: Request) -> dict[str, Any]:
        """`session` says only that a login cookie was sent, not that it is still good."""
        return {"ok": True, "accounts": settings.accounts_enabled, "session": accounts.COOKIE in request.cookies}

    @app.get("/api/rates", tags=["Service"], summary="Today's Treasury rates, live from the US Treasury")
    def rates(request: Request) -> dict[str, Any]:
        try:
            found = request.app.state.treasury.on_or_before(date.today())
        except (httpx.HTTPError, ValueError) as error:
            raise HTTPException(502, "The Treasury is not answering. Try again in a minute") from error
        if found is None:
            raise HTTPException(502, "The Treasury has not published a rate in the last ten days")
        on, curve = found
        return {"on": on, "source": "home.treasury.gov", "rates": {tenor: f"{v:f}" for tenor, v in curve.items()}}

    app.include_router(routes(sample_portfolio), prefix="/api/sample", tags=["Sample portfolio"])
    app.include_router(routes(own_portfolio), prefix="/api/book", tags=["Your portfolio"])
    app.include_router(writing.router, prefix="/api/book", tags=["Changing your portfolio"])
    app.include_router(accounts.router, prefix="/api/auth", tags=["Account"])
    app.router.routes.extend(tools_app.routes)
    if settings.site:
        site.serve(app, settings.site)
    # Added last, so it runs first.
    app.add_middleware(guard.Guard, header=settings.visitor_header, per_minute=settings.per_minute)
    return app


def _host(request: Request) -> str:
    return request.headers.get("x-forwarded-host") or request.headers.get("host", "")


app = create_app()
