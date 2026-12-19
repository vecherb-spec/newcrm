from __future__ import annotations

import re

CLASSES = (
    ("company_card", ("реквизит", "карточк", "инн", "кпп", "огрн")),
    ("quote", ("кп", "коммерческ", "предложен")),
    ("contract", ("договор",)),
    ("invoice", ("счет", "счёт")),
    ("upd", ("упд",)),
    ("drawing", ("чертеж", "чертёж", "каркас")),
    ("photo", ("фото", "jpg", "jpeg", "png", "монтаж")),
    ("config", ("rcfg", "конфиг", "config")),
    ("firmware", ("прошив", "firmware", ".bin", ".hex")),
)


def classify_attachment(filename: str, text: str | None = None) -> str:
    haystack = f"{filename} {text or ''}".casefold()
    for code, needles in CLASSES:
        if any(needle in haystack for needle in needles):
            return code
    return "other"


def parse_requisites(text: str) -> dict[str, str]:
    patterns = {
        "inn": r"ИНН[:\s]*([0-9]{10,12})",
        "kpp": r"КПП[:\s]*([0-9]{9})",
        "ogrn": r"ОГРН[:\s]*([0-9]{13,15})",
        "bank_account": r"(?:р/?с|расч[её]тный сч[её]т)[:\s]*([0-9]{20})",
        "bank_bik": r"БИК[:\s]*([0-9]{9})",
        "bank_corr_account": r"(?:к/?с|корр)[:\s]*([0-9]{20})",
    }
    found: dict[str, str] = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            found[key] = match.group(1)
    name = re.search(r"(?:ООО|АО|ИП)\s+[«\"]?([^»\"\n]+)", text)
    if name:
        found["name"] = name.group(0).strip()
    return found
