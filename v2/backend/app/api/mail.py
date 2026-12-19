import asyncio
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.db import get_session
from app.integrations.mail import YandexMailbox, parse_raw_email, thread_key
from app.models import Contact, Deal, EmailMessage, EmailThread, MailboxState, StoredFile
from app.services.messages import ingest_message
from app.storage import deal_key, get_storage

router = APIRouter(prefix="/api/mail", tags=["mail"], dependencies=[Depends(current_user)])
_sync_lock = asyncio.Lock()
SYNC_LIMIT = 30


class BindIn(BaseModel):
    deal_id: UUID


@router.get("/threads")
async def threads(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(EmailThread).order_by(EmailThread.last_message_at.desc().nulls_last()))).all()
    return [
        {
            "id": str(item.id),
            "subject": item.subject,
            "deal_id": str(item.deal_id) if item.deal_id else None,
            "unread_count": item.unread_count,
            "last_message_at": item.last_message_at.isoformat() if item.last_message_at else None,
            "participants": item.participants,
        }
        for item in rows
    ]


@router.get("/threads/{thread_id}")
async def thread_detail(thread_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    thread = await session.get(EmailThread, thread_id)
    if thread is None:
        raise HTTPException(404, "Цепочка не найдена")
    messages = (
        await session.scalars(
            select(EmailMessage).where(EmailMessage.thread_id == thread.id).order_by(EmailMessage.occurred_at)
        )
    ).all()
    thread.unread_count = 0
    for item in messages:
        item.is_read = True
    await session.commit()
    return {
        "id": str(thread.id),
        "subject": thread.subject,
        "deal_id": str(thread.deal_id) if thread.deal_id else None,
        "messages": [
            {
                "id": str(item.id),
                "direction": item.direction,
                "from_addr": item.from_addr,
                "subject": item.subject,
                "body_text": item.body_text,
                "occurred_at": item.occurred_at.isoformat() if item.occurred_at else None,
            }
            for item in messages
        ],
    }


@router.post("/threads/{thread_id}/bind")
async def bind_thread(thread_id: UUID, payload: BindIn, session: AsyncSession = Depends(get_session)) -> dict:
    thread = await session.get(EmailThread, thread_id)
    deal = await session.get(Deal, payload.deal_id)
    if thread is None or deal is None:
        raise HTTPException(404, "Цепочка или сделка не найдены")
    thread.deal_id = deal.id
    messages = (await session.scalars(select(EmailMessage).where(EmailMessage.thread_id == thread.id))).all()
    for item in messages:
        item.deal_id = deal.id
        await ingest_message(
            session,
            channel="email",
            external_message_id=item.message_id,
            direction=item.direction,
            body=item.body_text,
            deal_id=deal.id,
            sender_name=item.from_addr,
            occurred_at=item.occurred_at,
        )
    await session.commit()
    return {"ok": True}


def _mailbox_status() -> tuple[int | None, int | None]:
    mailbox = YandexMailbox()
    client = mailbox.connect()
    try:
        return mailbox.folder_status(client, "INBOX")
    finally:
        try:
            client.logout()
        except Exception:
            pass


@router.post("/sync")
async def sync_mail(session: AsyncSession = Depends(get_session)) -> dict:
    settings = get_settings()
    if not settings.yandex_app_password:
        return {"synced": 0, "detail": "Почта не настроена"}
    if _sync_lock.locked():
        raise HTTPException(409, "Синхронизация почты уже выполняется")
    async with _sync_lock:
        try:
            uidvalidity, uidnext = await asyncio.to_thread(_mailbox_status)
            state = await session.get(MailboxState, "INBOX")
            if state is None:
                state = MailboxState(folder="INBOX", uidvalidity=uidvalidity, uidnext=uidnext, last_uid=0)
                session.add(state)
                await session.flush()
            if state.uidvalidity and uidvalidity and state.uidvalidity != uidvalidity:
                state.last_uid = 0
                state.uidvalidity = uidvalidity
            mailbox = YandexMailbox()
            fetched = await asyncio.to_thread(mailbox.fetch_since, "INBOX", state.last_uid, SYNC_LIMIT)
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(502, f"Почта недоступна: {error}") from error
        imported = 0
        for uid, raw in fetched:
            parsed = parse_raw_email(raw)
            message_id = parsed.get("message_id") or f"uid:{uid}"
            exists = await session.scalar(select(EmailMessage).where(EmailMessage.message_id == message_id))
            state.last_uid = max(state.last_uid, uid)
            if exists:
                continue
            key = thread_key(parsed)
            thread = None
            if parsed.get("in_reply_to"):
                parent = await session.scalar(select(EmailMessage).where(EmailMessage.message_id == parsed["in_reply_to"]))
                if parent:
                    thread = await session.get(EmailThread, parent.thread_id)
            if thread is None and key:
                parent = await session.scalar(select(EmailMessage).where(EmailMessage.message_id == key))
                if parent:
                    thread = await session.get(EmailThread, parent.thread_id)
            contact = None
            deal = None
            if parsed.get("sender_email"):
                contact = await session.scalar(select(Contact).where(Contact.email == parsed["sender_email"]))
                if contact:
                    deal = await session.scalar(select(Deal).where(Deal.contact_id == contact.id).order_by(Deal.updated_at.desc()))
            if thread is None:
                thread = EmailThread(
                    subject=parsed.get("subject") or "",
                    deal_id=deal.id if deal else None,
                    contact_id=contact.id if contact else None,
                    participants=parsed.get("sender_email"),
                )
                session.add(thread)
                await session.flush()
            thread.last_message_at = parsed.get("occurred_at") or datetime.now(UTC)
            thread.unread_count += 1
            session.add(
                EmailMessage(
                    thread_id=thread.id,
                    deal_id=thread.deal_id,
                    message_id=message_id,
                    in_reply_to=parsed.get("in_reply_to"),
                    references=parsed.get("references"),
                    imap_uid=uid,
                    folder="INBOX",
                    direction="in",
                    from_addr=parsed.get("sender_email"),
                    to_addr=parsed.get("to_addr"),
                    subject=parsed.get("subject"),
                    body_text=parsed.get("body"),
                    occurred_at=parsed.get("occurred_at"),
                    raw_headers=parsed.get("raw_headers") or {},
                )
            )
            if thread.deal_id:
                await ingest_message(
                    session,
                    channel="email",
                    external_message_id=message_id,
                    direction="in",
                    body=parsed.get("body"),
                    deal_id=thread.deal_id,
                    sender_name=parsed.get("sender_name"),
                    occurred_at=parsed.get("occurred_at"),
                )
                for attachment in parsed.get("attachments") or []:
                    stored = get_storage().put(
                        deal_key(str(thread.deal_id), attachment["filename"]),
                        attachment.get("data") or b"",
                        attachment.get("content_type"),
                    )
                    session.add(
                        StoredFile(
                            deal_id=thread.deal_id,
                            storage_key=stored.key,
                            filename=attachment["filename"],
                            content_type=attachment.get("content_type"),
                            size=stored.size,
                            sha256=stored.sha256,
                            kind="email",
                        )
                    )
            imported += 1
        if fetched and state.last_uid == 0:
            state.last_uid = max(uid for uid, _raw in fetched)
        elif not fetched and uidnext:
            state.last_uid = max(state.last_uid, uidnext - 1)
        state.uidnext = uidnext
        await session.commit()
        return {"synced": imported, "last_uid": state.last_uid, "limit": SYNC_LIMIT}
