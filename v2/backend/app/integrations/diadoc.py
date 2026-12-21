from app.core.config import get_settings


class DiadocClient:
    """Start with status tracking and packet export. API client is the extension point."""

    def configured(self) -> bool:
        return bool(get_settings().diadoc_token)

    async def list_statuses(self) -> list[dict]:
        return []
