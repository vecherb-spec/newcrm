from __future__ import annotations

import asyncio
from pathlib import Path

from alembic.config import Config
from sqlalchemy import inspect, text

from alembic import command
from app.core.db import engine

HEAD = "0003_ops"


def _config() -> Config:
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    return config


def _stamp_existing(sync_connection) -> None:
    inspector = inspect(sync_connection)
    tables = set(inspector.get_table_names())
    if "alembic_version" in tables or "deals" not in tables:
        return
    columns = {column["name"] for column in inspector.get_columns("deals")}
    if "legal_entities" in tables:
        revision = HEAD
    elif "kind" in columns:
        revision = "0002_modules"
    else:
        revision = "0001_initial"
    sync_connection.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)"))
    sync_connection.execute(text("DELETE FROM alembic_version"))
    sync_connection.execute(text("INSERT INTO alembic_version (version_num) VALUES (:revision)"), {"revision": revision})


async def upgrade_database() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(_stamp_existing)
    await asyncio.to_thread(command.upgrade, _config(), "head")
