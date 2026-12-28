"""Serves the built website from the same address as the API, so one container is the whole product."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

HEADERS = {
    # Bars and the chart are drawn with inline styles. Nothing is loaded from another site.
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "Cache-Control": "no-cache",
}


class Built(StaticFiles):
    """Files whose names contain a hash of their contents, so a browser can keep them for good."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def serve(app: FastAPI, folder: Path) -> None:
    root = folder.resolve()
    app.mount("/assets", Built(directory=root / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> FileResponse:
        """A file if there is one, and otherwise the app, which knows its own pages."""
        if path.startswith("api/"):
            raise HTTPException(404, "There is nothing at this address")
        wanted = (root / path).resolve()
        if wanted.is_file() and wanted.is_relative_to(root):
            return FileResponse(wanted)
        return FileResponse(root / "index.html", headers=HEADERS)
