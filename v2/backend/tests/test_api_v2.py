
from fastapi.testclient import TestClient

from tests.conftest import login


def test_health_and_login(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    login(client)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "owner"


def test_deal_quote_finance_and_message_dedup(client: TestClient) -> None:
    login(client)
    created = client.post(
        "/api/deals",
        json={
            "title": "Экран в шоурум",
            "contact_name": "Иван",
            "contact_phone": "+7 926 000-00-01",
            "company_name": "ООО Витрина",
            "inn": "7701234567",
            "width_mm": 3840,
            "height_mm": 2080,
        },
    )
    assert created.status_code == 200, created.text
    deal_id = created.json()["id"]
    preview = client.post(
        "/api/kp/preview",
        json={
            "width_mm": 3840,
            "height_mm": 2080,
            "pitch": 2.5,
            "env": "indoor",
            "construction": "monolith",
            "placement": "wall",
            "rate": 83.7995,
        },
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["economics"]["screen_profit_rub"] > 0
    saved = client.post(
        f"/api/deals/{deal_id}/quotes",
        json={
            "width_mm": 3840,
            "height_mm": 2080,
            "pitch": 2.5,
            "env": "indoor",
            "construction": "monolith",
            "placement": "wall",
            "rate": 83.7995,
        },
    )
    assert saved.status_code == 200, saved.text
    quote_id = saved.json()["id"]
    pdf = client.get(f"/api/quotes/{quote_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"
    invoices = client.post(f"/api/finance/deals/{deal_id}/invoices")
    assert invoices.status_code == 200
    assert len(invoices.json()) == 2
    pnl = client.get(f"/api/finance/deals/{deal_id}/pnl")
    assert pnl.status_code == 200
    assert pnl.json()["screen_profit"] == saved.json()["screen_profit_rub"]
    hook = client.post(
        "/api/webhooks/max",
        headers={"X-Bridge-Token": ""},
        json={"chat_id": "max-1", "message_id": "m-1", "text": "Здравствуйте", "phone": "+79260000001"},
    )
    assert hook.status_code == 200
    again = client.post(
        "/api/webhooks/max",
        headers={"X-Bridge-Token": ""},
        json={"chat_id": "max-1", "message_id": "m-1", "text": "Здравствуйте", "phone": "+79260000001"},
    )
    assert again.json()["accepted"] == 0
    feed = client.get(f"/api/deals/{deal_id}/feed")
    assert any(item["channel"] == "max" for item in feed.json())


def test_marquiz_creates_deal_once(client: TestClient) -> None:
    login(client)
    payload = {
        "chat_id": "-4810652931",
        "message_id": "mq-1",
        "from_username": "MarquizBot",
        "text": "Имя: Олег\nТелефон: +7 903 555-44-33\nРазмер 1920x960",
    }
    first = client.post("/api/webhooks/telegram", json=payload)
    second = client.post("/api/webhooks/telegram", json=payload)
    assert first.status_code == 200
    assert first.json()["created_deals"] == 1
    assert second.json()["created_deals"] == 0
    leads = client.get("/api/leads")
    assert leads.status_code == 200
    assert any(item["source"] == "marquiz" and item["kind"] == "lead" for item in leads.json())
    deals = client.get("/api/deals")
    assert all(item.get("kind", "deal") == "deal" for item in deals.json())
