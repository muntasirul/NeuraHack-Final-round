from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import re
import time
import uuid

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import api_health, api_metrics, router as api_v1_router
from app.config import DATA_PACK_DIR, DB_PATH, ROOT_DIR
from app.observability.logging import get_logger
from app.observability.metrics import record_http_request
from app.runtime import AppRuntime

_LOGGER = get_logger("app.http")

_DMA_ID_RE = re.compile(r"/DMA-[A-Z]{3}-\d{3}")
_CASE_ID_RE = re.compile(r"/CASE-\d+")


def _normalize_path_label(path: str) -> str:
    label = _DMA_ID_RE.sub("/{dma_id}", path)
    label = _CASE_ID_RE.sub("/{case_id}", label)
    return label


def create_app(
    db_path: Path | str = DB_PATH,
    data_pack_dir: Path | str = DATA_PACK_DIR,
) -> FastAPI:
    """FastAPI application factory."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.runtime = AppRuntime(db_path=db_path, data_pack_dir=data_pack_dir)
        yield
        app.state.runtime.close()

    app = FastAPI(
        title="Water Loss & Leak Prioritization Command Platform",
        version="1.0.0",
        description="NSUCEC NeuraHack 2026 Final Round — Team NewFaces in AI-era",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def observability_middleware(request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            dur = time.perf_counter() - t0
            path_label = _normalize_path_label(request.url.path)
            record_http_request(request.method, path_label, status_code, dur)
            if not request.url.path.startswith("/assets/"):
                _LOGGER.info(
                    "http_request",
                    extra={
                        "event": "http_request",
                        "request_id": req_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status": status_code,
                        "latency_ms": round(dur * 1000.0, 2),
                    },
                )

    app.include_router(api_v1_router)

    # Root aliases for standard healthchecks and Prometheus scrapers.
    app.add_api_route("/health", api_health, methods=["GET"], tags=["ops"])
    app.add_api_route("/metrics", api_metrics, methods=["GET"], tags=["ops"])

    # Serve built React frontend if present (Phase 4/5).
    dist_dir = ROOT_DIR / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_root() -> FileResponse:
            return FileResponse(dist_dir / "index.html")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> Response:
            candidate = dist_dir / full_path
            if candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
