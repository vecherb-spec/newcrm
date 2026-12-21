import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.db import get_session
from app.events import publish
from app.models import (
    Company,
    Contact,
    Deal,
    DealStageEvent,
    Message,
    PipelineStage,
    Quote,
    StoredFile,
    Task,
    User,
)
from app.phones import normalize_phone
from app.serialize import deal_card
from app.services.messages import ingest_message, refresh_followups
from app.storage import get_storage

router = APIRouter(prefix="/api", tags=["crm"], dependencies=[Depends(current_user)])


class DealIn(BaseModel):
    title: str
    stage_code: str = "NEW_LEAD"
    source: str = "manual"
    amount: float | None = None
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    company_name: str | None = None
    inn: str | None = None
    env: str = "indoor"
    placement: str = "wall"
    construction: str = "monolith"
    pitch: float | None = 2.5
    width_mm: int | None = None
    height_mm: int | None = None


class DealPatch(BaseModel):
    title: str | None = None
    stage_code: str | None = None
    amount: float | None = None
    env: str | None = None
    placement: str | None = None
    construction: str | None = None
    pitch: float | None = None
    width_mm: int | None = None
    height_mm: int | None = None
    installation: str | None = None
    next_contact_at: datetime | None = None
    lost_reason: str | None = None
    company: dict | None = None
    contact: dict | None = None


class ReplyIn(BaseModel):
    channel: str
    body: str = ""
    file_id: UUID | None = None
    quote_id: UUID | None = None


@router.get("/stages")
async def stages(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(PipelineStage).order_by(PipelineStage.sort_order))).all()
    return [
        {"code": row.code, "name": row.name, "sort_order": row.sort_order, "is_won": row.is_won, "is_lost": row.is_lost}
        for row in rows
    ]


@router.get("/deals")
async def list_deals(
    q: str | None = None,
    stage: str | None = None,
    followup: bool = False,
    kind: str = "deal",
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    stmt = select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.kind == kind).order_by(Deal.updated_at.desc())
    if stage:
        stmt = stmt.where(Deal.stage_code == stage)
    if followup:
        stmt = stmt.where(Deal.followup_needed.is_(True))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Deal.title.ilike(like), Deal.source.ilike(like)))
    rows = (await session.scalars(stmt)).all()
    return [deal_card(row) for row in rows]


@router.post("/deals")
async def create_deal(payload: DealIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    company = None
    if payload.company_name or payload.inn:
        company = Company(name=payload.company_name or payload.title, inn=payload.inn)
        session.add(company)
        await session.flush()
    contact = None
    if payload.contact_name or payload.contact_phone or payload.contact_email:
        contact = Contact(
            company_id=company.id if company else None,
            name=payload.contact_name or payload.title,
            phone=payload.contact_phone,
            normalized_phone=normalize_phone(payload.contact_phone),
            email=payload.contact_email,
        )
        session.add(contact)
        await session.flush()
    deal = Deal(
        title=payload.title,
        stage_code=payload.stage_code,
        source=payload.source,
        amount=Decimal(str(payload.amount)) if payload.amount is not None else None,
        company_id=company.id if company else None,
        contact_id=contact.id if contact else None,
        responsible_user_id=user.id,
        kind="deal",
        env=payload.env,
        placement=payload.placement,
        construction=payload.construction,
        pitch=Decimal(str(payload.pitch)) if payload.pitch is not None else None,
        width_mm=payload.width_mm,
        height_mm=payload.height_mm,
    )
    session.add(deal)
    await session.flush()
    session.add(DealStageEvent(deal_id=deal.id, from_code=None, to_code=deal.stage_code, actor_id=user.id))
    await session.commit()
    deal = await session.scalar(
        select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == deal.id)
    )
    publish("deal", {"id": str(deal.id)})
    return deal_card(deal)


