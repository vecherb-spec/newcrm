"""REST for the external assistant. Token from ASSISTANT_API_TOKEN. Integrations do not create deals."""

import hashlib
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
from app.modules.kp.service import reconcile_boss_thread, save_quote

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
    reply_to: UUID | None = None


def feed_key_matches(provided: str, expected: str) -> bool:
    return hmac.compare_digest(
        hashlib.sha256(provided.encode()).digest(),
        hashlib.sha256(expected.encode()).digest(),
    )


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
    if payload.reply_to is not None:
        question = await session.get(BossMessage, payload.reply_to)
        if question is None or question.lead_id != lead.id or question.direction != "user":
            raise HTTPException(status_code=404, detail="Вопрос не найден")
        question.status = "answered"
    else:
        pending = list(
            await session.scalars(
                select(BossMessage).where(
                    BossMessage.lead_id == lead.id,
                    BossMessage.direction == "user",
                    BossMessage.status.in_(("pending", "failed")),
                )
            )
        )
        for item in pending:
            item.status = "answered"
    session.add(BossMessage(lead_id=lead.id, direction="boss", body=payload.text, status="answered"))
    await session.commit()
    return {"status": "saved"}


@router.get("/pending")
async def pending_questions(
    key: str = "",
    session: AsyncSession = Depends(get_session),
) -> dict:
    settings = get_settings()
    expected = settings.assistant_feed_key.get_secret_value() if settings.assistant_feed_key else ""
    if not expected.strip() or not feed_key_matches(key, expected):
        raise HTTPException(status_code=404, detail="Not found")
    open_rows = list(
        await session.scalars(
            select(BossMessage).where(
                BossMessage.direction == "user",
                BossMessage.status.in_(("pending", "failed")),
            )
        )
    )
    lead_ids = {row.lead_id for row in open_rows}
    replies = []
    if lead_ids:
        replies = list(
            await session.scalars(
                select(BossMessage).where(
                    BossMessage.lead_id.in_(lead_ids),
                    BossMessage.direction == "boss",
                )
            )
        )
    threads: dict[UUID, list[BossMessage]] = {}
    for row in [*open_rows, *replies]:
        threads.setdefault(row.lead_id, []).append(row)
    changed = any(reconcile_boss_thread(thread) for thread in threads.values())
    if changed:
        await session.commit()
    open_rows = [row for row in open_rows if row.status in {"pending", "failed"}]
    open_rows.sort(key=lambda row: row.created_at, reverse=True)
    open_rows = open_rows[:20]
    titles = {}
    if open_rows:
        lead_rows = await session.scalars(select(Lead).where(Lead.id.in_({row.lead_id for row in open_rows})))
        titles = {lead.id: lead.title for lead in lead_rows}
    return {
        "items": [
            {
                "id": str(row.id),
                "deal_id": str(row.lead_id),
                "deal_title": titles.get(row.lead_id, ""),
                "text": row.body,
                "author": row.author_name or "",
                "created_at": row.created_at.isoformat(),
            }
            for row in open_rows
        ]
    }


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
