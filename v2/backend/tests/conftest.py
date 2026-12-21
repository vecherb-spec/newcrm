import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://medialive:medialive@localhost:5432/medialive_v2_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-change-me-32chars!!")
os.environ.setdefault("ADMIN_EMAIL", "owner@medialive.ru")
os.environ.setdefault("ADMIN_LOGIN", "owner")
os.environ.setdefault("ADMIN_PASSWORD", "change-me-now-12")
os.environ.setdefault("STORAGE_DIR", "/tmp/medialive-v2-test-storage")
os.environ.setdefault("CBR_RATE_OVERRIDE", "83.7995")
os.environ.setdefault("ENVIRONMENT", "development")


@pytest.fixture(scope="session")
def client():
    from app.core.db import Base, engine, session_factory
    from app.main import app
    from app.services.bootstrap import ensure_bootstrap

    async def prepare():
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
            await connection.run_sync(Base.metadata.create_all)
        async with session_factory() as session:
            await ensure_bootstrap(session)

    import asyncio

    asyncio.run(prepare())
    asyncio.run(engine.dispose())
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient) -> None:
    response = client.post("/api/auth/login", json={"login": "owner", "password": "change-me-now-12"})
    assert response.status_code == 200, response.text
    assert "ml_session" in response.cookies
