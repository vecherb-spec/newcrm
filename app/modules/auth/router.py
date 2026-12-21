from typing import Annotated
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.security import (
    create_access_token,
    create_service_token,
    decode_access_token,
    hash_password,
    hash_service_token,
    verify_password,
)
from app.modules.auth.models import ApiToken, User, UserRole

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")
SessionDep = Annotated[AsyncSession, Depends(get_session)]


class UserCreate(BaseModel):
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=128)
    role: UserRole = UserRole.ADMIN


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    role: UserRole
    is_active: bool


class TokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ApiTokenCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)


class ApiTokenRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_by_id: UUID
    is_active: bool


class ApiTokenCreated(ApiTokenRead):
    token: str


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], session: SessionDep
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if token.startswith("svc_"):
        api_token = await session.scalar(
            select(ApiToken).where(
                ApiToken.token_hash == hash_service_token(token),
                ApiToken.is_active.is_(True),
            )
        )
        if api_token is None:
            raise credentials_error
        user_id = api_token.created_by_id
    else:
        try:
            payload = decode_access_token(token)
            user_id = UUID(payload["sub"])
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as error:
            raise credentials_error from error
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise credentials_error
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("/bootstrap", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def bootstrap_admin(payload: UserCreate, session: SessionDep) -> User:
    """Create the first administrator; permanently closes after any user exists."""
    if await session.scalar(select(func.count()).select_from(User)):
        raise HTTPException(status_code=409, detail="Bootstrap is already complete")
    user = User(
        email=payload.email.casefold(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=UserRole.ADMIN,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.post("/token", response_model=TokenRead)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep
) -> TokenRead:
    user = await session.scalar(select(User).where(User.email == form.username.casefold()))
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(str(user.id), {"role": user.role.value})
    return TokenRead(access_token=token)


@router.get("/me", response_model=UserRead)
async def current_user(user: CurrentUser) -> User:
    return user


@router.get("/users", response_model=list[UserRead])
async def list_users(session: SessionDep, _actor: CurrentUser) -> list[User]:
    result = await session.scalars(select(User).order_by(User.full_name))
    return list(result)


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(payload: UserCreate, session: SessionDep, actor: CurrentUser) -> User:
    if actor.role is not UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Administrator role required")
    if await session.scalar(select(User.id).where(User.email == payload.email.casefold())):
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(
        email=payload.email.casefold(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.get("/api-tokens", response_model=list[ApiTokenRead])
async def list_api_tokens(session: SessionDep, actor: CurrentUser) -> list[ApiToken]:
    if actor.role is not UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Administrator role required")
    result = await session.scalars(select(ApiToken).order_by(ApiToken.created_at.desc()))
    return list(result)


@router.post("/api-tokens", response_model=ApiTokenCreated, status_code=status.HTTP_201_CREATED)
async def create_api_token(
    payload: ApiTokenCreate,
    session: SessionDep,
    actor: CurrentUser,
) -> ApiTokenCreated:
    if actor.role is not UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Administrator role required")
    token = create_service_token()
    api_token = ApiToken(
        name=payload.name,
        token_hash=hash_service_token(token),
        created_by_id=actor.id,
    )
    session.add(api_token)
    await session.commit()
    await session.refresh(api_token)
    response = ApiTokenRead.model_validate(api_token).model_dump()
    return ApiTokenCreated.model_validate({**response, "token": token})


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    role: UserRole | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=128)


@router.patch("/users/{user_id}", response_model=UserRead)
async def update_user(
    user_id: UUID,
    payload: UserUpdate,
    session: SessionDep,
    actor: CurrentUser,
) -> User:
    if actor.role is not UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Administrator role required")
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    data = payload.model_dump(exclude_unset=True)
    password = data.pop("password", None)
    for field, value in data.items():
        setattr(user, field, value)
    if password:
        user.password_hash = hash_password(password)
    await session.commit()
    await session.refresh(user)
    return user


@router.delete("/api-tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_token(
    token_id: UUID,
    session: SessionDep,
    actor: CurrentUser,
) -> None:
    if actor.role is not UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Administrator role required")
    api_token = await session.get(ApiToken, token_id)
    if api_token is None:
        raise HTTPException(status_code=404, detail="Токен не найден")
    await session.delete(api_token)
    await session.commit()
