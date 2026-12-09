import asyncio
import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_session
from app.main import app
from app.modules.auth.models import UserRole
from app.modules.auth.router import get_current_user
from app.modules.crm.models import Lead
from app.modules.kp.models import BossMessage

DEAL_ID = UUID("0cccaf62-f5fa-471c-99fc-638862b69535")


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
    return TestClient(app), engine, sessions


def _cleanup(engine) -> None:
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    asyncio.run(engine.dispose())


def test_failed_push_stays_pending_and_sends_both_signatures(monkeypatch) -> None:
    monkeypatch.setenv("BOSS_WEBHOOK_URL", "https://api2.cursor.sh/hooks/boss")
    monkeypatch.setenv("BOSS_WEBHOOK_SECRET", "hook-secret")
    monkeypatch.setenv("BOSS_WEBHOOK_PROXY", "https://proxy.example:8443")
    get_settings.cache_clear()
    captured: dict = {}

    class TimeoutClient:
        def __init__(self, **kwargs):
            captured["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, content=None, headers=None):
            captured["url"] = url
            captured["body"] = content
            captured["headers"] = headers
            raise httpx.ConnectTimeout("timed out")

    monkeypatch.setattr(httpx.AsyncClient, "__init__", TimeoutClient.__init__)
    monkeypatch.setattr(httpx.AsyncClient, "__aenter__", TimeoutClient.__aenter__)
    monkeypatch.setattr(httpx.AsyncClient, "__aexit__", TimeoutClient.__aexit__)
    monkeypatch.setattr(httpx.AsyncClient, "post", TimeoutClient.post)

    client, engine, _sessions = _client()
    try:
        lead = client.post("/api/v1/leads", json={"title": "Экран", "status": "NEW_LEAD"}).json()
        asked = client.post(f"/api/v1/leads/{lead['id']}/boss", json={"text": "Какой шаг?"})
        assert asked.status_code == 201, asked.text
        assert asked.json()["status"] == "pending"
        assert asked.json()["delivered"] is False
        digest = hmac.new(b"hook-secret", captured["body"], hashlib.sha256).hexdigest()
        assert captured["headers"]["X-Boss-Signature"] == digest
        assert captured["headers"]["X-Hub-Signature-256"] == f"sha256={digest}"
        assert captured["headers"]["Authorization"] == "Bearer hook-secret"
        assert captured["client"]["proxy"] == "https://proxy.example:8443"
        thread = client.get(f"/api/v1/leads/{lead['id']}/boss").json()
        assert thread["thinking"] is True
        assert thread["messages"][0]["status"] == "pending"
    finally:
        _cleanup(engine)


def test_pending_feed_key_and_reply_to(monkeypatch) -> None:
    monkeypatch.setenv("ASSISTANT_API_TOKEN", "assistant-test-token")
    monkeypatch.setenv("ASSISTANT_FEED_KEY", "feed-key")
    get_settings.cache_clear()
    client, engine, sessions = _client()
    headers = {"Authorization": "Bearer assistant-test-token"}
    try:
        assert client.get("/api/assistant/pending").status_code == 404
        assert client.get("/api/assistant/pending?key=wrong").status_code == 404
        monkeypatch.setenv("ASSISTANT_FEED_KEY", "")
        get_settings.cache_clear()
        assert client.get("/api/assistant/pending?key=feed-key").status_code == 404
        monkeypatch.setenv("ASSISTANT_FEED_KEY", "feed-key")
        get_settings.cache_clear()

        lead = client.post(
            "/api/v1/leads", json={"title": "Две очереди", "status": "NEW_LEAD"}
        ).json()
        first = client.post(f"/api/v1/leads/{lead['id']}/boss", json={"text": "Первый"}).json()
        second = client.post(f"/api/v1/leads/{lead['id']}/boss", json={"text": "Второй"}).json()
        feed = client.get("/api/assistant/pending?key=feed-key")
        assert feed.status_code == 200
        items = feed.json()["items"]
        assert {item["text"] for item in items} == {"Второй", "Первый"}
        assert set(items[0]) == {"id", "deal_id", "deal_title", "text", "author", "created_at"}
        assert items[0]["author"] == "Максим"
        assert items[0]["deal_title"] == "Две очереди"
        assert "amount" not in items[0]

        reply = client.post(
            "/api/assistant/messages",
            headers=headers,
            json={"deal_id": lead["id"], "text": "Ответ на первый", "reply_to": first["id"]},
        )
        assert reply.status_code == 201
        left = client.get("/api/assistant/pending?key=feed-key").json()["items"]
        assert [item["id"] for item in left] == [second["id"]]

        client.post(
            "/api/assistant/messages",
            headers=headers,
            json={"deal_id": lead["id"], "text": "Закрываю остальное"},
        )
        assert client.get("/api/assistant/pending?key=feed-key").json()["items"] == []

        async def seed_answered_thread() -> None:
            async with sessions() as session:
                moment = datetime.now(UTC)
                session.add(Lead(id=DEAL_ID, title="Проверка связи", status="NEW_LEAD"))
                session.add(
                    BossMessage(
                        lead_id=DEAL_ID,
                        direction="user",
                        body="Тест связи, ответь ОК",
                        status="pending",
                        author_name="Максим",
                        created_at=moment,
                    )
                )
                session.add(
                    BossMessage(
                        lead_id=DEAL_ID,
                        direction="boss",
                        body="ОК",
                        status="answered",
                        created_at=moment + timedelta(seconds=30),
                    )
                )
                await session.commit()

        asyncio.run(seed_answered_thread())
        again = client.get("/api/assistant/pending?key=feed-key").json()["items"]
        assert all(item["text"] != "Тест связи, ответь ОК" for item in again)
        thread = client.get(f"/api/v1/leads/{DEAL_ID}/boss").json()
        question = next(
            item for item in thread["messages"] if item["body"] == "Тест связи, ответь ОК"
        )
        assert question["status"] == "answered"
        assert thread["thinking"] is False
    finally:
        _cleanup(engine)


def test_failed_questions_stay_in_the_feed_until_answered(monkeypatch) -> None:
    monkeypatch.setenv("ASSISTANT_API_TOKEN", "assistant-test-token")
    monkeypatch.setenv("ASSISTANT_FEED_KEY", "feed-key")
    get_settings.cache_clear()
    client, engine, sessions = _client()
    try:
        async def seed() -> UUID:
            async with sessions() as session:
                lead_id = uuid4()
                now = datetime.now(UTC)
                session.add(Lead(id=lead_id, title="Старый сбой", status="NEW_LEAD"))
                for index in range(21):
                    session.add(
                        BossMessage(
                            lead_id=lead_id,
                            direction="user",
                            body=f"вопрос {index}",
                            status="failed",
                            author_name="Максим",
                            created_at=now + timedelta(seconds=index),
                        )
                    )
                await session.commit()
                return lead_id

        lead_id = asyncio.run(seed())
        items = client.get("/api/assistant/pending?key=feed-key").json()["items"]
        assert len(items) == 20
        assert items[0]["text"] == "вопрос 20"
        assert items[-1]["text"] == "вопрос 1"
        client.post(
            "/api/assistant/messages",
            headers={"Authorization": "Bearer assistant-test-token"},
            json={"deal_id": str(lead_id), "text": "Принял все"},
        )
        assert client.get("/api/assistant/pending?key=feed-key").json()["items"] == []
    finally:
        _cleanup(engine)


def test_feed_key_compare_ignores_length() -> None:
    from app.modules.assistant.router import feed_key_matches

    assert feed_key_matches("short", "much-longer-secret") is False
    assert feed_key_matches("feed-key", "feed-key") is True
