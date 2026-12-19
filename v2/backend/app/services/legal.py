from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import CashAccount, LegalEntity

MEDIALIVE = {
    "code": "medialive",
    "title": "ООО «МЕДИАЛАЙВ»",
    "kind": "ooo",
    "inn": "9714076643",
    "kpp": "771401001",
    "ogrn": None,
    "legal_address": "127287, г. Москва, ул. 1-я Хуторская, д. 5А",
    "director": "Вечер Алёна Юрьевна",
    "bank_name": "АО «ТБанк»",
    "bank_bik": "044525974",
    "bank_inn": None,
    "bank_kpp": None,
    "bank_account": "40702810310001927205",
    "bank_corr_account": "30101810145250000974",
    "phone": "+7 926 335 39 35",
    "email": "info@medialive.ru",
    "vat_mode": "vat22",
    "brand": True,
}

IP_VECHER = {
    "code": "ip_vecher",
    "title": "ИП Вечер Алёна Юрьевна",
    "kind": "ip",
    "inn": "773397523604",
    "kpp": None,
    "ogrn": "324774600112950",
    "legal_address": None,
    "director": "Вечер Алёна Юрьевна",
    "bank_name": "ПАО Сбербанк",
    "bank_bik": "044525225",
    "bank_inn": "7707083893",
    "bank_kpp": "773643001",
    "bank_account": None,
    "bank_corr_account": None,
    "phone": "+7 926 335 39 35",
    "email": "info@medialive.ru",
    "vat_mode": "none",
    "brand": False,
}


def entity_dict(row: LegalEntity) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "title": row.title,
        "kind": row.kind,
        "inn": row.inn,
        "kpp": row.kpp,
        "ogrn": row.ogrn,
        "legal_address": row.legal_address,
        "director": row.director,
        "bank_name": row.bank_name,
        "bank_bik": row.bank_bik,
        "bank_inn": row.bank_inn,
        "bank_kpp": row.bank_kpp,
        "bank_account": row.bank_account,
        "bank_corr_account": row.bank_corr_account,
        "phone": row.phone,
        "email": row.email,
        "vat_mode": row.vat_mode,
        "brand": row.brand,
    }


async def ensure_legal_entities(session: AsyncSession) -> None:
    settings = get_settings()
    defaults = [MEDIALIVE, dict(IP_VECHER)]
    defaults[1]["bank_account"] = settings.ip_bank_account
    defaults[1]["bank_corr_account"] = settings.ip_corr_account
    for item in defaults:
        row = await session.scalar(select(LegalEntity).where(LegalEntity.code == item["code"]))
        if row is None:
            session.add(LegalEntity(**item))
        elif item["code"] == "ip_vecher":
            if not row.bank_account and settings.ip_bank_account:
                row.bank_account = settings.ip_bank_account
            if not row.bank_corr_account and settings.ip_corr_account:
                row.bank_corr_account = settings.ip_corr_account
    await session.flush()
    medialive = await session.scalar(select(LegalEntity).where(LegalEntity.code == "medialive"))
    account = await session.scalar(select(CashAccount).where(CashAccount.legal_code == "medialive"))
    if account is None and medialive is not None:
        session.add(
            CashAccount(
                name="ООО «МЕДИАЛАЙВ» · Т-Банк",
                legal_code="medialive",
                bank_name=medialive.bank_name,
                account_number=medialive.bank_account,
                opening_balance=0,
                source="tbank",
            )
        )
    ip_account = await session.scalar(select(CashAccount).where(CashAccount.legal_code == "ip_vecher"))
    ip = await session.scalar(select(LegalEntity).where(LegalEntity.code == "ip_vecher"))
    if ip_account is None and ip is not None:
        session.add(
            CashAccount(
                name="ИП Вечер Алёна Юрьевна · Сбербанк",
                legal_code="ip_vecher",
                bank_name=ip.bank_name,
                account_number=ip.bank_account,
                opening_balance=0,
                source="manual",
            )
        )
    await session.flush()


async def get_legal_entity(session: AsyncSession, code: str | None) -> LegalEntity:
    await ensure_legal_entities(session)
    row = await session.scalar(select(LegalEntity).where(LegalEntity.code == (code or "medialive")))
    if row is None:
        row = await session.scalar(select(LegalEntity).where(LegalEntity.code == "medialive"))
    if row is None:
        raise ValueError("Юрлицо поставщика не настроено")
    return row
