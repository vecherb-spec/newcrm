from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings

KEYWORDS = ("led", "светодиод", "экран", "медиафасад", "видеоэкран")


class BidzaarClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    def configured(self) -> bool:
        return bool(self.settings.bidzaar_token)

    async def search(self, query: str = "LED экран") -> list[dict[str, Any]]:
        if not self.configured():
            raise RuntimeError("Bidzaar не настроен")
        token = self.settings.bidzaar_token.get_secret_value() if self.settings.bidzaar_token else ""
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.settings.bidzaar_base_url.rstrip('/')}/v1/tenders",
                headers={"Authorization": f"Bearer {token}"},
                params={"q": query},
            )
            response.raise_for_status()
            payload = response.json()
        rows = payload.get("items") or payload.get("tenders") or payload
        return rows if isinstance(rows, list) else []


def is_led_tender(item: dict[str, Any]) -> bool:
    blob = " ".join(str(item.get(key) or "") for key in ("title", "name", "description")).casefold()
    return any(word in blob for word in KEYWORDS)
