#!/usr/bin/env python3
"""Idempotent migration of live v1 CRM data into the v2 schema.

Usage:
  V1_DATABASE_URL=postgresql+asyncpg://... V2_DATABASE_URL=postgresql+asyncpg://... \\
    python scripts/migrate_from_v1.py
"""

from __future__ import annotations

import asyncio
import json
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.db import Base
from app.phones import normalize_phone
from app.services.bootstrap import ensure_bootstrap


def _uuid(value) -> str | None:
    if value is None:
        return None
    return str(value)


async def migrate() -> dict:
    v1_url = os.environ["V1_DATABASE_URL"]
    v2_url = os.environ.get("V2_DATABASE_URL") or os.environ["DATABASE_URL"]
    v1 = create_async_engine(v1_url)
    v2 = create_async_engine(v2_url)
    stats = {"stages": 0, "companies": 0, "contacts": 0, "deals": 0, "quotes": 0}

    async with v2.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(v2, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        await ensure_bootstrap(session)

    async with v1.connect() as source, v2.begin() as target:
        stages = (await source.execute(text("SELECT code, name, sort_order, is_won, is_lost FROM lead_pipeline_stages"))).mappings().all()
        for row in stages:
            await target.execute(
                text(
                    """
                    INSERT INTO pipeline_stages (code, name, sort_order, is_won, is_lost)
                    VALUES (:code, :name, :sort_order, :is_won, :is_lost)
                    ON CONFLICT (code) DO UPDATE SET
                      name = EXCLUDED.name,
                      sort_order = EXCLUDED.sort_order,
                      is_won = EXCLUDED.is_won,
                      is_lost = EXCLUDED.is_lost
                    """
                ),
                dict(row),
            )
            stats["stages"] += 1

        contacts = (await source.execute(text("SELECT * FROM contacts"))).mappings().all()
        for row in contacts:
            company_id = None
            if row.get("company") or row.get("inn"):
                company_id = _uuid(row["id"])
                await target.execute(
                    text(
                        """
                        INSERT INTO companies (
                          id, created_at, updated_at, name, inn, kpp, ogrn, legal_address,
                          bank_name, bank_bik, bank_account, bank_corr_account, phone, email, v1_contact_id
                        ) VALUES (
                          :id, :created_at, :updated_at, :name, :inn, :kpp, :ogrn, :legal_address,
                          :bank_name, :bank_bik, :bank_account, :bank_corr_account, :phone, :email, :v1_contact_id
                        )
                        ON CONFLICT (id) DO UPDATE SET
                          name = EXCLUDED.name,
                          inn = EXCLUDED.inn,
                          kpp = EXCLUDED.kpp,
                          ogrn = EXCLUDED.ogrn,
                          legal_address = EXCLUDED.legal_address,
                          bank_name = EXCLUDED.bank_name,
                          bank_bik = EXCLUDED.bank_bik,
                          bank_account = EXCLUDED.bank_account,
                          bank_corr_account = EXCLUDED.bank_corr_account
                        """
                    ),
                    {
                        "id": company_id,
                        "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                        "name": row.get("company") or row["name"],
                        "inn": row.get("inn"),
                        "kpp": row.get("kpp"),
                        "ogrn": row.get("ogrn"),
                        "legal_address": row.get("legal_address"),
                        "bank_name": row.get("bank_name"),
                        "bank_bik": row.get("bank_bik"),
                        "bank_account": row.get("bank_account"),
                        "bank_corr_account": row.get("bank_corr_account"),
                        "phone": row.get("phone"),
                        "email": row.get("email"),
                        "v1_contact_id": _uuid(row["id"]),
                    },
                )
                stats["companies"] += 1
            await target.execute(
                text(
                    """
                    INSERT INTO contacts (
                      id, created_at, updated_at, company_id, name, phone, normalized_phone,
                      email, telegram, notes, v1_id
                    ) VALUES (
                      :id, :created_at, :updated_at, :company_id, :name, :phone, :normalized_phone,
                      :email, :telegram, :notes, :v1_id
                    )
                    ON CONFLICT (id) DO UPDATE SET
                      name = EXCLUDED.name,
                      phone = EXCLUDED.phone,
                      normalized_phone = EXCLUDED.normalized_phone,
                      email = EXCLUDED.email,
                      telegram = EXCLUDED.telegram,
                      company_id = EXCLUDED.company_id
                    """
                ),
                {
                    "id": _uuid(row["id"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "company_id": company_id,
                    "name": row["name"],
                    "phone": row.get("phone"),
                    "normalized_phone": row.get("normalized_phone") or normalize_phone(row.get("phone")),
                    "email": row.get("email"),
                    "telegram": row.get("telegram"),
                    "notes": None,
                    "v1_id": _uuid(row["id"]),
                },
            )
            stats["contacts"] += 1

        leads = (await source.execute(text("SELECT * FROM leads"))).mappings().all()
        for row in leads:
            specs = row.get("specs") or {}
            if isinstance(specs, str):
                specs = json.loads(specs)
            screen = specs.get("screen") or {}
            contact_id = _uuid(row.get("contact_id"))
            company_id = contact_id if contact_id else None
            await target.execute(
                text(
                    """
                    INSERT INTO deals (
                      id, created_at, updated_at, title, stage_code, source, amount, company_id, contact_id,
                      responsible_user_id, next_contact_at, lost_reason, env, placement, construction,
                      pitch, width_mm, height_mm, installation, followup_needed, v1_id, specs, kind, lead_status
                    ) VALUES (
                      :id, :created_at, :updated_at, :title, :stage_code, :source, :amount, :company_id, :contact_id,
                      NULL, :next_contact_at, :lost_reason, :env, :placement, :construction,
                      :pitch, :width_mm, :height_mm, :installation, false, :v1_id, CAST(:specs AS json), 'deal', 'converted'
                    )
                    ON CONFLICT (id) DO UPDATE SET
                      title = EXCLUDED.title,
                      stage_code = EXCLUDED.stage_code,
                      amount = EXCLUDED.amount,
                      specs = EXCLUDED.specs
                    """
                ),
                {
                    "id": _uuid(row["id"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "title": row["title"],
                    "stage_code": row.get("status") or "NEW_LEAD",
                    "source": row.get("source") or "v1",
                    "amount": row.get("amount"),
                    "company_id": company_id,
                    "contact_id": contact_id,
                    "next_contact_at": row.get("next_contact_at"),
                    "lost_reason": row.get("lost_reason"),
                    "env": "outdoor" if "улич" in str(screen.get("execution_type") or "") else "indoor",
                    "placement": "wall",
                    "construction": "cabinet" if "кабинет" in str(screen.get("mount_type") or "") else "monolith",
                    "pitch": screen.get("pixel_pitch_mm"),
                    "width_mm": screen.get("width_mm"),
                    "height_mm": screen.get("height_mm"),
                    "installation": "install",
                    "v1_id": _uuid(row["id"]),
                    "specs": json.dumps(specs, ensure_ascii=False, default=str),
                },
            )
            stats["deals"] += 1

        quotes = (await source.execute(text("SELECT * FROM screen_quotes"))).mappings().all()
        for row in quotes:
            result = row.get("result_data") or {}
            if isinstance(result, str):
                result = json.loads(result)
            economics = result.get("economics") or {}
            await target.execute(
                text(
                    """
                    INSERT INTO quotes (
                      id, created_at, updated_at, deal_id, version, is_current, number, filename,
                      input_data, result_data, total_without_vat, total_with_vat, purchase_rub,
                      screen_profit_rub, frame_cost_rub, profit_rub, v1_id
                    ) VALUES (
                      :id, :created_at, :updated_at, :deal_id, :version, :is_current, :number, :filename,
                      CAST(:input_data AS json), CAST(:result_data AS json), :total_without_vat, :total_with_vat, :purchase_rub,
                      :screen_profit_rub, :frame_cost_rub, :profit_rub, :v1_id
                    )
                    ON CONFLICT (id) DO UPDATE SET
                      is_current = EXCLUDED.is_current,
                      total_without_vat = EXCLUDED.total_without_vat,
                      result_data = EXCLUDED.result_data
                    """
                ),
                {
                    "id": _uuid(row["id"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "deal_id": _uuid(row["lead_id"]),
                    "version": row.get("version") or 1,
                    "is_current": row.get("is_current", True),
                    "number": row.get("number") or "ML-v1",
                    "filename": row.get("filename") or "kp.pdf",
                    "input_data": json.dumps(row.get("input_data") or {}, ensure_ascii=False, default=str),
                    "result_data": json.dumps(result, ensure_ascii=False, default=str),
                    "total_without_vat": row.get("total_without_vat") or 0,
                    "total_with_vat": row.get("total_with_vat") or 0,
                    "purchase_rub": row.get("purchase_rub") or 0,
                    "screen_profit_rub": economics.get("screen_profit_rub") or 0,
                    "frame_cost_rub": economics.get("frame_cost_rub") or 0,
                    "profit_rub": row.get("profit_rub") or 0,
                    "v1_id": _uuid(row["id"]),
                },
            )
            stats["quotes"] += 1

    await v1.dispose()
    await v2.dispose()
    return stats


def main() -> None:
    print(json.dumps(asyncio.run(migrate()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
