from __future__ import annotations

import html
import zipfile
from datetime import date
from decimal import Decimal
from io import BytesIO
from uuid import UUID
from xml.sax.saxutils import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from weasyprint import HTML

from app.models import Company, Deal, Document, Quote, StoredFile
from app.services.bootstrap import next_number
from app.storage import get_storage

DOC_TYPES = {
    "supply_install_contract": "Договор поставки и монтажа",
    "invoice": "Счёт на оплату",
    "work_act": "Акт выполненных работ",
    "upd": "УПД",
    "specification": "Спецификация",
    "install_contract": "Договор подряда на монтаж",
    "screen_passport": "Паспорт экрана",
    "warranty_letter": "Гарантийное письмо",
}

INVOICE_SHARE = {"prepay_80": Decimal("0.80"), "rest_20": Decimal("0.20"), "full_100": Decimal("1")}


def _money(value: Decimal | float | int | None) -> str:
    amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    return f"{amount:,.2f}".replace(",", " ")


def build_docx(title: str, lines: list[str]) -> bytes:
    paragraphs = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(line)}</w:t></w:r></w:p>" for line in [title, *lines])
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}<w:sectPr/></w:body></w:document>"
    )
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        archive.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
        )
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


def build_pdf(title: str, lines: list[str]) -> bytes:
    body = "".join(f"<p>{html.escape(line)}</p>" for line in lines)
    markup = f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
    <style>
      @page {{ size: A4; margin: 18mm; }}
      body {{ font-family: 'DejaVu Sans', sans-serif; color: #1c1917; font-size: 12px; }}
      h1 {{ font-size: 20px; margin: 0 0 12px; }}
      p {{ margin: 0 0 6px; }}
    </style></head><body><h1>{html.escape(title)}</h1>{body}</body></html>"""
    return HTML(string=markup).write_pdf()


async def _context(session: AsyncSession, deal_id: UUID, quote_id: UUID | None) -> tuple[Deal, Quote | None, Company | None]:
    deal = await session.scalar(select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == deal_id))
    if deal is None:
        raise ValueError("Сделка не найдена")
    quote = None
    if quote_id:
        quote = await session.get(Quote, quote_id)
    if quote is None:
        quote = await session.scalar(select(Quote).where(Quote.deal_id == deal.id, Quote.is_current.is_(True)))
    return deal, quote, deal.company


def _lines(doc_type: str, deal: Deal, quote: Quote | None, company: Company | None, invoice_kind: str | None, number: str) -> list[str]:
    client = company.name if company else (deal.contact.name if deal.contact else deal.title)
    inn = company.inn if company and company.inn else "—"
    total = Decimal(str(quote.total_with_vat if quote else deal.amount or 0))
    without_vat = Decimal(str(quote.total_without_vat if quote else deal.amount or 0))
    share = INVOICE_SHARE.get(invoice_kind or "full_100", Decimal("1"))
    payable = (total * share).quantize(Decimal("0.01"))
    screen = f"{deal.width_mm or '—'}×{deal.height_mm or '—'} мм, шаг {deal.pitch or '—'}, {'улица' if deal.env == 'outdoor' else 'интерьер'}"
    lines = [
        f"Номер: {number}",
        f"Дата: {date.today().isoformat()}",
        "Поставщик: Medialive",
        f"Покупатель: {client}",
        f"ИНН покупателя: {inn}",
        f"КПП: {company.kpp if company and company.kpp else '—'}",
        f"Объект: {deal.title}",
        f"Экран: {screen}",
        f"КП: {quote.number if quote else 'не выбрано'}",
        f"Сумма без НДС: {_money(without_vat)} руб.",
        f"Сумма с НДС 22%: {_money(total)} руб.",
        "Оплата: 80% аванс, 20% в течение 5 рабочих дней после УПД.",
        "Срок действия условий: 14 дней. Валюта оборудования — USD по курсу ЦБ на день оплаты, отклонение курса более 3% пересматривается.",
    ]
    if doc_type == "invoice":
        label = {"prepay_80": "аванс 80%", "rest_20": "доплата 20%", "full_100": "100%"}.get(invoice_kind or "full_100", "100%")
        lines.append(f"К оплате ({label}): {_money(payable)} руб.")
    if doc_type in {"work_act", "upd"}:
        lines.append("Работы и поставка выполнены, претензий по объёму стороны не имеют.")
    if doc_type == "warranty_letter":
        lines.append("Гарантия на экран: 24 месяца с даты ввода в эксплуатацию.")
    if doc_type == "screen_passport":
        lines.append("Паспорт хранится в папке проекта вместе с конфигурацией и прошивкой.")
    if doc_type == "specification" and quote:
        lines.append(f"Закупка экрана без НДС: {_money(quote.purchase_rub)} руб.")
        lines.append(f"Каркас: {_money(quote.frame_cost_rub)} руб.")
    return lines


async def generate_document(
    session: AsyncSession,
    *,
    deal_id: UUID,
    doc_type: str,
    quote_id: UUID | None = None,
    invoice_kind: str | None = None,
) -> Document:
    if doc_type not in DOC_TYPES:
        raise ValueError("Неизвестный тип документа")
    deal, quote, company = await _context(session, deal_id, quote_id)
    seq = await next_number(session, "document")
    number = f"ML-{seq:04d}"
    title = f"{DOC_TYPES[doc_type]} {number}"
    lines = _lines(doc_type, deal, quote, company, invoice_kind, number)
    pdf = build_pdf(title, lines)
    docx = build_docx(title, lines)
    storage = get_storage()
    pdf_key = f"deals/{deal.id}/documents/{number}.pdf"
    docx_key = f"deals/{deal.id}/documents/{number}.docx"
    pdf_stored = storage.put(pdf_key, pdf, "application/pdf")
    docx_stored = storage.put(
        docx_key,
        docx,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    pdf_row = StoredFile(
        deal_id=deal.id,
        storage_key=pdf_stored.key,
        filename=f"{number}.pdf",
        content_type="application/pdf",
        size=pdf_stored.size,
        sha256=pdf_stored.sha256,
        kind="document",
        folder="documents",
        doc_class=doc_type,
    )
    docx_row = StoredFile(
        deal_id=deal.id,
        storage_key=docx_stored.key,
        filename=f"{number}.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        size=docx_stored.size,
        sha256=docx_stored.sha256,
        kind="document",
        folder="documents",
        doc_class=doc_type,
    )
    session.add_all([pdf_row, docx_row])
    await session.flush()
    document = Document(
        deal_id=deal.id,
        quote_id=quote.id if quote else None,
        doc_type=doc_type,
        number=number,
        title=title,
        status="draft",
        invoice_kind=invoice_kind,
        pdf_file_id=pdf_row.id,
        docx_file_id=docx_row.id,
        edo_status="draft",
        payload={"lines": lines},
    )
    session.add(document)
    await session.flush()
    return document
