import asyncio
import os
from urllib.parse import urlparse
from uuid import uuid4

import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from scripts.migrate_from_v1 import migrate


async def ensure_database(admin_url: str, name: str) -> None:
    """CI only provisions the v2 test database. Create the throwaway v1 database beside it."""
    parsed = urlparse(admin_url.replace("postgresql+asyncpg", "postgresql", 1))
    maintenance = parsed.path.lstrip("/") or "postgres"
    last_error: Exception | None = None
    for database in ("postgres", maintenance):
        try:
            connection = await asyncpg.connect(
                user=parsed.username,
                password=parsed.password,
                host=parsed.hostname or "localhost",
                port=parsed.port or 5432,
                database=database,
            )
        except Exception as error:
            last_error = error
            continue
        try:
            exists = await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name)
            if not exists:
                await connection.execute(f'CREATE DATABASE "{name}"')
            return
        finally:
            await connection.close()
    raise RuntimeError(f"cannot create database {name}") from last_error


def test_migration_is_idempotent() -> None:
    v2 = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://medialive:medialive@localhost:5432/medialive_v2_test",
    )
    parsed = urlparse(v2.replace("postgresql+asyncpg", "postgresql", 1))
    v1 = parsed._replace(path="/medialive_v1").geturl().replace("postgresql://", "postgresql+asyncpg://", 1)
    contact_id = uuid4()
    lead_id = uuid4()
    quote_id = uuid4()

    asyncio.run(ensure_database(v2, "medialive_v1"))

    async def seed_v1() -> None:
        engine = create_async_engine(v1)
        async with engine.begin() as connection:
            await connection.execute(text("DROP TABLE IF EXISTS screen_quotes, leads, contacts, lead_pipeline_stages CASCADE"))
            await connection.execute(
                text(
                    """
                    CREATE TABLE lead_pipeline_stages (
                      code varchar(40) primary key,
                      name varchar(120) not null,
                      sort_order int,
                      is_won boolean,
                      is_lost boolean
                    )
                    """
                )
            )
            await connection.execute(
                text(
                    """
                    CREATE TABLE contacts (
                      id uuid primary key,
                      created_at timestamptz default now(),
                      updated_at timestamptz default now(),
                      name varchar(160),
                      phone varchar(40),
                      normalized_phone varchar(40),
                      email varchar(255),
                      company varchar(255),
                      inn varchar(12),
                      kpp varchar(9),
                      ogrn varchar(15),
                      legal_address text,
                      bank_name varchar(255),
                      bank_bik varchar(9),
                      bank_account varchar(34),
                      bank_corr_account varchar(34),
                      telegram varchar(160)
                    )
                    """
                )
            )
            await connection.execute(
                text(
                    """
                    CREATE TABLE leads (
                      id uuid primary key,
                      created_at timestamptz default now(),
                      updated_at timestamptz default now(),
                      title varchar(255),
                      status varchar(40),
                      source varchar(50),
                      contact_id uuid,
                      amount numeric(14,2),
                      next_contact_at timestamptz,
                      lost_reason text,
                      specs json
                    )
                    """
                )
            )
            await connection.execute(
                text(
                    """
                    CREATE TABLE screen_quotes (
                      id uuid primary key,
                      created_at timestamptz default now(),
                      updated_at timestamptz default now(),
                      lead_id uuid,
                      version int,
                      is_current boolean,
                      number varchar(40),
                      filename varchar(255),
                      input_data json,
                      result_data json,
                      total_without_vat numeric(14,2),
                      total_with_vat numeric(14,2),
                      purchase_rub numeric(14,2),
                      profit_rub numeric(14,2)
                    )
                    """
                )
            )
            await connection.execute(
                text(
                    "INSERT INTO lead_pipeline_stages VALUES ('NEW_LEAD','Новая заявка',20,false,false)"
                )
            )
            await connection.execute(
                text(
                    """
                    INSERT INTO contacts (id, name, phone, company, inn, email)
                    VALUES (:id, 'Иван', '+79261112233', 'ООО Тест', '7701234567', 'ivan@example.ru')
                    """
                ),
                {"id": contact_id},
            )
            await connection.execute(
                text(
                    """
                    INSERT INTO leads (id, title, status, source, contact_id, amount, specs)
                    VALUES (:id, 'Сделка v1', 'NEW_LEAD', 'manual', :contact_id, 100000, CAST(:specs AS json))
                    """
                ),
                {"id": lead_id, "contact_id": contact_id, "specs": '{"screen":{"width_mm":3840}}'},
            )
            await connection.execute(
                text(
                    """
                    INSERT INTO screen_quotes (
                      id, lead_id, version, is_current, number, filename, input_data, result_data,
                      total_without_vat, total_with_vat, purchase_rub, profit_rub
                    ) VALUES (
                      :id, :lead_id, 1, true, 'ML-1', 'kp.pdf', '{}', CAST(:result AS json),
                      100000, 122000, 70000, 30000
                    )
                    """
                ),
                {"id": quote_id, "lead_id": lead_id, "result": '{"economics":{"screen_profit_rub":10}}'},
            )
        await engine.dispose()

    asyncio.run(seed_v1())
    os.environ["V1_DATABASE_URL"] = v1
    os.environ["V2_DATABASE_URL"] = v2
    os.environ["DATABASE_URL"] = v2
    first = asyncio.run(migrate())
    second = asyncio.run(migrate())
    assert first["contacts"] == 1
    assert second["deals"] == 1

    async def check() -> None:
        engine = create_async_engine(v2)
        async with engine.connect() as connection:
            deals = (await connection.execute(text("SELECT count(*) FROM deals WHERE v1_id = :id"), {"id": str(lead_id)})).scalar()
            quotes = (await connection.execute(text("SELECT count(*) FROM quotes WHERE v1_id = :id"), {"id": str(quote_id)})).scalar()
            companies = (await connection.execute(text("SELECT inn FROM companies WHERE v1_contact_id = :id"), {"id": str(contact_id)})).scalar()
        await engine.dispose()
        assert deals == 1
        assert quotes == 1
        assert companies == "7701234567"

    asyncio.run(check())
