from __future__ import annotations

import httpx

from app.core.config import get_settings


class BridgeError(RuntimeError):
    pass


def _headers() -> dict[str, str]:
    settings = get_settings()
    token = settings.bridge_token.get_secret_value() if settings.bridge_token else ""
    return {"X-Bridge-Token": token, "Content-Type": "application/json"}


async def send_bridge_message(kind: str, chat_id: str, text: str, file_path: str | None = None) -> dict:
    settings = get_settings()
    base = settings.max_bridge_url if kind == "max" else settings.tg_bridge_url
    payload: dict[str, object] = {"chat_id": chat_id, "text": text}
    if file_path:
        payload["file_path"] = file_path
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(f"{base.rstrip('/')}/send", headers=_headers(), json=payload)
        if response.status_code >= 400:
            raise BridgeError(f"{kind}-bridge ответил {response.status_code}: {response.text[:300]}")
        data = response.json() if response.content else {}
        return data if isinstance(data, dict) else {"raw": data}


def verify_bridge_token(header_value: str | None) -> bool:
    settings = get_settings()
    expected = settings.bridge_token.get_secret_value() if settings.bridge_token else ""
    if not expected:
        return settings.environment != "production"
    return bool(header_value) and header_value == expected
