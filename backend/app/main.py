from uuid import uuid4

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.router import router as api_v1_router
from app.core.config import get_settings
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging
from app.web.router import install_dashboard

settings = get_settings()
configure_logging(settings)

app = FastAPI(
    title=f"{settings.app_name} API",
    description="BEAST central server API and controlled automation platform",
    version=__version__,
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
async def correlation_id_middleware(request: Request, call_next: object) -> object:
    correlation_id = request.headers.get("x-correlation-id") or str(uuid4())
    request.state.correlation_id = correlation_id
    response = await call_next(request)  # type: ignore[operator]
    response.headers["X-Correlation-ID"] = correlation_id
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
