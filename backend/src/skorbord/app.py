"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from skorbord import db
from skorbord.api import router
from skorbord.catalogue import CatalogueStore
from skorbord.clock import ClockFn, utcnow
from skorbord.events import Broker
from skorbord.game import CONTENT
from skorbord.schema import Content
from skorbord.settings import Settings

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    content: Content | None = None,
    clock: ClockFn | None = None,
) -> FastAPI:
    """Build the app. `clock` returns the current aware UTC time (injectable for tests)."""
    settings = settings or Settings()
    content_ = content or CONTENT

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.warn_if_insecure()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        settings.photos_dir.mkdir(parents=True, exist_ok=True)
        settings.catalogue_path.parent.mkdir(parents=True, exist_ok=True)
        conn = db.connect(settings.db_path)
        db.migrate(conn)
        # Re-validate content at startup (models are frozen, but this catches bad construction).
        app.state.content = Content.model_validate(content_.model_dump())
        app.state.settings = settings
        app.state.db = conn
        app.state.broker = Broker()
        app.state.catalogue = catalogue = CatalogueStore(settings.catalogue_path)
        catalogue.load()
        try:
            yield
        finally:
            catalogue.close()
            conn.close()

    app = FastAPI(title="skorbord", lifespan=lifespan)
    app.state.clock = clock or utcnow
    app.include_router(router)
    _mount_frontend(app, settings.static_dir)
    return app


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    if not static_dir.is_dir():
        logger.info("static dir %s not found; not serving frontend", static_dir)
        return
    root = static_dir.resolve()
    index = root / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        candidate = (root / path).resolve()
        if candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        if not index.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(index)


app = create_app()
