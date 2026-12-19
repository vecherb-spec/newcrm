from fastapi.testclient import TestClient

from tests.conftest import login


def _deal_with_quote(client: TestClient) -> str:
    created = client.post(
        "/api/deals",
        json={
            "title": "Экран для модуля",
            "contact_name": "Анна",
            "contact_phone": "+7 926 111-22-33",
            "company_name": "ООО Экран",
            "inn": "7707654321",
            "width_mm": 3840,
            "height_mm": 2080,
        },
    )
    assert created.status_code == 200, created.text
    deal_id = created.json()["id"]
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
    return deal_id


def test_lead_converts_with_history(client: TestClient) -> None:
    login(client)
    lead = client.post(
        "/api/leads",
        json={"title": "Заявка LED", "contact_name": "Олег", "contact_phone": "+7 903 000-11-22", "width_mm": 1920, "height_mm": 960},
    )
    assert lead.status_code == 200, lead.text
    lead_id = lead.json()["id"]
    assert lead.json()["kind"] == "lead"
    note = client.post(f"/api/deals/{lead_id}/reply", json={"channel": "note", "body": "Уточнить шаг пикселя"})
    assert note.status_code == 200, note.text
    converted = client.post(f"/api/leads/{lead_id}/convert")
    assert converted.status_code == 200, converted.text
    assert converted.json()["kind"] == "deal"
    assert converted.json()["stage_code"] == "QUALIFICATION"
    feed = client.get(f"/api/deals/{lead_id}/feed").json()
    assert any("Уточнить шаг пикселя" == item["body"] for item in feed)
    assert any(item["id"] == lead_id for item in client.get("/api/deals").json())
    assert all(item["id"] != lead_id for item in client.get("/api/leads").json())


def test_documents_generate_from_registry_and_deal(client: TestClient) -> None:
    login(client)
    deal_id = _deal_with_quote(client)
    created = client.post("/api/documents", json={"deal_id": deal_id, "doc_type": "invoice", "invoice_kind": "prepay_80"})
    assert created.status_code == 200, created.text
    document = created.json()
    pdf = client.get(f"/api/files/{document['pdf_file_id']}")
    docx = client.get(f"/api/files/{document['docx_file_id']}")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    from_deal = client.post("/api/documents", json={"deal_id": deal_id, "doc_type": "supply_install_contract"})
    assert from_deal.status_code == 200, from_deal.text
    registry = client.get("/api/documents").json()
    deal_docs = client.get(f"/api/documents?deal_id={deal_id}").json()
    assert len(deal_docs) >= 2
    assert any(item["id"] == from_deal.json()["id"] for item in registry)
    sent = client.post(f"/api/documents/{document['id']}/send", json={"channel": "edo"})
    assert sent.json()["edo_status"] == "sent_edo"
    signed = client.post(f"/api/documents/{document['id']}/edo-status?status=signed")
    assert signed.json()["edo_status"] == "signed"


def test_requisites_and_warehouse_batch(client: TestClient) -> None:
    login(client)
    deal_id = _deal_with_quote(client)
    parsed = client.post(
        f"/api/deals/{deal_id}/requisites/parse",
        json={"text": "ООО Ромашка\nИНН 7701234567\nКПП 770101001\nОГРН 1027700132195\nр/с 40702810900000000001\nБИК 044525225"},
    )
    assert parsed.status_code == 200, parsed.text
    assert parsed.json()["inn"] == "7701234567"
    card = client.get(f"/api/deals/{deal_id}").json()
    assert card["company"]["kpp"] == "770101001"
    supplier = client.post("/api/suppliers", json={"name": "p10.ru", "inn": "7701111111", "kpp": "770101001"})
    assert supplier.status_code == 200, supplier.text
    receipt = client.post(
        "/api/warehouse/receipts",
        json={
            "supplier_id": supplier.json()["id"],
            "name": "Модуль P2.5",
            "category": "module",
            "qty": 40,
            "batch": "B-2401",
            "pitch": 2.5,
            "hz": 3840,
            "invoice_number": "P10-15",
            "amount": 120000,
        },
    )
    assert receipt.status_code == 200, receipt.text
    shipped = client.post("/api/warehouse/ship", json={"item_id": receipt.json()["id"], "qty": 32, "deal_id": deal_id})
    assert shipped.status_code == 200, shipped.text
    assert shipped.json()["qty_on_hand"] == 8
    assert shipped.json()["batch"] == "B-2401"
    suppliers = client.get("/api/suppliers").json()
    assert suppliers[0]["paid_out"] >= 120000


def test_installation_complete_archive_service_and_pnl(client: TestClient) -> None:
    login(client)
    deal_id = _deal_with_quote(client)
    supplier = client.post("/api/suppliers", json={"name": "Склад модулей", "inn": "7702222222"}).json()
    receipt = client.post(
        "/api/warehouse/receipts",
        json={"supplier_id": supplier["id"], "name": "Модуль P2.5", "category": "module", "qty": 10, "batch": "B-77", "deal_id": deal_id},
    ).json()
    client.post("/api/warehouse/ship", json={"item_id": receipt["id"], "qty": 10, "deal_id": deal_id})
    install = client.post("/api/installations", json={"deal_id": deal_id, "title": "Монтаж шоурум", "address": "Москва"})
    assert install.status_code == 200, install.text
    install_id = install.json()["id"]
    client.post(f"/api/installations/{install_id}/crew", json={"name": "Иван", "role": "бригадир", "phone": "+79001112233"})
    client.post(f"/api/installations/{install_id}/delivery", json={"status": "arrived", "comment": "На объекте", "geo": "55.75,37.61"})
    expense = client.post(
        f"/api/installations/{install_id}/expenses",
        json={"title": "Крепёж", "amount": 15000, "category": "installation", "with_vat": True, "place": "Леруа"},
    )
    assert expense.status_code == 200, expense.text
    assert expense.json()["pnl"]["installation"] == 15000
    done = client.post(f"/api/installations/{install_id}/status?status=completed")
    assert done.status_code == 200, done.text
    assert done.json()["service_asset_id"]
    archive = client.get(f"/api/deals/{deal_id}/archive").json()
    assert "documents" in archive["folders"]
    assets = client.get("/api/service").json()
    match = next(item for item in assets if item["deal_id"] == deal_id)
    assert match["batch"] == "B-77"
    assert match["modules_installed"] == 10
    taxes = client.get("/api/finance/taxes").json()
    assert "Предварительный" in taxes["note"]
    dashboard = client.get("/api/dashboard").json()
    assert dashboard["warranty"] >= 1
    search = client.get("/api/search/all?q=B-77").json()
    assert search["batches"]


def test_notifications_audit_and_assistant(client: TestClient) -> None:
    login(client)
    client.post("/api/leads", json={"title": "Лид для уведомления", "contact_phone": "+79030000000"})
    notes = client.get("/api/notifications").json()
    assert any(item["kind"] == "new_lead" for item in notes)
    posted = client.post("/api/assistant", json={"body": "Что по дожимам?"})
    assert posted.status_code == 200
    feed = client.get("/api/assistant").json()
    assert any(item["body"] == "Что по дожимам?" for item in feed["messages"])
    audit = client.get("/api/audit").json()
    assert audit
    backups = client.get("/api/backups").json()
    assert backups["status"] in {"ok", "missing"}
