from __future__ import annotations

from datetime import date
from typing import Any

import httpx

from app.core.config import get_settings

BASE = "https://business.tbank.ru/openapi"


class TBankClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    def configured(self) -> bool:
        return bool(self.settings.tbank_token)

    def _headers(self) -> dict[str, str]:
        token = self.settings.tbank_token.get_secret_value() if self.settings.tbank_token else ""
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    async def statement(self, date_from: date, date_to: date) -> list[dict[str, Any]]:
        if not self.configured():
            raise RuntimeError("Т-Банк не настроен")
        params = {
            "accountNumber": self.settings.tbank_account or "",
            "from": date_from.isoformat(),
            "to": date_to.isoformat(),
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{BASE}/api/v1/statement",
                headers=self._headers(),
                params=params,
            )
            response.raise_for_status()
            payload = response.json()
        operations = payload.get("operations") or payload.get("items") or payload
        return operations if isinstance(operations, list) else []


def match_invoice(operation: dict[str, Any], invoices: list[Any]) -> Any | None:
    purpose = str(operation.get("purpose") or operation.get("paymentPurpose") or "")
    inn = str(
        ((operation.get("counterparty") or {}) if isinstance(operation.get("counterparty"), dict) else {}).get("inn")
        or operation.get("inn")
        or ""
    )
    for invoice in invoices:
        if invoice.number and invoice.number in purpose:
            return invoice
        if inn and invoice.company_inn and inn == invoice.company_inn and invoice.status != "paid":
            return invoice
    return None
