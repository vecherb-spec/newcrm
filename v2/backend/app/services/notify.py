from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Notification


async def notify(
    session: AsyncSession,
    *,
    kind: str,
    title: str,
    body: str | None = None,
    deal_id: UUID | None = None,
) -> Notification:
    row = Notification(kind=kind, title=title, body=body, deal_id=deal_id, is_read=False, telegram_sent=False)
    session.add(row)
    await session.flush()
    settings = get_settings()
    chat_id = settings.assistant_telegram_chat_id
    if chat_id:
        try:
            from app.integrations.bridges import send_bridge_message

            await send_bridge_message("telegram", chat_id, f"{title}\n{body or ''}".strip())
            row.telegram_sent = True
        except Exception:
            row.telegram_sent = False
    return row
