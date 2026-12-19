from __future__ import annotations

import re
from dataclasses import dataclass

from app.phones import normalize_phone

PHONE_FIND = re.compile(r"(\+?\d[\d\-\s()]{8,}\d)")
EMAIL_FIND = re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I)
SIZE_FIND = re.compile(r"(\d{3,5})\s*[xх×]\s*(\d{3,5})", re.I)


@dataclass
class MarquizLead:
    name: str | None
    phone: str | None
    email: str | None
    city: str | None
    width_mm: int | None
    height_mm: int | None
    raw: str


def parse_marquiz(text: str) -> MarquizLead:
    raw = text or ""
    phone_match = PHONE_FIND.search(raw)
    email_match = EMAIL_FIND.search(raw)
    size_match = SIZE_FIND.search(raw)
    name = _labeled(raw, ("имя", "фио", "как вас зовут", "name"))
    city = _labeled(raw, ("город", "city"))
    if not name:
        for line in raw.splitlines():
            clean = line.strip()
            if clean and not PHONE_FIND.search(clean) and "заявк" not in clean.casefold():
                name = clean[:160]
                break
    width = height = None
    if size_match:
        width, height = int(size_match.group(1)), int(size_match.group(2))
        if width < 100:
            width *= 10
        if height < 100:
            height *= 10
    return MarquizLead(
        name=name,
        phone=normalize_phone(phone_match.group(1) if phone_match else None),
        email=email_match.group(0).casefold() if email_match else None,
        city=city,
        width_mm=width,
        height_mm=height,
        raw=raw,
    )


def _labeled(text: str, labels: tuple[str, ...]) -> str | None:
    for line in text.splitlines():
        lowered = line.casefold()
        for label in labels:
            if label in lowered and ":" in line:
                value = line.split(":", 1)[1].strip()
                if value:
                    return value[:160]
    return None
