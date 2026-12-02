import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.routers import auth, chat, documents, quiz, workspace
from app.services import index_queue

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Reconcile jobs a previous process could not finish (ADR-005).

    The index queue lives in this process, so any row still marked
    ``processing`` at startup belongs to a run that died. Leaving it there
    would make the UI poll forever.
    """
    try:
        index_queue.reconcile_interrupted_documents()
    except Exception:
        logger.exception("could not reconcile interrupted index jobs")
    try:
        yield
    finally:
        index_queue.shutdown_index_queue()


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
    # The reader streams the original file and needs to read byte ranges.
    expose_headers=["Accept-Ranges", "Content-Range", "Content-Length"],
)

app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])
app.include_router(quiz.router, prefix="/api/quiz", tags=["quiz"])
app.include_router(workspace.router, prefix="/api/workspace", tags=["workspace"])


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "message": settings.app_name,
        "gemini_status": "Active" if settings.google_api_key_value else "Inactive",
        "environment": settings.environment,
    }


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "healthy", "environment": settings.environment}


def run_dev_server() -> None:
    """Start uvicorn with the configured host, port, reload and event loop.

    uvicorn is imported lazily so importing this module (and therefore the test
    suite) does not require the ASGI server to be installed.
    """
    import uvicorn

    logger.info(
        "starting %s on %s:%s (loop=%s, reload=%s)",
        settings.app_name,
        settings.host,
        settings.port,
        settings.uvicorn_loop,
        settings.uvicorn_reload,
    )
    if settings.uvicorn_reload:
        # Autoreload restarts the process, so uvicorn needs an import string.
        uvicorn.run(
            "app.main:app",
            host=settings.host,
            port=settings.port,
            reload=True,
            loop=settings.uvicorn_loop,
            log_config=None,
        )
        return
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        loop=settings.uvicorn_loop,
        # Keep the app's dictConfig authoritative instead of uvicorn's default.
        log_config=None,
    )


if __name__ == "__main__":
    run_dev_server()
