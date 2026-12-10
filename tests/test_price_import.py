"""The p10 xlsx replaces the active price list and keeps the previous one."""

import json
from io import BytesIO
from pathlib import Path

import openpyxl

from app.kp.catalog_store import import_supplier_xlsx, load

ROOT = Path(__file__).resolve().parents[1]


def _book() -> bytes:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Прайс p10"])
    sheet.append([None])
    sheet.append(["№", "Товары (работы, услуги)", "Кол-во", "Ед", "Цена, $ (USD)"])
    sheet.append([1, "Светодиодный модуль Dahua интерьерный P1.86 320X160 3840 Hz", 1, "шт", 25.41])
    sheet.append([2, "Светодиодный модуль Dahua интерьерный P2.5 320X160 3840 Hz", 1, "шт", 19.5])
    sheet.append([3, "Блок питания 40A 5V 200W тонкий", 1, "шт", 12.5])
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_xlsx_header_row_3_replaces_prices_and_keeps_history(monkeypatch, tmp_path: Path) -> None:
    seed = json.loads((ROOT / "app" / "kp" / "ref" / "catalog.json").read_text(encoding="utf-8"))
    active = tmp_path / "catalog.json"
    active.write_text(json.dumps(seed), encoding="utf-8")
    monkeypatch.setenv("CATALOG_PATH", str(active))
    monkeypatch.setenv("PRICE_HISTORY_DIR", str(tmp_path / "history"))

    old = next(
        item
        for item in seed["modules"]
        if item["name"].endswith("P2.5 320X160 3840 Hz") and item["env"] == "Интерьер"
    )
    assert old["usd"] == 18.13

    result = import_supplier_xlsx(_book(), filename="p10.xlsx")
    data = load()
    names = {item["name"] for item in data["modules"]}
    p186 = next(item for item in data["modules"] if item["pitch"] == 1.86 and item["hz"] == 3840)
    p25 = next(
        item
        for item in data["modules"]
        if item["pitch"] == 2.5 and item["hz"] == 3840 and item["env"] == "Интерьер"
    )
    assert p186["usd"] == 25.41
    assert p25["usd"] == 19.5
    assert "уличный P2.5" not in " ".join(names)
    supplies = data["other"]["Питание"]
    matched = [item for item in supplies if item["name"].startswith("Блок питания 40A")]
    assert matched and matched[0]["usd"] == 12.5
    assert result["rows"] == 3
    assert result["archived"]["source_filename"] == "p10.xlsx"
    archived_path = tmp_path / "history" / result["archived"]["file"]
    archived = json.loads(archived_path.read_text(encoding="utf-8"))
    kept = next(item["usd"] for item in archived["modules"] if item["name"] == old["name"])
    assert kept == old["usd"]
    assert "без надбавки" in data["source"]


def test_wrong_header_row_is_rejected(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CATALOG_PATH", str(tmp_path / "catalog.json"))
    monkeypatch.setenv("PRICE_HISTORY_DIR", str(tmp_path / "history"))
    (tmp_path / "catalog.json").write_text('{"modules": [], "other": {}}', encoding="utf-8")
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["№", "Товары (работы, услуги)", "Кол-во", "Ед", "Цена, $ (USD)"])
    buffer = BytesIO()
    book.save(buffer)
    try:
        import_supplier_xlsx(buffer.getvalue(), filename="bad.xlsx")
    except ValueError as error:
        assert "Строка 3" in str(error)
    else:
        raise AssertionError("шапка не в третьей строке должна отклоняться")
