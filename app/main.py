from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.core.config import get_settings
from app.integrations.webhooks import router as webhook_router
from app.modules.assistant.router import router as assistant_router
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.auth.router import get_current_user
from app.modules.auth.router import router as auth_router
from app.modules.calculator import models as calculator_models  # noqa: F401
from app.modules.calculator.router import router as calculator_router

# Import models so Alembic sees every table through Base.metadata.
from app.modules.crm import models as crm_models  # noqa: F401
from app.modules.crm.router import router as crm_router
from app.modules.documents import models as documents_models  # noqa: F401
from app.modules.documents.router import router as documents_router
from app.modules.finance import models as finance_models  # noqa: F401
from app.modules.finance.router import router as finance_router
from app.modules.inbox import models as inbox_models  # noqa: F401
from app.modules.inbox.router import router as inbox_router
from app.modules.installations import models as installations_models  # noqa: F401
from app.modules.installations.router import router as installations_router
from app.modules.inventory import models as inventory_models  # noqa: F401
from app.modules.inventory.router import router as inventory_router
from app.modules.kp import models as kp_models  # noqa: F401
from app.modules.kp.router import router as kp_router
from app.modules.projects import models as project_models  # noqa: F401
from app.modules.projects.router import router as projects_router
from app.modules.tasks.router import router as tasks_router

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="ERP/CRM and operations workspace for LED screen production",
)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

for router in (
    crm_router,
    calculator_router,
    projects_router,
    inventory_router,
    finance_router,
    documents_router,
    tasks_router,
    inbox_router,
    installations_router,
    kp_router,
):
    app.include_router(
        router,
        prefix="/api/v1",
        dependencies=[Depends(get_current_user)],
    )

app.include_router(auth_router, prefix="/api/v1")
app.include_router(webhook_router, prefix="/api/v1")
app.include_router(assistant_router)


SPA_DIR = Path(__file__).parent / "static" / "spa"
if (SPA_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=SPA_DIR / "assets"), name="spa-assets")


@app.get("/health", tags=["System"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}


def _spa_or_legacy(request: Request) -> FileResponse | HTMLResponse:
    spa_index = SPA_DIR / "index.html"
    if spa_index.is_file():
        return FileResponse(spa_index)
    return templates.TemplateResponse(request=request, name="dashboard.html")


@app.get("/", response_model=None, include_in_schema=False)
async def dashboard(request: Request) -> FileResponse | HTMLResponse:
    return _spa_or_legacy(request)


@app.get("/{full_path:path}", response_model=None, include_in_schema=False)
async def spa_fallback(request: Request, full_path: str) -> FileResponse | HTMLResponse:
    if full_path.startswith(("api/", "docs", "redoc", "openapi.json", "health")):
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Not Found")
    static_candidate = SPA_DIR / full_path
    if static_candidate.is_file() and SPA_DIR in static_candidate.resolve().parents:
        return FileResponse(static_candidate)
    return _spa_or_legacy(request)
