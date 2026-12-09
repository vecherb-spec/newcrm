"""DOCX blanks with placeholders. No real client data."""

from __future__ import annotations

from io import BytesIO

from docx import Document
from docx.shared import Cm, Pt
from docxtpl import DocxTemplate
from weasyprint import HTML

KINDS = {
    "supply_contract": "Договор поставки и монтажа",
    "project_contract": "Договор на проектную документацию",
    "rental_contract": "Договор аренды и проката",
    "specification": "Спецификация",
    "invoice_80": "Счёт на предоплату 80%",
    "invoice_20": "Счёт на остаток 20%",
    "act": "Акт",
    "upd": "УПД",
    "contractor": "Договор подряда с монтажниками",
    "supplier_spec": "Спецификация поставщику",
    "guarantee": "Гарантийное письмо",
    "passport": "Паспорт экрана",
}


def _paragraphs(kind: str) -> list[str]:
    common = [
        "{{ company.full_name }}",
        "ИНН {{ company.inn }}  КПП {{ company.kpp }}  ОГРН {{ company.ogrn }}",
        "{{ company.address }}",
        "р/с {{ company.bank_account }} в {{ company.bank_name }}, БИК {{ company.bik }}",
        "Тел. {{ company.phone }}  {{ company.email }}",
        "",
        f"{KINDS[kind]} № {{{{ deal.number }}}} от {{{{ deal.date }}}}",
        "",
        "{{ company.full_name }}, в лице {{ company.director_title }} {{ company.director_name }}, "
        "и {{ client.full_name }}, ИНН {{ client.inn }}, адрес {{ client.address }}, "
        "заключили настоящий документ о нижеследующем.",
        "",
        "Предмет: светодиодный экран {{ screen.size }} мм, шаг P{{ screen.pitch }}, сделка «{{ deal.title }}».",
        "Цена без НДС: {{ money.without_vat }} руб. НДС {{ money.vat }} руб. Итого с НДС: {{ money.with_vat }} руб.",
        "Оплата: предоплата 80% ({{ money.prepay }} руб.) по счёту, остаток 20% ({{ money.rest }} руб.) "
        "в течение 5 рабочих дней после УПД.",
        "Срок поставки: 20 рабочих дней. Гарантия: 3 года.",
        "Курс ЦБ на дату документа. При изменении курса более чем на 3% стоимость подлежит пересчёту.",
        "",
        "{{ company.director_title }} {{ company.name }} ____________ / {{ company.director_short }} /",
        "Заказчик ____________ / {{ client.signer }} /",
    ]
    extras = {
        "supplier_spec": [
            "Спецификация для закупки. Клиенту не отправляется.",
            "{% for row in purchase %}{{ row.name }} — {{ row.qty }} × {{ row.cost }} руб.{% endfor %}",
        ],
        "contractor": [
            "Подрядчик выполняет монтаж по адресу {{ deal.address }}. Стоимость работ {{ money.installation }} руб.",
        ],
        "passport": [
            "Паспорт изделия Medialive. Разрешение {{ screen.resolution }}. Яркость {{ screen.brightness }}.",
        ],
        "guarantee": [
            "Medialive гарантирует поставку и работоспособность экрана в срок, указанный в договоре.",
        ],
    }
    return common + extras.get(kind, [])


def blank_bytes(kind: str) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2)
    style = document.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    for line in _paragraphs(kind):
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def render_docx(template: bytes, context: dict) -> bytes:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "template.docx"
        path.write_bytes(template)
        document = DocxTemplate(str(path))
        document.render(context)
        output = BytesIO()
        document.save(output)
        return output.getvalue()


def docx_to_pdf(docx_bytes: bytes, title: str) -> bytes:
    document = Document(BytesIO(docx_bytes))
    lines = "".join(f"<p>{paragraph.text}</p>" for paragraph in document.paragraphs)
    html = (
        "<!doctype html><html lang='ru'><head><meta charset='utf-8'>"
        f"<title>{title}</title>"
        "<style>body{font-family:DejaVu Sans,sans-serif;font-size:12pt;margin:18mm}</style>"
        f"</head><body><h1>Medialive</h1>{lines}</body></html>"
    )
    return HTML(string=html).write_pdf()
