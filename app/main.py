"""Creates the FastAPI app.

Run: uvicorn app.main:create_app --factory --port 8000
If frontend/dist exists, the React app is served too.
"""

from __future__ import annotations

import logging
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api import analysis, auth, chat, collections, dashboard, documents, search
from app.config import Settings, get_settings
from app.database.db import make_engine, make_session_factory
from app.database.qdrant import VectorStore
from app.services.context import AppContext
from app.services.demo import cleanup_expired_demo_users
from app.services.ingestion import IngestionService
from app.services.model_manager import ModelManager
from app.services.retrieval import RetrievalService

logger = logging.getLogger("documind")


def build_context(settings: Settings, models: ModelManager | None = None, synchronous_ingestion: bool = False) -> AppContext:
    secret = settings.secret_key
    if not secret:
        secret = secrets.token_urlsafe(48)
        logger.warning("RAG_SECRET_KEY is not set: using a random key, so sessions end when the server restarts.")
    engine = make_engine(settings.database_url)
    ctx = AppContext(
        settings=settings,
        secret_key=secret,
        session_factory=make_session_factory(engine),
        vector_store=VectorStore(settings.qdrant_collection, settings.embedding_dim,
                                 path=settings.qdrant_path, url=settings.qdrant_url),
        models=models or ModelManager(settings),
    )
    ctx.retrieval = RetrievalService(ctx)
    ctx.ingestion = IngestionService(ctx, synchronous=synchronous_ingestion)
    return ctx


def start_background_work(ctx: AppContext) -> None:
    """Start-up jobs. Normally run by the app's lifespan; call it yourself when the
    app is mounted inside another server (lifespans don't run for mounted apps)."""
    if ctx.settings.warmup_models:
        threading.Thread(target=ctx.models.warmup, name="model-warmup", daemon=True).start()
    with ctx.session_factory() as db:
        removed = cleanup_expired_demo_users(ctx, db)
        if removed:
            logger.info("Removed %d expired demo account(s)", removed)
    resumed = ctx.ingestion.resume_unfinished()
    if resumed:
        logger.info("Resumed processing of %d document(s)", resumed)


def create_app(settings: Settings | None = None, models: ModelManager | None = None,
               synchronous_ingestion: bool = False) -> FastAPI:
    settings = settings or get_settings()
    ctx = build_context(settings, models, synchronous_ingestion)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        start_background_work(ctx)
        yield
        ctx.ingestion.shutdown()
        ctx.vector_store.close()

    app = FastAPI(
        title=f"{settings.app_name} API",
        description="Private document intelligence with hybrid retrieval and grounded, cited answers.",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.ctx = ctx

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if settings.frame_ancestors:
            # e.g. Hugging Face shows Spaces inside an iframe on huggingface.co
            sources = " ".join(["'self'", *settings.frame_ancestors])
            response.headers.setdefault("Content-Security-Policy", f"frame-ancestors {sources}")
        else:
            response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return response

    for module in (auth, documents, collections, search, chat, analysis, dashboard):
        app.include_router(module.router, prefix="/api")

    _mount_frontend(app, Path(settings.frontend_dist))
    return app


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the React app. Unknown non-API paths get index.html."""
    index = dist / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/") or not index.exists():
            raise HTTPException(404, "Not found.")
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