@router.get("/deals/{deal_id}")
async def get_deal(deal_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    deal = await session.scalar(
        select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == deal_id)
    )
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    quotes = (
        await session.scalars(select(Quote).where(Quote.deal_id == deal.id).order_by(Quote.version.desc()))
    ).all()
    files = (await session.scalars(select(StoredFile).where(StoredFile.deal_id == deal.id))).all()
    tasks = (await session.scalars(select(Task).where(Task.deal_id == deal.id).order_by(Task.due_at))).all()
    data = deal_card(deal)
    data["quotes"] = [
        {
            "id": str(item.id),
            "version": item.version,
            "is_current": item.is_current,
            "number": item.number,
            "filename": item.filename,
            "total_without_vat": float(item.total_without_vat),
            "total_with_vat": float(item.total_with_vat),
            "purchase_rub": float(item.purchase_rub),
            "screen_profit_rub": float(item.screen_profit_rub),
            "frame_cost_rub": float(item.frame_cost_rub),
            "profit_rub": float(item.profit_rub),
            "pdf_file_id": str(item.pdf_file_id) if item.pdf_file_id else None,
        }
        for item in quotes
    ]
    data["files"] = [
        {"id": str(item.id), "filename": item.filename, "kind": item.kind, "size": item.size} for item in files
    ]
    data["tasks"] = [
        {
            "id": str(item.id),
            "title": item.title,
            "due_at": item.due_at.isoformat() if item.due_at else None,
            "status": item.status,
            "kind": item.kind,
            "overdue": bool(item.due_at and item.status != "done" and item.due_at < datetime.now(UTC)),
        }
        for item in tasks
    ]
    return data


@router.patch("/deals/{deal_id}")
async def patch_deal(
    deal_id: UUID,
    payload: DealPatch,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    deal = await session.scalar(
        select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == deal_id)
    )
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    data = payload.model_dump(exclude_unset=True)
    if "stage_code" in data and data["stage_code"] != deal.stage_code:
        session.add(
            DealStageEvent(deal_id=deal.id, from_code=deal.stage_code, to_code=data["stage_code"], actor_id=user.id)
        )
        await ingest_message(
            session,
            channel="system",
            external_message_id=f"stage:{deal.id}:{data['stage_code']}:{datetime.now(UTC).timestamp()}",
            direction="out",
            body=f"Этап: {deal.stage_code} → {data['stage_code']}",
            deal_id=deal.id,
            sender_name=user.full_name,
        )
    company_data = data.pop("company", None)
    contact_data = data.pop("contact", None)
    for key, value in data.items():
        if key == "amount" and value is not None:
            value = Decimal(str(value))
        if key == "pitch" and value is not None:
            value = Decimal(str(value))
        setattr(deal, key, value)
    if company_data:
        if deal.company is None:
            deal.company = Company(name=company_data.get("name") or deal.title)
            session.add(deal.company)
            await session.flush()
            deal.company_id = deal.company.id
        for key, value in company_data.items():
            if hasattr(deal.company, key):
                setattr(deal.company, key, value)
    if contact_data:
        if deal.contact is None:
            deal.contact = Contact(name=contact_data.get("name") or deal.title, company_id=deal.company_id)
            session.add(deal.contact)
            await session.flush()
            deal.contact_id = deal.contact.id
        for key, value in contact_data.items():
            if hasattr(deal.contact, key):
                setattr(deal.contact, key, value)
        if contact_data.get("phone"):
            deal.contact.normalized_phone = normalize_phone(contact_data["phone"])
    await session.commit()
    publish("deal", {"id": str(deal.id)})
    return await get_deal(deal_id, session)


