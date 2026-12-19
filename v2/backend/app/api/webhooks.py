
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.integrations.bridges import verify_bridge_token
from app.integrations.marquiz import parse_marquiz
from app.models import Contact, Deal
from app.phones import normalize_phone
from app.services.messages import find_deal_by_phone, ingest_message

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


def _require_bridge(token: str | None) -> None:
    if not verify_bridge_token(token):
        raise HTTPException(401, "Неверный X-Bridge-Token")


async def _ensure_deal_for_chat(
    session: AsyncSession,
    *,
    channel: str,
    chat_id: str,
    phone: str | None,
    name: str | None,
    username: str | None,
) -> Deal:
    field = Deal.max_chat_id if channel == "max" else Deal.telegram_chat_id
    deal = await session.scalar(select(Deal).where(field == chat_id))
    if deal:
        return deal
    deal = await find_deal_by_phone(session, phone)
    if deal:
        if channel == "max":
            deal.max_chat_id = chat_id
        else:
            deal.telegram_chat_id = chat_id
        return deal
    contact = None
    normalized = normalize_phone(phone)
    if normalized:
        contact = await session.scalar(select(Contact).where(Contact.normalized_phone == normalized))
    if contact is None:
        contact = Contact(
            name=name or username or f"{channel} {chat_id}",
            phone=phone,
            normalized_phone=normalized,
            telegram=username if channel == "telegram" else None,
            max_id=chat_id if channel == "max" else None,
        )
        session.add(contact)
        await session.flush()
    deal = Deal(
        title=contact.name,
        stage_code="NEW_LEAD",
        source=channel,
        kind="lead",
        lead_status="new",
        contact_id=contact.id,
        max_chat_id=chat_id if channel == "max" else None,
        telegram_chat_id=chat_id if channel == "telegram" else None,
        construction="monolith",
        env="indoor",
        placement="wall",
    )
    session.add(deal)
    await session.flush()
    return deal


@router.post("/max")
async def max_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
    x_bridge_token: str | None = Header(default=None),
) -> dict:
    _require_bridge(x_bridge_token)
    payload = await request.json()
    events = payload if isinstance(payload, list) else payload.get("events") or [payload]
    accepted = 0
    for event in events:
        if not isinstance(event, dict):
            continue
        chat_id = str(event.get("chat_id") or event.get("chatId") or "")
        message_id = str(event.get("message_id") or event.get("id") or "")
        if not chat_id or not message_id:
            continue
        outgoing = bool(event.get("out") or event.get("outgoing"))
        deal = await _ensure_deal_for_chat(
            session,
            channel="max",
            chat_id=chat_id,
            phone=event.get("phone"),
            name=event.get("name") or event.get("sender_name"),
            username=event.get("username"),
        )
        _, created = await ingest_message(
            session,
            channel="max",
            external_message_id=message_id,
            direction="out" if outgoing else "in",
            body=event.get("text") or event.get("body"),
            deal_id=deal.id,
            sender_name=event.get("sender_name") or event.get("name"),
            extra=event,
        )
        accepted += int(created)
    await session.commit()
    return {"accepted": accepted}


@router.post("/telegram")
async def telegram_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
    x_bridge_token: str | None = Header(default=None),
) -> dict:
    _require_bridge(x_bridge_token)
    payload = await request.json()
    settings = get_settings()
    events = payload if isinstance(payload, list) else payload.get("events") or [payload]
    accepted = 0
    created_deals = 0
    for event in events:
        if not isinstance(event, dict):
            continue
        chat_id = str(event.get("chat_id") or event.get("chatId") or "")
        message_id = str(event.get("message_id") or event.get("id") or "")
        text = event.get("text") or event.get("body") or ""
        if chat_id == str(settings.marquiz_chat_id) or str(event.get("from_username") or "").casefold() == "marquizbot":
            parsed = parse_marquiz(text)
            existing = await find_deal_by_phone(session, parsed.phone)
            if existing is None:
                contact = None
                if parsed.phone:
                    contact = await session.scalar(select(Contact).where(Contact.normalized_phone == parsed.phone))
                if contact is None:
                    contact = Contact(
                        name=parsed.name or "Заявка Marquiz",
                        phone=parsed.phone,
                        normalized_phone=parsed.phone,
                        email=parsed.email,
                    )
                    session.add(contact)
                    await session.flush()
                company = None
                deal = Deal(
                    title=parsed.name or "Заявка LED",
                    stage_code="NEW_LEAD",
                    source="marquiz",
                    kind="lead",
                    lead_status="new",
                    contact_id=contact.id,
                    company_id=company.id if company else None,
                    width_mm=parsed.width_mm,
                    height_mm=parsed.height_mm,
                    construction="monolith",
                    env="indoor",
                    placement="wall",
                )
                session.add(deal)
                await session.flush()
                from app.services.notify import notify

                await notify(session, kind="new_lead", title="Новый лид", body=deal.title, deal_id=deal.id)
                created_deals += 1
                existing = deal
            if message_id:
                _, created = await ingest_message(
                    session,
                    channel="telegram",
                    external_message_id=f"marquiz:{message_id}",
                    direction="in",
                    body=text,
                    deal_id=existing.id,
                    sender_name="MarquizBot",
                    extra=event,
                )
                accepted += int(created)
            continue
        if not chat_id or not message_id:
            continue
        outgoing = bool(event.get("out") or event.get("outgoing"))
        deal = await _ensure_deal_for_chat(
            session,
            channel="telegram",
            chat_id=chat_id,
            phone=event.get("phone"),
            name=event.get("name") or event.get("sender_name"),
            username=event.get("username"),
        )
        _, created = await ingest_message(
            session,
            channel="telegram",
            external_message_id=message_id,
            direction="out" if outgoing else "in",
            body=text,
            deal_id=deal.id,
            sender_name=event.get("sender_name") or event.get("name"),
            extra=event,
        )
        accepted += int(created)
    await session.commit()
    return {"accepted": accepted, "created_deals": created_deals}


@router.post("/tbank")
async def tbank_webhook(request: Request, session: AsyncSession = Depends(get_session)) -> dict:
    payload = await request.json()
    return {"ok": True, "received": bool(payload)}
