from __future__ import annotations

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import api_router
from app.core.config import get_settings
from app.core.database import init_db
from app.observability.logging import configure_logging, get_logger

logger = get_logger("devflow.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.debug)
    init_db()
    logger.info("devflow_api_started", env=settings.app_env, sandbox_mode=settings.sandbox_mode)
    yield
    logger.info("devflow_api_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="DevFlow AI API",
        version="0.1.0",
        description="Autonomous AI software engineering platform API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Simple deterministic in-process rate limiter & request size guard
    rate_buckets: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > settings.max_request_body_bytes:
            return JSONResponse(status_code=413, content={"detail": "Request payload too large."})

        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= settings.rate_limit_requests_per_minute:
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded."})
        bucket.append(now)

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