@router.get("/deals/{deal_id}/feed")
async def deal_feed(deal_id: UUID, session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (
        await session.scalars(select(Message).where(Message.deal_id == deal_id).order_by(Message.occurred_at.asc()))
    ).all()
    return [
        {
            "id": str(item.id),
            "channel": item.channel,
            "direction": item.direction,
            "body": item.body,
            "sender_name": item.sender_name,
            "occurred_at": item.occurred_at.isoformat() if item.occurred_at else None,
            "is_read": item.is_read,
            "file_id": str(item.file_id) if item.file_id else None,
        }
        for item in rows
    ]


@router.post("/deals/{deal_id}/reply")
async def reply(
    deal_id: UUID,
    payload: ReplyIn,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    deal = await session.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    channel = payload.channel
    body = payload.body
    file_id = payload.file_id
    if payload.quote_id:
        quote = await session.get(Quote, payload.quote_id)
        if quote and quote.pdf_file_id:
            file_id = quote.pdf_file_id
            body = body or f"Коммерческое предложение {quote.filename}"
            await ingest_message(
                session,
                channel="system",
                external_message_id=f"quote-sent:{quote.id}:{datetime.now(UTC).timestamp()}",
                direction="out",
                body=f"Отправлено КП {quote.number}",
                deal_id=deal.id,
                sender_name=user.full_name,
            )
    if channel == "note":
        message, _ = await ingest_message(
            session,
            channel="note",
            external_message_id=f"note:{deal.id}:{datetime.now(UTC).timestamp()}",
            direction="out",
            body=body,
            deal_id=deal.id,
            sender_name=user.full_name,
            file_id=file_id,
        )
    elif channel in {"max", "telegram"}:
        from app.integrations.bridges import BridgeError, send_bridge_message

        chat_id = deal.max_chat_id if channel == "max" else deal.telegram_chat_id
        if not chat_id:
            raise HTTPException(422, "У сделки нет идентификатора чата")
        try:
            file_path = None
            if file_id:
                stored = await session.get(StoredFile, file_id)
                if stored is not None:
                    file_path = str(Path(get_settings().storage_dir) / stored.storage_key)
            result = await send_bridge_message(channel, chat_id, body, file_path=file_path)
            ext = str(result.get("message_id") or result.get("id") or datetime.now(UTC).timestamp())
        except BridgeError:
            ext = f"local:{channel}:{deal.id}:{datetime.now(UTC).timestamp()}"
        message, _ = await ingest_message(
            session,
            channel=channel,
            external_message_id=ext,
            direction="out",
            body=body,
            deal_id=deal.id,
            sender_name=user.full_name,
            file_id=file_id,
        )
    elif channel == "email":
        from app.integrations.mail import YandexMailbox, parse_raw_email
        from app.models import EmailMessage, EmailThread

        contact = await session.get(Contact, deal.contact_id) if deal.contact_id else None
        if contact is None or not contact.email:
            raise HTTPException(422, "У контакта нет email")
        mailbox = YandexMailbox()
        attachments: list[tuple[str, bytes, str]] = []
        if file_id:
            stored = await session.get(StoredFile, file_id)
            if stored is not None:
                attachments.append((stored.filename, get_storage().get(stored.storage_key), stored.content_type or "application/pdf"))
        raw = await asyncio.to_thread(
            mailbox.send_smtp,
            to_addr=contact.email,
            subject=f"Medialive: {deal.title}",
            body=body,
            attachments=attachments,
        )
        parsed = parse_raw_email(raw)
        thread = EmailThread(subject=parsed["subject"] or deal.title, deal_id=deal.id, contact_id=contact.id)
        session.add(thread)
        await session.flush()
        session.add(
            EmailMessage(
                thread_id=thread.id,
                deal_id=deal.id,
                message_id=parsed["message_id"] or f"local-{datetime.now(UTC).timestamp()}",
                direction="out",
                from_addr=parsed.get("sender_email"),
                to_addr=contact.email,
                subject=parsed.get("subject"),
                body_text=body,
                occurred_at=datetime.now(UTC),
                is_read=True,
            )
        )
        message, _ = await ingest_message(
            session,
            channel="email",
            external_message_id=parsed["message_id"] or f"email:{deal.id}:{datetime.now(UTC).timestamp()}",
            direction="out",
            body=body,
            deal_id=deal.id,
            sender_name=user.full_name,
            file_id=file_id,
        )
    else:
        raise HTTPException(422, "Неизвестный канал")
    await session.commit()
    return {"id": str(message.id), "channel": message.channel}


@router.get("/search")
async def search(q: str, session: AsyncSession = Depends(get_session)) -> dict:
    like = f"%{q}%"
    deals = (
        await session.scalars(
            select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.title.ilike(like)).limit(8)
        )
    ).all()
    contacts = (
        await session.scalars(
            select(Contact)
            .where(or_(Contact.name.ilike(like), Contact.phone.ilike(like), Contact.email.ilike(like)))
            .limit(8)
        )
    ).all()
    messages = (await session.scalars(select(Message).where(Message.body.ilike(like)).limit(8))).all()
    return {
        "deals": [deal_card(item) for item in deals],
        "contacts": [{"id": str(item.id), "name": item.name, "phone": item.phone, "email": item.email} for item in contacts],
        "messages": [
            {"id": str(item.id), "deal_id": str(item.deal_id) if item.deal_id else None, "body": item.body, "channel": item.channel}
            for item in messages
        ],
    }


@router.post("/followups/refresh")
async def followups(session: AsyncSession = Depends(get_session)) -> dict:
    created = await refresh_followups(session)
    await session.commit()
    return {"created": created}


@router.get("/tasks")
async def tasks(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(Task).order_by(Task.due_at.nulls_last()))).all()
    now = datetime.now(UTC)
    return [
        {
            "id": str(item.id),
            "deal_id": str(item.deal_id) if item.deal_id else None,
            "title": item.title,
            "due_at": item.due_at.isoformat() if item.due_at else None,
            "status": item.status,
            "overdue": bool(item.due_at and item.status != "done" and item.due_at < now),
        }
        for item in rows
    ]
