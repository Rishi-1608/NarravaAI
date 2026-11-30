import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.routers import auth, chat, characters, groups, share, upload

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

# Error tracking: on only when SENTRY_DSN is set (Render env). Unhandled
# exceptions and ERROR log lines (e.g. a retired Groq model) are reported.
if settings.SENTRY_DSN:
    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            environment="render" if os.getenv("RENDER") else "local",
            traces_sample_rate=0.0,   # errors only: stay inside the free tier
        )
        logger.info("Sentry error tracking on")
    except Exception as exc:  # never let monitoring stop the app
        logger.warning("Sentry not started: %s", exc)

@asynccontextmanager
async def lifespan(_app):
    _startup()
    yield
    from app.services import db
    db.close_pool()


app = FastAPI(
    lifespan=lifespan,
    title="Novel Character Chat API",
    description=(
        "Upload a novel PDF, get back its characters, and chat with any of "
        "them — including psychologically-consistent answers for things the "
        "novel never states outright."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

app.include_router(auth.router)
app.include_router(upload.router)
app.include_router(characters.router)
app.include_router(chat.router)
app.include_router(groups.router)
app.include_router(share.router)


# Ensure CORS headers are present on ALL error responses (401, 500, etc.)
@app.exception_handler(Exception)
async def cors_exception_handler(request: Request, exc: Exception):
    from fastapi.exceptions import HTTPException as FastAPIHTTPException
    if isinstance(exc, FastAPIHTTPException):
        status_code = exc.status_code
        detail = exc.detail
    else:
        status_code = 500
        detail = "Internal server error"

    origin = request.headers.get("origin", "")
    headers = {}
    if origin in settings.allowed_origins:
        headers["access-control-allow-origin"] = origin
        headers["access-control-allow-credentials"] = "true"

    return JSONResponse(
        status_code=status_code,
        content={"detail": detail},
        headers=headers,
    )


@app.get("/health", tags=["meta"])
async def health_check():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Debug / monitoring endpoint — shows current RSS.  Only enabled when
# the DEBUG_MEMORY env var is set (safe to leave off in production).
# ---------------------------------------------------------------------------
if os.getenv("DEBUG_MEMORY", "").lower() in ("1", "true", "yes"):  # off unless explicitly enabled

    @app.get("/debug/memory", tags=["meta"])
    async def debug_memory():
        from app.services.memory_guard import get_rss_mb
        rss = get_rss_mb()
        return {
            "rss_mb": round(rss, 1),
            "limit_mb": settings.MEMORY_LIMIT_MB,
            "threshold_mb": round(
                settings.MEMORY_LIMIT_MB * settings.MEMORY_REFUSE_THRESHOLD_PCT, 1
            ),
            "headroom_mb": round(settings.MEMORY_LIMIT_MB - rss, 1),
        }


def _startup():
    from app.services import db, ingest
    db.init_db()
    resumed = ingest.resume_interrupted()
    if resumed:
        logger.info("Resuming %d upload(s) cut off by the last restart", resumed)
    if settings.WARM_EMBEDDER_ON_STARTUP:
        import threading
        from app.services import vector_store
        threading.Thread(target=vector_store.warm_up, name="embedder-warmup", daemon=True).start()
        from app.services import llm_client
        threading.Thread(target=llm_client.warm_up_local, name="ollama-warmup", daemon=True).start()
    from app.services.memory_guard import log_memory
    log_memory("startup")
    logger.info(
        "Memory budget: %d MB limit, refuse threshold at %.0f%% (%d MB)",
        settings.MEMORY_LIMIT_MB,
        settings.MEMORY_REFUSE_THRESHOLD_PCT * 100,
        settings.MEMORY_LIMIT_MB * settings.MEMORY_REFUSE_THRESHOLD_PCT,
    )
