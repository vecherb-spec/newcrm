import httpx

from app.core.config import Settings


async def find_party(settings: Settings, inn: str) -> dict | None:
    if not settings.dadata_api_key:
        return None
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party",
            headers={
                "Authorization": f"Token {settings.dadata_api_key.get_secret_value()}",
                "Content-Type": "application/json",
            },
            json={"query": inn},
        )
        response.raise_for_status()
        suggestions = response.json().get("suggestions") or []
    if not suggestions:
        return None
    data = suggestions[0].get("data") or {}
    name = (data.get("name") or {}).get("short_with_opf") or suggestions[0].get("value")
    address = (data.get("address") or {}).get("value")
    return {
        "name": name,
        "inn": data.get("inn") or inn,
        "kpp": data.get("kpp"),
        "ogrn": data.get("ogrn"),
        "address": address,
    }
