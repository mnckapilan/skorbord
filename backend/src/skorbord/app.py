"""FastAPI application factory."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from skorbord import db, photos, storage
from skorbord.api import router
from skorbord.catalogue import CatalogueStore
from skorbord.clock import ClockFn, utcnow
from skorbord.events import Broker
from skorbord.game import CONTENT
from skorbord.guard import Budget
from skorbord.judge import Judge, NullJudge, OpenRouterJudge
from skorbord.judging import recover_unjudged
from skorbord.limits import Limiter
from skorbord.schema import Content
from skorbord.settings import Settings

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    content: Content | None = None,
    clock: ClockFn | None = None,
    judge: Judge | None = None,
) -> FastAPI:
    """Build the app. `clock` returns the current aware UTC time (injectable for tests)."""
    settings = settings or Settings()
    content_ = content or CONTENT
    clock_ = clock or utcnow
    judge_ = judge or _default_judge(settings)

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
        app.state.limiter = Limiter(enabled=settings.rate_limits)
        app.state.judge = judge_
        app.state.budget = budget = Budget(
            settings.judge_calls_per_game, settings.judge_calls_per_hour, clock_
        )
        app.state.catalogue = catalogue = CatalogueStore(settings.catalogue_path)
        catalogue.load()
        # Idle games and stray photos go now and every so often (before re-judging, so
        # nothing is judged for a game about to go).
        storage.clean_up_safely(conn, settings, app.state.broker, clock_())
        cleanup = asyncio.create_task(
            storage.clean_up_periodically(conn, settings, app.state.broker, clock_)
        )
        # Answers that were mid-judging when the process last stopped get judged again.
        recovery = asyncio.create_task(
            recover_unjudged(
                conn,
                judge_,
                app.state.broker,
                app.state.content,
                settings.photos_dir,
                catalogue,
                budget,
                clock_(),
            )
        )
        try:
            yield
        finally:
            for task in (recovery, cleanup):
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            catalogue.close()
            conn.close()

    app = FastAPI(title="skorbord", lifespan=lifespan)
    app.state.clock = clock_
    app.include_router(router)
    _mount_photos(app, settings.photos_dir)  # before the SPA fallback, which would shadow it
    _mount_frontend(app, settings.static_dir)
    return app


def _default_judge(settings: Settings) -> Judge:
    key = settings.openrouter_api_key
    if key is None:
        return NullJudge()
    return OpenRouterJudge(
        key.get_secret_value(),
        settings.judge_model,
        settings.judge_timeout_seconds,
        photo_timeout=settings.photo_judge_timeout_seconds,
    )


def _mount_photos(app: FastAPI, photos_dir: Path) -> None:
    @app.get(f"{photos.URL_PREFIX}{{name}}", include_in_schema=False)
    async def photo(name: str) -> FileResponse:
        path = photos.path_for(photos_dir, name)
        if path is None:
            raise HTTPException(status_code=404)
        # Names are random and never reused, so a photo never changes.
        return FileResponse(
            path,
            headers={
                "Cache-Control": "private, max-age=31536000, immutable",
                "X-Content-Type-Options": "nosniff",
            },
        )


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    if not static_dir.is_dir():
        logger.info("static dir %s not found; not serving frontend", static_dir)
        return
    root = static_dir.resolve()
    index = root / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        if path.split("/", 1)[0] in ("api", "photos"):
            raise HTTPException(status_code=404)
        candidate = (root / path).resolve()
        if candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        if not index.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(index)


app = create_app()
