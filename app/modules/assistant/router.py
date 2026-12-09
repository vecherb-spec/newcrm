"""REST for the external assistant. Token from ASSISTANT_API_TOKEN. Integrations do not create deals."""

import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.modules.crm.models import Lead
from app.modules.kp.models import BossMessage, ScreenQuote
from app.modules.kp.router import CalcIn, _public_quote
from app.modules.kp.service import save_quote

router = APIRouter(prefix="/api/assistant", tags=["Assistant"])


async def require_assistant(authorization: str | None = Header(default=None)) -> None:
    settings = get_settings()
    expected = settings.assistant_api_token.get_secret_value() if settings.assistant_api_token else None
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Неверный токен ассистента")


class AssistantMessage(BaseModel):
    deal_id: UUID
    text: str = Field(min_length=1)


class DealPatch(BaseModel):
    title: str | None = None
    status: str | None = None
    amount: float | None = None


@router.post("/messages", status_code=201)
async def assistant_reply(
    payload: AssistantMessage,
    _: None = Depends(require_assistant),
    session: AsyncSession = Depends(get_session),
) -> dict:
    lead = await session.get(Lead, payload.deal_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    pending = list(
        await session.scalars(
            select(BossMessage).where(
                BossMessage.lead_id == lead.id,
                BossMessage.direction == "user",
                BossMessage.status == "pending",
            )
        )
    )
    for item in pending:
        item.status = "answered"
    session.add(BossMessage(lead_id=lead.id, direction="boss", body=payload.text, status="answered"))
    await session.commit()
    return {"status": "saved"}


@router.get("/deals")
async def list_deals(
    _: None = Depends(require_assistant),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    rows = await session.scalars(select(Lead).order_by(Lead.created_at.desc()).limit(100))
    return [
        {"id": str(row.id), "title": row.title, "status": row.status, "amount": str(row.amount or "")}
        for row in rows
    ]


@router.get("/deals/{deal_id}")
async def get_deal(
    deal_id: UUID,
    _: None = Depends(require_assistant),
    session: AsyncSession = Depends(get_session),
) -> dict:
    lead = await session.get(Lead, deal_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    quotes = list(
        await session.scalars(select(ScreenQuote).where(ScreenQuote.lead_id == lead.id).order_by(ScreenQuote.version.desc()))
    )
    return {
        "id": str(lead.id),
        "title": lead.title,
        "status": lead.status,
        "amount_without_vat": str(lead.amount or ""),
        "quotes": [_public_quote(item) for item in quotes],
    }


@router.patch("/deals/{deal_id}")
async def patch_deal(
    deal_id: UUID,
    payload: DealPatch,
    _: None = Depends(require_assistant),
    session: AsyncSession = Depends(get_session),
) -> dict:
    lead = await session.get(Lead, deal_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    if payload.title is not None:
        lead.title = payload.title
    if payload.status is not None:
        lead.status = payload.status
    if payload.amount is not None:
        from decimal import Decimal

        lead.amount = Decimal(str(payload.amount))
    await session.commit()
    return {"id": str(lead.id), "title": lead.title, "status": lead.status, "amount": str(lead.amount or "")}


@router.post("/deals/{deal_id}/calculations", status_code=201)
async def assistant_calculate(
    deal_id: UUID,
    payload: CalcIn,
    _: None = Depends(require_assistant),
    session: AsyncSession = Depends(get_session),
) -> dict:
    lead = await session.get(Lead, deal_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    try:
        quote = await save_quote(session, lead, payload.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    await session.commit()
    return _public_quote(quote)
