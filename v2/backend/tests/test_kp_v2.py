from io import BytesIO
from pathlib import Path

import openpyxl

from app.kp.catalog_store import parse_p10_xlsx
from app.kp.engine import pick_module
from app.services.quotes import preview_quote

ROOT = Path(__file__).resolve().parents[1]


def test_price_parser_finds_header_on_any_row() -> None:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["служебная строка"])
    sheet.append([None])
    sheet.append(["ещё комментарий"])
    sheet.append(["№", "Товары (работы, услуги)", "Кол-во", "Ед", "Цена, $ (USD)"])
    sheet.append([1, "Светодиодный модуль Dahua интерьерный P2.5 320X160 3840 Hz", 1, "шт", 19.5])
    buffer = BytesIO()
    book.save(buffer)
    rows = parse_p10_xlsx(buffer.getvalue())
    assert rows[0]["usd"] == 19.5


def test_real_p10_xlsx_header_is_not_row_3() -> None:
    payload = (ROOT.parents[1] / "app" / "kp" / "ref" / "prices" / "p10_site_20261114.xlsx").read_bytes()
    rows = parse_p10_xlsx(payload)
    assert len(rows) > 50
    assert any("P2.5" in row["name"] for row in rows)


def test_module_picker_never_selects_1920() -> None:
    modules = [
        {"name": "a", "env": "Интерьер", "pitch": 2.5, "w": 320, "h": 160, "feat": "—", "hz": 1920, "usd": 10},
        {"name": "b", "env": "Интерьер", "pitch": 2.5, "w": 320, "h": 160, "feat": "—", "hz": 7680, "usd": 16},
        {"name": "c", "env": "Интерьер", "pitch": 2.5, "w": 320, "h": 160, "feat": "—", "hz": 3840, "usd": 18},
    ]
    chosen = pick_module(modules, 2.5, "indoor", 3840)
    assert chosen["hz"] == 3840
    fallback = pick_module(modules[:2], 2.5, "indoor", 3840)
    assert fallback["hz"] == 7680


def test_screen_profit_excludes_install_delivery_and_subtracts_frame_from_deal() -> None:
    built = preview_quote(
        {
            "width_mm": 3840,
            "height_mm": 2080,
            "pitch": 2.5,
            "env": "indoor",
            "placement": "wall",
            "construction": "monolith",
            "rate": 83.7995,
            "work_mode": "install",
        }
    )
    calc = built["calc"]
    econ = built["economics"]
    assert calc["hz"] == 3840
    assert "1920" not in calc["module"]
    assert econ["screen_profit_rub"] == calc["screen_price"] - calc["cost_rub_no_vat"]
    assert econ["frame_cost_rub"] == calc["frame"]
    expected = (
        built["totals"]["without_vat"]
        - calc["cost_rub_no_vat"]
        - calc["frame"]
        - calc["delivery"]
        - calc["installation"]
    )
    assert econ["profit_rub"] == expected
    assert "шкаф" not in str(built["items"]).lower()
