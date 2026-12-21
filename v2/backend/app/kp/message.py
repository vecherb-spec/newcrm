"""Cover letter for a commercial offer. Client-facing text never includes price, city or viewing distance."""

from __future__ import annotations

import re

GREETINGS = ("здравствуйте", "добрый день", "добрый вечер", "доброе утро", "привет")
DISTANCE_RE = re.compile(
    r"(расстояни\w*\s+просмотра|читает\w*\s+с\s+\d|при вашей дистанции|оптимальн\w+\s+расстояни)",
    re.IGNORECASE,
)
PRICE_RE = re.compile(r"(\d[\d\s\u00a0]*\s*(₽|руб\.?)|\bцена\b|\bстоимост\w*)", re.IGNORECASE)
CONVENIENT_RE = re.compile(r"удобн\w*", re.IGNORECASE)
BRAND_RE = re.compile(r"media\s*live|медиалайв|медиа\s*лайв", re.IGNORECASE)


def _kind_phrase(placement: str, env: str) -> str:
    if placement == "window":
        return "экран в окно"
    if placement == "facade":
        return "фасадный экран"
    if placement == "rental":
        return "экран в прокат"
    if placement == "freestanding":
        return "отдельностоящий экран"
    if env == "outdoor":
        return "уличный экран"
    return "интерьерный экран"


def build_cover_text(
    *,
    client_name: str | None,
    manager_name: str,
    width_mm: int,
    height_mm: int,
    pitch: float,
    placement: str,
    env: str,
    includes_frame: bool,
    includes_installation: bool,
    installation_name: str,
    includes_delivery: bool,
    recent_chat: bool,
    module_phrase: str = "Модули и конструкция подобраны под размер.",
) -> str:
    pitch_text = f"{pitch:g}".replace(".", ",")
    included = []
    if includes_frame:
        included.append("каркас")
    if includes_installation and installation_name:
        included.append(installation_name.lower())
    if includes_delivery:
        included.append("доставка")
    included_text = ""
    if included:
        included_text = " В расчёт включены " + ", ".join(included) + "."
    body = (
        f"Подготовил КП: экран {width_mm}×{height_mm} мм, шаг P{pitch_text}. "
        f"{module_phrase}{included_text}\n\n"
        "КП во вложении. Если будут вопросы, созвонимся и обсудим детали."
    )
    if not recent_chat:
        who = (client_name or "").split()[0] if client_name else ""
        hello = f"{who}, добрый день! " if who else "Добрый день! "
        body = (
            f"{hello}Это {manager_name}, компания Medialive, "
            f"вы оставляли заявку на {_kind_phrase(placement, env)}.\n\n{body}"
        )
    return sanitize_client_text(body)


def sanitize_client_text(text: str, *, cities: list[str] | None = None) -> str:
    cleaned = BRAND_RE.sub("Medialive", text)
    cleaned = DISTANCE_RE.sub("", cleaned)
    cleaned = PRICE_RE.sub("", cleaned)
    cleaned = CONVENIENT_RE.sub("", cleaned)
    for city in cities or []:
        if city:
            cleaned = re.sub(re.escape(city), "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r" +([,.;])", r"\1", cleaned)
    return cleaned.strip()


def looks_like_recent_chat(messages: list[str], *, incoming_exists: bool) -> bool:
    return incoming_exists or any(message.strip() for message in messages)
