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
