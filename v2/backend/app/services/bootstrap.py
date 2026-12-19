from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import IntegrationFlag, NumberCounter, PipelineStage, User
from app.services.legal import ensure_legal_entities
from app.stages import DEFAULT_STAGES

INTEGRATIONS = ("tbank", "bidzaar", "diadoc", "yandex_disk", "email", "max", "telegram")


async def ensure_bootstrap(session: AsyncSession) -> User:
    settings = get_settings()
    for code, name, order, won, lost in DEFAULT_STAGES:
        existing = await session.get(PipelineStage, code)
        if existing is None:
            session.add(
                PipelineStage(code=code, name=name, sort_order=order, is_won=won, is_lost=lost)
            )
        else:
            existing.name = name
            existing.sort_order = order
            existing.is_won = won
            existing.is_lost = lost
    for key in INTEGRATIONS:
        if await session.get(IntegrationFlag, key) is None:
            session.add(IntegrationFlag(key=key, enabled=False))
    if await session.get(NumberCounter, "quote") is None:
        session.add(NumberCounter(name="quote", last_value=0))
    if await session.get(NumberCounter, "invoice") is None:
        session.add(NumberCounter(name="invoice", last_value=0))
    if await session.get(NumberCounter, "document") is None:
        session.add(NumberCounter(name="document", last_value=0))
    await ensure_legal_entities(session)

    user = await session.scalar(select(User).where(User.email == settings.admin_email))
    if user is None:
        user = await session.scalar(select(User).where(User.login == settings.admin_login))
    password = settings.admin_password.get_secret_value()
    if user is None:
        user = User(
            email=settings.admin_email,
            login=settings.admin_login,
            full_name=settings.admin_full_name,
            password_hash=hash_password(password),
            role="owner",
        )
        session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def next_number(session: AsyncSession, name: str) -> int:
    counter = await session.get(NumberCounter, name)
    if counter is None:
        counter = NumberCounter(name=name, last_value=0)
        session.add(counter)
        await session.flush()
    counter.last_value += 1
    await session.flush()
    return counter.last_value
