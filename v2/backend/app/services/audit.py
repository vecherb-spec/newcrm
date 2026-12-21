from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, User


async def write_audit(
    session: AsyncSession,
    *,
    entity: str,
    entity_id: UUID | str,
    action: str,
    detail: str | None = None,
    user: User | None = None,
) -> None:
    session.add(
        AuditLog(
            actor_id=user.id if user else None,
            actor_name=user.full_name if user else "система",
            entity=entity,
            entity_id=str(entity_id),
            action=action,
            detail=detail,
        )
    )
    await session.flush()
