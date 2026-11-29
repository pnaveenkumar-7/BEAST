import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.router import router as api_v1_router
from app.core.config import get_settings
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging
from app.notifications.worker import start_worker, stop_worker
from app.web.router import install_dashboard
from app.workflows.worker import start_worker as start_workflow_worker
from app.workflows.worker import stop_worker as stop_workflow_worker

SAFE_CORRELATION_ID = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
DASHBOARD_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)

settings = get_settings()
configure_logging(settings)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    start_worker()
    start_workflow_worker()
    try:
        yield
    finally:
        await stop_workflow_worker()
        await stop_worker()


app = FastAPI(
    title=f"{settings.app_name} API",
    description="BEAST central server API and controlled automation platform",
    version=__version__,
    lifespan=lifespan,
)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

install_exception_handlers(app)
app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
install_dashboard(app)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next: object) -> object:
    supplied_id = request.headers.get("x-correlation-id", "").strip()
    correlation_id = (
        supplied_id if SAFE_CORRELATION_ID.fullmatch(supplied_id) else str(uuid4())
    )
    request.state.correlation_id = correlation_id
    response = await call_next(request)  # type: ignore[operator]

    response.headers["X-Correlation-ID"] = correlation_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
    if request.url.path in {"/", "/dashboard"} or request.url.path.startswith("/assets/"):
        response.headers["Content-Security-Policy"] = DASHBOARD_CSP
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


@app.get("/health", tags=["system"])
def liveness() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


def run() -> None:
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.environment == "development",
        log_level=settings.log_level.lower(),
    )
