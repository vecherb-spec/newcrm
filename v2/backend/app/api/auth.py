import asyncio

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import create_access_token, verify_password
from app.models import User

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    login: str
    password: str


def user_out(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "login": user.login,
        "full_name": user.full_name,
        "role": user.role,
    }


@router.post("/login")
async def login(payload: LoginIn, response: Response, session: AsyncSession = Depends(get_session)) -> dict:
    ident = payload.login.strip()
    user = await session.scalar(select(User).where(or_(User.email == ident, User.login == ident)))
    password_ok = bool(user) and await asyncio.to_thread(verify_password, payload.password, user.password_hash)
    if user is None or not password_ok:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    token = create_access_token(str(user.id), {"role": user.role})
    settings = get_settings()
    response.set_cookie(
        settings.cookie_name,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure or settings.environment == "production",
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )
    return user_out(user)


@router.post("/logout")
async def logout(response: Response) -> dict:
    settings = get_settings()
    response.delete_cookie(settings.cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(current_user)) -> dict:
    return user_out(user)
