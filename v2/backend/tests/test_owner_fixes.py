from fastapi.testclient import TestClient

from app.services.money import rub_in_words, vat_split
from app.services.quotes import preview_quote
from tests.conftest import login
from tests.test_modules_v2 import _deal_with_quote


def test_rub_in_words_and_vat_are_not_equal() -> None:
    split = vat_split(100000, with_vat=True)
    assert split["without_vat"] != split["with_vat"]
    assert split["vat"] == split["without_vat"] * __import__("decimal").Decimal("0.22")
    words = rub_in_words(1200000)
    assert "миллион" in words
    assert "рубл" in words
    assert "копе" in words


def test_construction_switch_changes_bom_and_price() -> None:
    base = {
        "width_mm": 3840,
        "height_mm": 1920,
        "pitch": 2.5,
        "env": "indoor",
        "placement": "wall",
        "rate": 83.7995,
        "work_mode": "install",
    }
    monolith = preview_quote({**base, "construction": "monolith"})
    cabinet = preview_quote({**base, "construction": "cabinet_960"})
    assert monolith["calc"]["mount"] == "monolith"
    assert cabinet["calc"]["mount"] == "cabinet_960"
    assert cabinet["calc"].get("cabinets")
    assert monolith["calc"]["bom"] != cabinet["calc"]["bom"]
    assert monolith["totals"]["without_vat"] != cabinet["totals"]["without_vat"] or monolith["calc"]["cost_rub_no_vat"] != cabinet["calc"]["cost_rub_no_vat"]


def test_invoice_pdf_has_vat_requisites_and_words(client: TestClient) -> None:
    login(client)
    deal_id = _deal_with_quote(client)
    created = client.post("/api/documents", json={"deal_id": deal_id, "doc_type": "invoice", "invoice_kind": "prepay_80", "legal_code": "medialive"})
    assert created.status_code == 200, created.text
    document = created.json()
    pdf = client.get(f"/api/files/{document['pdf_file_id']}")
    docx = client.get(f"/api/files/{document['docx_file_id']}")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert "filename*" in pdf.headers.get("content-disposition", "")
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    assert document["without_vat"] != document["with_vat"]
    assert "рубл" in (document["words"] or "")
    assert document["filename"].startswith("Счёт_")
    import zipfile
    from io import BytesIO

    xml = zipfile.ZipFile(BytesIO(docx.content)).read("word/document.xml").decode("utf-8")
    assert "9714076643" in xml
    assert "рубл" in xml


def test_quote_pdf_uses_client_name_and_readable_filename(client: TestClient) -> None:
    login(client)
    created = client.post(
        "/api/deals",
        json={
            "title": "Алексей, Ульяновск — интерьерный на стену 5120×3040 P3,076",
            "contact_name": "Алексей",
            "company_name": "ООО Экран",
            "inn": "7707654321",
            "width_mm": 3840,
            "height_mm": 2080,
        },
    )
    deal_id = created.json()["id"]
    saved = client.post(
        f"/api/deals/{deal_id}/quotes",
        json={"width_mm": 3840, "height_mm": 2080, "pitch": 2.5, "env": "indoor", "construction": "monolith", "rate": 83.7995},
    )
    assert saved.status_code == 200, saved.text
    quote = saved.json()
    assert quote["filename"].startswith("КП_")
    assert "3840x2080" in quote["filename"]
    assert "Ульяновск" not in quote["filename"]
    pdf = client.get(f"/api/quotes/{quote['id']}/pdf")
    assert pdf.status_code == 200
    disposition = pdf.headers.get("content-disposition", "")
    assert "КП_" in disposition or "filename*" in disposition
    html = quote["result"]["calc"]
    assert html["size"] == [3840, 2080]


def test_dashboard_rate_accounts_and_batch_pnl(client: TestClient) -> None:
    login(client)
    _deal_with_quote(client)
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200, dashboard.text
    data = dashboard.json()
    assert data["usd"]["value"] > 0
    assert data["accounts"]
    assert "funnel" in data
    pnl = client.get("/api/finance/pnl")
    assert pnl.status_code == 200
    assert isinstance(pnl.json(), list)
    taxes = client.get("/api/finance/taxes")
    assert taxes.status_code == 200


def test_assistant_pending_and_reply(client: TestClient) -> None:
    login(client)
    posted = client.post("/api/assistant", json={"body": "Что по дожимам?"})
    assert posted.status_code == 200, posted.text
    assert posted.json()["status"] == "pending"
    feed = client.get("/api/assistant").json()
    assert feed["waiting"] is True
    assert all("Записал. Проверю" not in item["body"] for item in feed["messages"])
    denied = client.get("/api/assistant/pending")
    assert denied.status_code == 401
    from app.core.config import get_settings

    key = get_settings().secret_key.get_secret_value()
    pending = client.get("/api/assistant/pending", headers={"X-Assistant-Key": key})
    assert pending.status_code == 200, pending.text
    assert any(item["body"] == "Что по дожимам?" for item in pending.json())
    reply = client.post(
        "/api/assistant/reply",
        headers={"X-Assistant-Key": key},
        json={"body": "Дожимов нет, можно закрывать день."},
    )
    assert reply.status_code == 200, reply.text
    feed = client.get("/api/assistant").json()
    assert feed["waiting"] is False
    assert any(item["body"] == "Дожимов нет, можно закрывать день." for item in feed["messages"])


def test_contract_and_act_are_real_forms(client: TestClient) -> None:
    login(client)
    deal_id = _deal_with_quote(client)
    for doc_type, marker in (("supply_install_contract", "Предмет договора"), ("work_act", "претензий"), ("upd", "СЧФДОП"), ("warranty_letter", "3 лет")):
        created = client.post("/api/documents", json={"deal_id": deal_id, "doc_type": doc_type, "legal_code": "medialive"})
        assert created.status_code == 200, created.text
        document = created.json()
        assert document["without_vat"] != document["with_vat"]
        docx = client.get(f"/api/files/{document['docx_file_id']}")
        import zipfile
        from io import BytesIO

        xml = zipfile.ZipFile(BytesIO(docx.content)).read("word/document.xml").decode("utf-8")
        assert marker in xml
        assert "9714076643" in xml
        assert "рубл" in xml


def test_argon2_hash_still_logs_in() -> None:
    from argon2 import PasswordHasher

    from app.core.security import verify_password

    encoded = PasswordHasher().hash("change-me-now-12")
    assert encoded.startswith("$argon2")
    assert verify_password("change-me-now-12", encoded)
    assert not verify_password("wrong-password", encoded)
