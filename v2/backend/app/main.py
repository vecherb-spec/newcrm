from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import Cookie, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

import app.models  # noqa: F401
from app.api.auth import router as auth_router
from app.api.crm import router as crm_router
from app.api.files import router as files_router
from app.api.finance import router as finance_router
from app.api.integrations import router as integrations_router
from app.api.mail import router as mail_router
from app.api.modules import assistant_bot_router
from app.api.modules import router as modules_router
from app.api.quotes import router as quotes_router
from app.api.webhooks import router as webhooks_router
from app.core.config import get_settings
from app.core.db import session_factory
from app.core.security import decode_access_token
from app.events import subscribe
from app.migrate import upgrade_database
from app.models import User
from app.services.bootstrap import ensure_bootstrap

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
    if settings.catalog_path:
        import os

        os.environ["CATALOG_PATH"] = settings.catalog_path
    if settings.price_history_dir:
        import os

        os.environ["PRICE_HISTORY_DIR"] = settings.price_history_dir
    await upgrade_database()
    async with session_factory() as session:
        await ensure_bootstrap(session)
    yield


app = FastAPI(title=settings.app_name, version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(webhooks_router)
app.include_router(crm_router)
app.include_router(quotes_router)
app.include_router(files_router)
app.include_router(mail_router)
app.include_router(finance_router)
app.include_router(integrations_router)
app.include_router(modules_router)
app.include_router(assistant_bot_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "app": "medialive-crm-v2"}


@app.get("/api/events")
async def events(ml_session: str | None = Cookie(default=None, alias="ml_session")):
    if not ml_session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Нужна авторизация")
    try:
        payload = decode_access_token(ml_session)
        user_id = UUID(str(payload["sub"]))
    except Exception as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия недействительна") from error
    async with session_factory() as session:
        user = await session.get(User, user_id)
        if user is None or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Пользователь не найден")
    return StreamingResponse(subscribe(), media_type="text/event-stream")
