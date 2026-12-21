from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.db import session_factory
from app.services.messages import refresh_followups


async def followup_job(_ctx) -> int:
    async with session_factory() as session:
        created = await refresh_followups(session)
        await session.commit()
        return created


class WorkerSettings:
    functions = [followup_job]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    cron_jobs = []
