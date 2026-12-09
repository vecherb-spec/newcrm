import asyncio
import zipfile
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_session
from app.integrations.radist_files import multipart_file
from app.main import app
from app.modules.auth.models import UserRole
from app.modules.auth.router import get_current_user


def _client():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def session_override():
        async with sessions() as session:
            yield session

    asyncio.run(prepare())
    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=uuid4(),
        role=UserRole.ADMIN,
        full_name="Максим",
    )
    return TestClient(app), engine


def test_dadata_requires_env_key() -> None:
    client, engine = _client()
    try:
        response = client.get("/api/v1/integrations/dadata/7700000000")
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_radist_multipart_keeps_raw_utf8_filename() -> None:
    filename = "Medialive КП 800×1600 P4 в окно.pdf"
    body, content_type = multipart_file(filename, b"%PDF-1.4")
    assert b"filename*" not in body
    assert filename.encode() in body
    assert "2026-" not in filename
    assert content_type.startswith("multipart/form-data")


def test_quote_updates_deal_amount_without_vat_and_pdf() -> None:
    client, engine = _client()
    try:
        lead = client.post("/api/v1/leads", json={"title": "Экран в окно", "status": "NEW_LEAD"}).json()
        created = client.post(
            f"/api/v1/leads/{lead['id']}/kp",
            json={
                "width_mm": 1600,
                "height_mm": 960,
                "pitch": "2.5",
                "env": "indoor",
                "placement": "wall",
                "rate": 80,
                "needs_installation": True,
            },
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["totals"]["without_vat"] > 0
        assert "economics" in body
        assert body["filename"].startswith("Medialive КП")
        assert "2026" not in body["filename"]
        detail = client.get(f"/api/v1/leads/{lead['id']}")
        assert float(detail.json()["amount"]) == body["totals"]["without_vat"]
        pdf = client.get(f"/api/v1/kp/{body['id']}.pdf")
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF")
        assert "Профит" not in pdf.content.decode("latin1", errors="ignore")
        preview = client.get(f"/api/v1/leads/{lead['id']}/kp/message")
        assert preview.status_code == 200
        assert "удобн" not in preview.json()["text"].lower()
        assert preview.json()["already_sent"] is False
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_assistant_token_and_boss_reply(monkeypatch) -> None:
    monkeypatch.setenv("ASSISTANT_API_TOKEN", "assistant-test-token")
    get_settings.cache_clear()
    client, engine = _client()
    try:
        denied = client.post("/api/assistant/messages", json={"deal_id": str(uuid4()), "text": "нет"})
        assert denied.status_code == 401
        lead = client.post("/api/v1/leads", json={"title": "Вопрос боссу", "status": "NEW_LEAD"}).json()
        asked = client.post(f"/api/v1/leads/{lead['id']}/boss", json={"text": "Какую наценку оставить?"})
        assert asked.status_code == 201
        thread = client.get(f"/api/v1/leads/{lead['id']}/boss").json()
        assert thread["thinking"] is True
        reply = client.post(
            "/api/assistant/messages",
            headers={"Authorization": "Bearer assistant-test-token"},
            json={"deal_id": lead["id"], "text": "Оставляй 1,45."},
        )
        assert reply.status_code == 201
        thread = client.get(f"/api/v1/leads/{lead['id']}/boss").json()
        assert thread["thinking"] is False
        assert thread["messages"][-1]["body"] == "Оставляй 1,45."
        listing = client.get("/api/assistant/deals", headers={"Authorization": "Bearer assistant-test-token"})
        assert listing.status_code == 200
        assert any(item["id"] == lead["id"] for item in listing.json())
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        asyncio.run(engine.dispose())


def test_office_blank_uses_placeholder_not_real_client() -> None:
    client, engine = _client()
    try:
        lead = client.post("/api/v1/leads", json={"title": "Договор", "status": "NEW_LEAD"}).json()
        contact = client.post(
            "/api/v1/contacts",
            json={"name": "Иван Пример", "company": "ООО «Северная витрина»", "inn": "7700000000"},
        ).json()
        client.patch(f"/api/v1/leads/{lead['id']}", json={"contact_id": contact["id"]})
        response = client.post(f"/api/v1/leads/{lead['id']}/office/supply_contract")
        assert response.status_code == 200, response.text
        assert response.content[:2] == b"PK"
        xml = zipfile.ZipFile(BytesIO(response.content)).read("word/document.xml").decode("utf-8")
        assert "Северная витрина" in xml
        assert "АйТиДом" not in xml
        assert "Скала" not in xml
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())
