"""Radist file upload. The filename is raw UTF-8 in filename="…", without filename*."""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.config import Settings


def multipart_file(filename: str, content: bytes, content_type: str = "application/pdf") -> tuple[bytes, str]:
    safe = filename.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "")
    boundary = "medialiveRadistBoundary7k"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{safe}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode()
    body = head + content + f"\r\n--{boundary}--\r\n".encode()
    if b"filename*" in body:
        raise RuntimeError("Radist upload must not use filename*")
    return body, f"multipart/form-data; boundary={boundary}"


def confirmed_file_name(payload: dict[str, Any]) -> str | None:
    file_obj = payload.get("file") if isinstance(payload.get("file"), dict) else {}
    return file_obj.get("name") or payload.get("name") or payload.get("file_name")


async def upload_and_send(
    settings: Settings,
    *,
    chat_id: str,
    connection_id: int,
    filename: str,
    pdf: bytes,
    text: str,
) -> dict[str, Any]:
    if not settings.radist_api_key:
        raise RuntimeError("RADIST_API_KEY не задан")
    key = settings.radist_api_key.get_secret_value()
    base = f"https://api.radist.online/v2/companies/{settings.radist_company_id}/messaging"
    body, content_type = multipart_file(filename, pdf)
    headers = {"X-Api-Key": key, "Content-Type": content_type}
    async with httpx.AsyncClient(timeout=40) as client:
        uploaded = await client.post(f"{base}/files/", headers=headers, content=body)
        uploaded.raise_for_status()
        file_payload = uploaded.json()
        confirmed = confirmed_file_name(file_payload)
        if confirmed != filename:
            raise RuntimeError(f"Radist сохранил файл как {confirmed!r}, ожидалось {filename!r}")
        message = {
            "connection_id": connection_id,
            "chat_id": int(chat_id) if str(chat_id).isdigit() else chat_id,
            "message_type": "file",
            "file": {
                "name": filename,
                "caption": text,
                "file_id": file_payload.get("id") or file_payload.get("file_id") or (file_payload.get("file") or {}).get("id"),
            },
        }
        sent = await client.post(
            f"{base}/messages/",
            headers={"X-Api-Key": key, "Content-Type": "application/json"},
            content=json.dumps(message, ensure_ascii=False).encode(),
        )
        sent.raise_for_status()
        data = sent.json()
    data["file_name_confirmed"] = confirmed
    return data
