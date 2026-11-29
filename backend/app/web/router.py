from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

DASHBOARD_DIR = Path(__file__).resolve().parents[3] / "dashboard"
ASSETS_DIR = DASHBOARD_DIR / "assets"

router = APIRouter(tags=["web"])


@router.get("/", include_in_schema=False)
def dashboard_index() -> FileResponse:
    return FileResponse(DASHBOARD_DIR / "index.html")


@router.get("/dashboard", include_in_schema=False)
def dashboard_alias() -> FileResponse:
    return FileResponse(DASHBOARD_DIR / "index.html")


@router.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest() -> FileResponse:
    return FileResponse(
        DASHBOARD_DIR / "manifest.webmanifest",
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    return FileResponse(
        DASHBOARD_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


def install_dashboard(app: FastAPI) -> None:
    if not DASHBOARD_DIR.is_dir():
        raise RuntimeError(f"BEAST dashboard directory not found: {DASHBOARD_DIR}")
    app.include_router(router)
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="dashboard-assets")
