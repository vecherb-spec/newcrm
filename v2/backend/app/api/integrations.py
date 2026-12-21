from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.db import get_session
from app.integrations.bidzaar import BidzaarClient, is_led_tender
from app.integrations.tbank import TBankClient, match_invoice
from app.models import CashflowEntry, IntegrationFlag, Invoice, Tender
from app.storage import reset_storage

router = APIRouter(prefix="/api/integrations", tags=["integrations"], dependencies=[Depends(current_user)])


class ToggleIn(BaseModel):
    enabled: bool


@router.get("")
async def list_integrations(session: AsyncSession = Depends(get_session)) -> list[dict]:
    settings = get_settings()
    flags = {row.key: row for row in (await session.scalars(select(IntegrationFlag))).all()}
    catalog = [
        ("tbank", "Т-Банк Бизнес", bool(settings.tbank_token), "Выписка, вебхук операций, автопривязка оплат"),
        ("bidzaar", "Bidzaar", bool(settings.bidzaar_token), "Импорт тендеров LED с дедупликацией"),
        ("diadoc", "Контур.Диадок", bool(settings.diadoc_token), "Статусы ЭДО и пакет документов"),
        ("yandex_disk", "Яндекс Диск", bool(settings.yandex_disk_token), "Провайдер FileStorage, выключен по умолчанию"),
        ("email", "Яндекс 360 почта", bool(settings.yandex_app_password), "IMAP/SMTP info@medialive.ru"),
        ("max", "Max bridge", True, settings.max_bridge_url),
        ("telegram", "Telegram bridge", True, settings.tg_bridge_url),
    ]
    result = []
    for key, title, configured, hint in catalog:
        flag = flags.get(key)
        result.append(
            {
                "key": key,
                "title": title,
                "configured": configured,
                "enabled": bool(flag.enabled) if flag else False,
                "hint": hint,
                "last_sync_at": flag.last_sync_at.isoformat() if flag and flag.last_sync_at else None,
                "last_error": flag.last_error if flag else None,
            }
        )
    return result


@router.post("/{key}/toggle")
async def toggle(key: str, payload: ToggleIn, session: AsyncSession = Depends(get_session)) -> dict:
    flag = await session.get(IntegrationFlag, key)
    if flag is None:
        raise HTTPException(404, "Интеграция не найдена")
    flag.enabled = payload.enabled
    if key == "yandex_disk":
        reset_storage()
    await session.commit()
    return {"key": key, "enabled": flag.enabled}


@router.post("/tbank/sync")
async def tbank_sync(session: AsyncSession = Depends(get_session)) -> dict:
    flag = await session.get(IntegrationFlag, "tbank")
    if flag is None or not flag.enabled:
        raise HTTPException(409, "Т-Банк выключен")
    client = TBankClient()
    try:
        operations = await client.statement(date.today() - timedelta(days=14), date.today())
    except Exception as error:
        flag.last_error = str(error)
        await session.commit()
        raise HTTPException(502, str(error)) from error
    invoices = (await session.scalars(select(Invoice))).all()
    imported = 0
    for operation in operations:
        external_id = str(operation.get("operationId") or operation.get("id") or "")
        if not external_id:
            continue
        exists = await session.scalar(select(CashflowEntry).where(CashflowEntry.external_id == external_id))
        if exists:
            continue
        amount = abs(float(operation.get("amount") or operation.get("accountAmount") or 0))
        direction = "in" if float(operation.get("amount") or 0) >= 0 else "out"
        invoice = match_invoice(operation, invoices)
        session.add(
            CashflowEntry(
                deal_id=invoice.deal_id if invoice else None,
                invoice_id=invoice.id if invoice else None,
                direction=direction,
                amount=amount,
                occurred_on=date.today(),
                purpose=str(operation.get("purpose") or operation.get("paymentPurpose") or ""),
                source="tbank",
                external_id=external_id,
            )
        )
        if invoice and direction == "in":
            invoice.status = "paid"
            invoice.paid_at = datetime.now(UTC)
        imported += 1
    flag.last_sync_at = datetime.now(UTC)
    flag.last_error = None
    await session.commit()
    return {"imported": imported}


@router.post("/bidzaar/sync")
async def bidzaar_sync(session: AsyncSession = Depends(get_session)) -> dict:
    flag = await session.get(IntegrationFlag, "bidzaar")
    if flag is None or not flag.enabled:
        raise HTTPException(409, "Bidzaar выключен")
    client = BidzaarClient()
    try:
        rows = await client.search()
    except Exception as error:
        flag.last_error = str(error)
        await session.commit()
        raise HTTPException(502, str(error)) from error
    imported = 0
    for item in rows:
        if not is_led_tender(item):
            continue
        number = str(item.get("purchase_number") or item.get("number") or item.get("id") or "")
        if not number:
            continue
        exists = await session.scalar(select(Tender).where(Tender.purchase_number == number))
        if exists:
            continue
        session.add(
            Tender(
                purchase_number=number,
                title=str(item.get("title") or item.get("name") or number),
                customer=item.get("customer"),
                url=item.get("url"),
                raw=item,
            )
        )
        imported += 1
    flag.last_sync_at = datetime.now(UTC)
    flag.last_error = None
    await session.commit()
    return {"imported": imported}


@router.get("/tenders")
async def tenders(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(Tender).order_by(Tender.created_at.desc()))).all()
    return [{"id": str(item.id), "purchase_number": item.purchase_number, "title": item.title, "url": item.url} for item in rows]
