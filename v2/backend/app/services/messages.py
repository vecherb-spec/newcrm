from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.events import publish
from app.models import Contact, Deal, Message, Task
from app.phones import normalize_phone


async def ingest_message(
    session: AsyncSession,
    *,
    channel: str,
    external_message_id: str,
    direction: str,
    body: str | None,
    deal_id: UUID | None = None,
    sender_name: str | None = None,
    occurred_at: datetime | None = None,
    is_read: bool = False,
    extra: dict | None = None,
    file_id: UUID | None = None,
) -> tuple[Message, bool]:
    existing = await session.scalar(
        select(Message).where(
            Message.channel == channel,
            Message.external_message_id == external_message_id,
        )
    )
    if existing:
        return existing, False
    message = Message(
        deal_id=deal_id,
        channel=channel,
        external_message_id=external_message_id,
        direction=direction,
        body=body,
        sender_name=sender_name,
        occurred_at=occurred_at or datetime.now(UTC),
        is_read=is_read,
        extra=extra or {},
        file_id=file_id,
    )
    session.add(message)
    if deal_id:
        deal = await session.get(Deal, deal_id)
        if deal:
            if direction == "in":
                deal.last_inbound_at = message.occurred_at
            else:
                deal.last_outbound_at = message.occurred_at
                if is_read:
                    deal.last_outbound_read_at = message.occurred_at
    await session.flush()
    publish(
        "message",
        {
            "id": str(message.id),
            "deal_id": str(deal_id) if deal_id else None,
            "channel": channel,
            "direction": direction,
        },
    )
    return message, True


async def find_deal_by_phone(session: AsyncSession, phone: str | None) -> Deal | None:
    normalized = normalize_phone(phone)
    if not normalized:
        return None
    contact = await session.scalar(select(Contact).where(Contact.normalized_phone == normalized))
    if contact is None:
        return None
    return await session.scalar(
        select(Deal).where(Deal.contact_id == contact.id).order_by(Deal.updated_at.desc())
    )


async def refresh_followups(session: AsyncSession, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    created = 0
    deals = (await session.scalars(select(Deal).where(Deal.stage_code.notin_(["CLOSED_WON", "CLOSED_LOST"])))).all()
    for deal in deals:
        reason = None
        due = None
        key = None
        if deal.last_outbound_at and deal.last_outbound_read_at:
            if (not deal.last_inbound_at or deal.last_inbound_at < deal.last_outbound_at) and (
                now - deal.last_outbound_read_at >= timedelta(days=3)
            ):
                reason = "read_3d"
                due = deal.last_outbound_read_at + timedelta(days=3)
                key = f"followup:{deal.id}:read:{deal.last_outbound_read_at.date().isoformat()}"
        elif deal.last_outbound_at and not deal.last_outbound_read_at:
            if (not deal.last_inbound_at or deal.last_inbound_at < deal.last_outbound_at) and (
                now - deal.last_outbound_at >= timedelta(days=7)
            ):
                reason = "unread_7d"
                due = deal.last_outbound_at + timedelta(days=7)
                key = f"followup:{deal.id}:unread:{deal.last_outbound_at.date().isoformat()}"
        deal.followup_needed = bool(reason)
        deal.followup_reason = reason
        if key:
            exists = await session.scalar(select(Task).where(Task.auto_key == key))
            if exists is None:
                session.add(
                    Task(
                        deal_id=deal.id,
                        title="Дожим: нет ответа клиента",
                        due_at=due,
                        kind="followup",
                        auto_key=key,
                    )
                )
                created += 1
    await session.flush()
    return created
