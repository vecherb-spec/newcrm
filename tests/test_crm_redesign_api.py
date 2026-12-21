import asyncio
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_session
from app.main import app
from app.modules.auth.models import UserRole
from app.modules.auth.router import get_current_user


def _make_client():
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
    admin = SimpleNamespace(
        id=uuid4(),
        email="admin@medialive.ru",
        full_name="Администратор",
        role=UserRole.ADMIN,
        is_active=True,
    )
    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_current_user] = lambda: admin
    return engine, TestClient(app)


def test_crm_overview_finance_summary_legal_entities_and_deletes() -> None:
    engine, client = _make_client()
    try:
        # SPA serving
        spa = client.get("/")
        assert spa.status_code == 200
        assert "Medialive CRM" in spa.text
        spa_sub = client.get("/deals")
        assert spa_sub.status_code == 200
        assert "Medialive CRM" in spa_sub.text

        # Create contact & lead
        c_res = client.post(
            "/api/v1/contacts",
            json={"name": "Иван Тестов", "company": "ООО Витрина", "inn": "7701234567"},
        )
        assert c_res.status_code == 201
        contact = c_res.json()

        l_res = client.post(
            "/api/v1/leads",
            json={
                "title": "Экран 4×2 P2.5",
                "contact_id": contact["id"],
                "amount": 1200000,
                "status": "NEW_LEAD",
            },
        )
        assert l_res.status_code == 201
        lead = l_res.json()

        # Contact leads lookup
        cl_res = client.get(f"/api/v1/contacts/{contact['id']}/leads")
        assert cl_res.status_code == 200
        assert len(cl_res.json()) == 1

        # CRM overview
        ov_res = client.get("/api/v1/crm/overview")
        assert ov_res.status_code == 200
        ov = ov_res.json()
        assert ov["total_deals"] == 1
        assert ov["open_deals"] == 1
        assert ov["pipeline_amount"] == 1200000.0
        assert len(ov["funnel"]) >= 1

        # Boss thread & global boss threads list
        b_res = client.post(f"/api/v1/leads/{lead['id']}/boss", json={"text": "Дать скидку 5%?"})
        assert b_res.status_code == 201
        bt_res = client.get("/api/v1/boss/threads")
        assert bt_res.status_code == 200
        assert len(bt_res.json()) == 1
        assert bt_res.json()[0]["lead_id"] == lead["id"]

        # Project + Global Finance Summary / Invoices / Entries
        p_res = client.post(
            "/api/v1/projects",
            json={"name": "Проект Витрина", "create_default_tasks": False},
        )
        assert p_res.status_code == 201
        project = p_res.json()

        e1 = client.post(
            f"/api/v1/finance/projects/{project['id']}/entries",
            json={"type": "REVENUE", "amount": "500000", "description": "Аванс"},
        )
        assert e1.status_code == 201
        e2 = client.post(
            f"/api/v1/finance/projects/{project['id']}/entries",
            json={"type": "MATERIAL", "amount": "200000", "description": "Модули"},
        )
        assert e2.status_code == 201

        inv = client.post(
            f"/api/v1/finance/projects/{project['id']}/invoices",
            json={"number": "INV-900", "amount": "500000"},
        )
        assert inv.status_code == 201

        fin_sum = client.get("/api/v1/finance/summary")
        assert fin_sum.status_code == 200
        assert fin_sum.json()["actual_revenue"] == "500000.00"
        assert fin_sum.json()["gross_margin"] == "300000.00"
        assert fin_sum.json()["unpaid_invoices_count"] == 1

        assert len(client.get("/api/v1/finance/invoices").json()) == 1
        assert len(client.get("/api/v1/finance/entries").json()) == 2

        del_entry = client.delete(f"/api/v1/finance/entries/{e2.json()['id']}")
        assert del_entry.status_code == 204
        assert len(client.get("/api/v1/finance/entries").json()) == 1

        # Legal entities patch & delete
        ents = client.get("/api/v1/settings/legal-entities").json()
        assert len(ents) >= 1
        patched = client.patch(
            f"/api/v1/settings/legal-entities/{ents[0]['id']}",
            json={"phone": "+74951112233"},
        )
        assert patched.status_code == 200
        assert patched.json()["phone"] == "+74951112233"

        # Profit report date filter
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        prof = client.get(f"/api/v1/reports/profit?date_from={tomorrow}")
        assert prof.status_code == 200
        assert prof.json()["quotes"] == 0

        # Task delete
        t_res = client.post(
            "/api/v1/tasks",
            json={"title": "Проверить макет", "lead_id": lead["id"]},
        )
        assert t_res.status_code == 201
        assert client.delete(f"/api/v1/tasks/{t_res.json()['id']}").status_code == 204

        # Lead delete & contact delete
        assert client.delete(f"/api/v1/leads/{lead['id']}").status_code == 204
        assert client.delete(f"/api/v1/contacts/{contact['id']}").status_code == 204
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_full_auth_bootstrap_login_and_kp_flow() -> None:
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
    client = TestClient(app)
    try:
        boot = client.post(
            "/api/v1/auth/bootstrap",
            json={
                "email": "boss@medialive.ru",
                "full_name": "Админ",
                "password": "StrongPassword123!",
            },
        )
        assert boot.status_code == 201

        tok = client.post(
            "/api/v1/auth/token",
            data={"username": "boss@medialive.ru", "password": "StrongPassword123!"},
        )
        assert tok.status_code == 200
        headers = {"Authorization": f"Bearer {tok.json()['access_token']}"}

        me = client.get("/api/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["role"] == "ADMIN"

        # User update & API token create/revoke
        created_user = client.post(
            "/api/v1/auth/users",
            headers=headers,
            json={
                "email": "mgr@medialive.ru",
                "full_name": "Менеджер",
                "password": "StrongPassword123!",
                "role": "SALES",
            },
        )
        assert created_user.status_code == 201
        uid = created_user.json()["id"]
        upd = client.patch(
            f"/api/v1/auth/users/{uid}",
            headers=headers,
            json={"role": "ENGINEER", "is_active": False},
        )
        assert upd.status_code == 200
        assert upd.json()["role"] == "ENGINEER"
        assert upd.json()["is_active"] is False

        api_tok = client.post(
            "/api/v1/auth/api-tokens",
            headers=headers,
            json={"name": "CRM Bot"},
        )
        assert api_tok.status_code == 201
        assert api_tok.json()["token"].startswith("svc_")
        assert (
            client.delete(
                f"/api/v1/auth/api-tokens/{api_tok.json()['id']}",
                headers=headers,
            ).status_code
            == 204
        )
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())
