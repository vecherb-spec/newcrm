"""HTML/PDF commercial offer in the Medialive blank (dark cover, two technical pages, cost page)."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from app.kp.engine import ROOT, default_terms, kp_file_name, kp_type

TEMPLATE_DIR = Path(__file__).parent / "templates"
env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=select_autoescape(["html"]))


def _fmt(value: object) -> str:
    if isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{int(value):,}".replace(",", " ")
    return str(value)


def _construction_label(calc: dict) -> str:
    kind = str(calc.get("construction") or calc.get("mount") or "monolith")
    if "640" in kind:
        return "кабинетный 640×640"
    if "cabinet" in kind or "960" in kind:
        return "кабинетный 960×960"
    if "frontal" in kind or "фронт" in kind:
        return "фронтальное обслуживание"
    return "монолитный на металлокаркасе"


def commercial_document(calc: dict, items: list[dict], *, number: str, issued: date, customer: str = "") -> dict:
    valid = issued + timedelta(days=14)
    width, height = calc["size"]
    pitch = calc["pitch"]
    kind = kp_type(calc["placement"], calc["env"])
    resolution = calc["resolution"]
    document = {
        "output_name": "auto",
        "kp_type": kind,
        "kp": {
            "number": number,
            "date": issued.strftime("%d.%m.%Y"),
            "valid_until": valid.strftime("%d.%m.%Y"),
        },
        "model": f"ML{pitch:g}".replace(".", ""),
        "screen_size_mm": [width, height],
        "contacts": "+7 926 335 39 35  |  info@medialive.ru",
        "cover": {"image": "assets/cover.jpg", "screen_label": "СВЕТОДИОДНЫЙ ЭКРАН"},
        "module": {
            "image": "assets/module.jpg",
            "title": "Параметры модуля",
            "params": [
                ["Шаг пикселя, мм", f"{pitch:g}"],
                ["Сетка модулей", f"{calc['grid'][0]} × {calc['grid'][1]}"],
                ["Модулей с ЗИП", str(calc["modules_with_zip"])],
                ["Управление", calc["processor"].replace("Видеопроцессор ", "").replace("Контроллер ", "")],
            ],
        },
        "additional": {
            "title": "Дополнительная информация",
            "params": [
                ["Тип монтажа", kind],
                ["Конструкция", _construction_label(calc)],
                ["Количество модулей", str(calc["modules_with_zip"])],
                ["Количество БП", str(calc["psu_count"])],
                ["Количество приемных карт", str(calc["cards"])],
                ["ЗИП модулей", str((calc.get("zip") or {}).get("modules") or 0)],
                ["Управление", calc["processor"].replace("Видеопроцессор ", "").replace("Контроллер ", "")],
            ],
        },
        "screen": {
            "image": "assets/screen.jpg",
            "title": "Параметры экрана",
            "price": calc["screen_price"],
            "price_label": "Стоимость экрана:",
            "params": [
                ["Размер, мм", f"{width} x {height}"],
                ["Разрешение, пикс", f"{resolution[0]} × {resolution[1]}"],
                ["Площадь экрана, м^2", f"{calc['area_m2']:g}"],
                ["Частота обновления, Гц", str(calc["hz"])],
                ["Яркость, Кд/м^2", str(calc.get("brightness_nit") or ("6500" if calc["env"] == "outdoor" else "800"))],
                ["Изготовитель", "MEDIALIVE"],
                ["Страна", "Россия"],
            ],
        },
        "cost": {
            "vat_rate": 22,
            "show_vat_amount": True,
            "vat_amount_first": True,
            "total_label": "СТОИМОСТЬ БЕЗ НДС -",
            "items": items,
        },
        "terms": [
            {"label": term["label"], "text": term["text"]}
            for term in default_terms(valid.strftime("%d.%m.%Y"))
        ],
        "works_pages": ["works_1", "works_2"],
    }
    if customer:
        document["kp"]["for_client"] = customer
    return document


def render_kp_html(document: dict) -> str:
    from jinja2 import Environment, FileSystemLoader

    from app.kp import make_kp

    cache = ROOT / "build" / "img_cache"
    cache.mkdir(parents=True, exist_ok=True)
    make_kp.WARN.clear()
    context, _totals = make_kp.build_context(document, ROOT / "data", cache)
    template_env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    return template_env.get_template("kp.html.j2").render(**context)


def render_kp_pdf(document: dict) -> bytes:
    html = render_kp_html(document)
    return HTML(string=html, base_url=str(ROOT / "templates")).write_pdf()


def render_quote_html(payload: dict) -> str:
    logo = (ROOT / "assets" / "logo.svg").read_text(encoding="utf-8")
    return env.get_template("kp.html.j2").render(logo=logo, fmt=_fmt, **payload)


def render_quote_pdf(payload: dict) -> bytes:
    html = render_quote_html(payload)
    return HTML(string=html, base_url=str(ROOT)).write_pdf()


def quote_payload_from_calc(
    calc: dict,
    totals: dict,
    *,
    number: str,
    issued_on: date | None = None,
    model: str = "ML",
    client_label: str = "",
) -> dict:
    issued = issued_on or date.today()
    valid = issued + timedelta(days=14)
    width, height = calc["size"]
    kind = kp_type(calc["placement"], calc["env"])
    filename = kp_file_name(width, height, calc["pitch"], kind)
    items = []
    for group_index, group in enumerate(totals["groups"], start=1):
        rows = []
        subtotal = 0
        for item in group["items"]:
            price = item["price"]
            numeric = isinstance(price, (int, float)) and not isinstance(price, bool)
            amount = int(price) * int(item["qty"]) if numeric else None
            if amount:
                subtotal += amount
            rows.append(
                {
                    "name": item["name"],
                    "qty": f"{item['qty']} {item.get('unit', 'шт')}",
                    "price": _fmt(price) if numeric else str(price),
                    "sum": _fmt(amount) if amount is not None else str(price),
                }
            )
        items.append({"number": group_index, "title": group["title"], "rows": rows, "subtotal": subtotal})
    pitch = calc["pitch"]
    resolution = calc["resolution"]
    return {
        "number": number,
        "issued_on": issued.strftime("%d.%m.%Y"),
        "valid_until": valid.strftime("%d.%m.%Y"),
        "model": model,
        "width": width,
        "height": height,
        "pitch": f"{pitch:g}".replace(".", ","),
        "filename": filename,
        "kind": kind,
        "contacts": "+7 926 335 39 35  |  info@medialive.ru",
        "client_label": client_label,
        "module_table": [
            ("Шаг пикселя, мм", f"{pitch:g}"),
            ("Сетка модулей", f"{calc['grid'][0]} × {calc['grid'][1]}"),
            ("Разрешение, пикс", f"{resolution[0]} × {resolution[1]}"),
            ("Модулей с ЗИП", str(calc["modules_with_zip"])),
            ("Блоки питания", str(calc["psu_count"])),
            ("Приёмные карты", str(calc["cards"])),
            ("Управление", calc["processor"].replace("Контроллер ", "").replace("Видеопроцессор ", "")),
        ],
        "screen_table": [
            ("Размер, мм", f"{width} x {height}"),
            ("Разрешение, пикс", f"{resolution[0]} × {resolution[1]}"),
            ("Площадь экрана, м²", f"{calc['area_m2']:g}"),
            ("Частота обновления, Гц", str(calc["hz"])),
            ("Яркость, Кд/м²", "6500" if calc["env"] == "outdoor" else "800"),
            ("Степень защиты IP", "IP65" if calc["env"] == "outdoor" else "IP30"),
            ("Изготовитель", "MEDIALIVE"),
            ("Страна", "Россия"),
        ],
        "screen_price": calc["screen_price"],
        "groups": items,
        "without_vat": totals["without_vat"],
        "vat_amount": totals["vat_amount"],
        "with_vat": totals["with_vat"],
        "terms": default_terms(valid.strftime("%d.%m.%Y")),
        "cover_image": (ROOT / "assets" / "cover.jpg").as_uri(),
    }
