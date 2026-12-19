from __future__ import annotations

import email
import imaplib
import smtplib
from datetime import UTC, datetime
from email.header import decode_header
from email.message import EmailMessage, Message
from email.utils import make_msgid, parseaddr, parsedate_to_datetime
from typing import Any

from app.core.config import get_settings


def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    parts: list[str] = []
    for chunk, encoding in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(encoding or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def parse_raw_email(raw_bytes: bytes) -> dict[str, Any]:
    message = email.message_from_bytes(raw_bytes)
    sender_name, sender_email = parseaddr(decode_mime_header(message.get("From")))
    occurred = None
    if message.get("Date"):
        try:
            occurred = parsedate_to_datetime(message.get("Date"))
            if occurred.tzinfo is None:
                occurred = occurred.replace(tzinfo=UTC)
        except (TypeError, ValueError):
            occurred = None
    body, attachments = _body_and_attachments(message)
    return {
        "message_id": (message.get("Message-ID") or "").strip() or None,
        "in_reply_to": (message.get("In-Reply-To") or "").strip() or None,
        "references": (message.get("References") or "").strip() or None,
        "sender_name": sender_name or sender_email,
        "sender_email": sender_email.casefold() if sender_email else None,
        "to_addr": decode_mime_header(message.get("To")),
        "subject": decode_mime_header(message.get("Subject")),
        "body": body,
        "occurred_at": occurred,
        "attachments": attachments,
        "raw_headers": {
            "from": message.get("From"),
            "to": message.get("To"),
            "subject": message.get("Subject"),
        },
    }


def _body_and_attachments(message: Message) -> tuple[str | None, list[dict[str, Any]]]:
    attachments: list[dict[str, Any]] = []
    if message.is_multipart():
        texts: list[str] = []
        for part in message.walk():
            filename = part.get_filename()
            if filename:
                payload = part.get_payload(decode=True) or b""
                attachments.append(
                    {
                        "filename": decode_mime_header(filename),
                        "content_type": part.get_content_type(),
                        "data": payload,
                    }
                )
                continue
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    texts.append(payload.decode(charset, errors="replace"))
        return ("\n".join(texts).strip() or None), attachments
    payload = message.get_payload(decode=True)
    if payload is None:
        return None, attachments
    charset = message.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace").strip() or None, attachments


def thread_key(parsed: dict[str, Any]) -> str:
    refs = (parsed.get("references") or "").split()
    if refs:
        return refs[0].strip()
    if parsed.get("in_reply_to"):
        return str(parsed["in_reply_to"]).strip()
    return str(parsed.get("message_id") or "")


class YandexMailbox:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _password(self) -> str:
        if not self.settings.yandex_app_password:
            raise RuntimeError("YANDEX_APP_PASSWORD не задан")
        return self.settings.yandex_app_password.get_secret_value()

    def connect(self) -> imaplib.IMAP4_SSL:
        client = imaplib.IMAP4_SSL(self.settings.yandex_imap_host, self.settings.yandex_imap_port, timeout=20)
        client.login(self.settings.yandex_imap_user, self._password())
        return client

    def folder_status(self, client: imaplib.IMAP4_SSL, folder: str) -> tuple[int | None, int | None]:
        typ, data = client.status(folder, "(UIDVALIDITY UIDNEXT)")
        if typ != "OK" or not data or not data[0]:
            return None, None
        text = data[0].decode() if isinstance(data[0], bytes) else str(data[0])
        uidvalidity = uidnext = None
        if "UIDVALIDITY" in text:
            uidvalidity = int(text.split("UIDVALIDITY")[1].split()[0].strip("()"))
        if "UIDNEXT" in text:
            uidnext = int(text.split("UIDNEXT")[1].split()[0].strip("()"))
        return uidvalidity, uidnext

    def fetch_since(self, folder: str, last_uid: int, limit: int = 30) -> list[tuple[int, bytes]]:
        client = self.connect()
        try:
            client.select(folder, readonly=True)
            start = max(last_uid + 1, 1)
            typ, data = client.uid("search", None, f"UID {start}:*")
            if typ != "OK" or not data or not data[0]:
                return []
            uids = [int(raw_uid) for raw_uid in data[0].split() if int(raw_uid) > last_uid]
            if last_uid <= 0 and len(uids) > limit:
                uids = uids[-limit:]
            else:
                uids = uids[:limit]
            found: list[tuple[int, bytes]] = []
            for uid in uids:
                typ, fetched = client.uid("fetch", str(uid), "(RFC822)")
                if typ != "OK" or not fetched:
                    continue
                for item in fetched:
                    if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                        found.append((uid, item[1]))
            return found
        finally:
            try:
                client.logout()
            except Exception:
                pass

    def sent_folder(self, client: imaplib.IMAP4_SSL) -> str:
        typ, data = client.list()
        names: list[str] = []
        if typ == "OK":
            for row in data or []:
                text = row.decode() if isinstance(row, bytes) else str(row)
                names.append(text)
                if "\\Sent" in text:
                    return text.rsplit(" ", 1)[-1].strip('"')
        for candidate in ("Sent", "Отправленные", "INBOX.Sent"):
            if any(candidate in name for name in names) or not names:
                return candidate
        return "Sent"

    def append_sent(self, raw_bytes: bytes) -> None:
        client = self.connect()
        try:
            folder = self.sent_folder(client)
            client.append(folder, "\\Seen", imaplib.Time2Internaldate(datetime.now(UTC)), raw_bytes)
        finally:
            try:
                client.logout()
            except Exception:
                pass

    def send_smtp(
        self,
        *,
        to_addr: str,
        subject: str,
        body: str,
        in_reply_to: str | None = None,
        attachments: list[tuple[str, bytes, str]] | None = None,
    ) -> bytes:
        message = EmailMessage()
        message["From"] = self.settings.yandex_imap_user
        message["To"] = to_addr
        message["Subject"] = subject
        message["Message-ID"] = make_msgid(domain="medialive.ru")
        if in_reply_to:
            message["In-Reply-To"] = in_reply_to
            message["References"] = in_reply_to
        message.set_content(body)
        for filename, data, content_type in attachments or []:
            maintype, _, subtype = (content_type or "application/octet-stream").partition("/")
            message.add_attachment(
                data,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=filename,
            )
        raw = message.as_bytes()
        with smtplib.SMTP_SSL(self.settings.yandex_smtp_host, self.settings.yandex_smtp_port, timeout=30) as smtp:
            smtp.login(self.settings.yandex_imap_user, self._password())
            smtp.send_message(message)
        self.append_sent(raw)
        return raw
