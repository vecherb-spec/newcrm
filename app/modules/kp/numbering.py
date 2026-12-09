from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.crm.models import Lead
from app.modules.kp.models import NumberCounter


async def allocate_application_number(session: AsyncSession) -> int:
    row = await session.scalar(
        select(NumberCounter).where(NumberCounter.name == "application").with_for_update()
    )
    if row is None:
        current = await session.scalar(select(func.max(Lead.application_number))) or 0
        row = NumberCounter(name="application", last_value=int(current))
        session.add(row)
        await session.flush()
    row.last_value += 1
    return row.last_value


def quote_number(application_number: int, issued: date | None = None) -> str:
    day = issued or date.today()
    return f"{day.year}-{day.month:02d}-{application_number:03d}"
