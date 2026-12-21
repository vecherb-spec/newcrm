from __future__ import annotations

import html
import zipfile
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from uuid import UUID
from xml.sax.saxutils import escape

import qrcode
import qrcode.image.svg
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from weasyprint import HTML

from app.core.config import get_settings
from app.models import Company, Deal, Document, LegalEntity, Quote, StoredFile
from app.services.bootstrap import next_number
from app.services.legal import get_legal_entity
from app.services.money import rub_in_words, vat_split
from app.storage import get_storage

DOC_TYPES = {
    "supply_install_contract": "Договор поставки и монтажа",
    "invoice": "Счёт на оплату",
    "work_act": "Акт выполненных работ",
    "upd": "УПД",
    "waybill": "Товарная накладная",
    "specification": "Спецификация",
    "install_contract": "Договор подряда на монтаж",
    "screen_passport": "Паспорт экрана",
    "warranty_letter": "Гарантийное письмо",
}

INVOICE_SHARE = {"prepay_80": Decimal("0.80"), "rest_20": Decimal("0.20"), "full_100": Decimal("1")}
FILE_PREFIX = {
    "invoice": "Счёт",
    "supply_install_contract": "Договор",
    "work_act": "Акт",
    "upd": "УПД",
    "waybill": "Накладная",
    "specification": "Спецификация",
    "install_contract": "Договор_монтажа",
    "screen_passport": "Паспорт",
    "warranty_letter": "Гарантия",
}


def _money(value: Decimal | float | int | None) -> str:
    amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    return f"{amount:,.2f}".replace(",", " ")


def _dash(value: str | None) -> str:
    return value.strip() if value and str(value).strip() else "—"


def _safe_name(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "._-№" else "_" for ch in value)
    return cleaned.strip("_") or "документ"


def qr_svg(payload: str) -> str:
    image = qrcode.make(payload, image_factory=qrcode.image.svg.SvgPathImage, box_size=4, border=1)
    buffer = BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode("utf-8")


def payment_qr(entity: LegalEntity, amount: Decimal, purpose: str) -> str:
    kopecks = int((amount * 100).quantize(Decimal("1")))
    parts = [
        "ST00012",
        f"Name={entity.title}",
        f"PersonalAcc={entity.bank_account or ''}",
        f"BankName={entity.bank_name or ''}",
        f"BIC={entity.bank_bik or ''}",
        f"CorrespAcc={entity.bank_corr_account or ''}",
        f"PayeeINN={entity.inn or ''}",
        f"Sum={kopecks}",
        f"Purpose={purpose}",
    ]
    if entity.kpp:
        parts.insert(7, f"KPP={entity.kpp}")
    return "|".join(parts)


def _sign_images(brand: bool) -> str:
    if not brand:
        return ""
    roots = [Path("/app/assets/sign"), Path(get_settings().storage_dir) / "sign", Path(__file__).resolve().parents[1] / "assets" / "sign"]
    bits = []
    for root in roots:
        signature = root / "signature.png"
        stamp = root / "stamp.png"
        if signature.is_file():
            bits.append(f'<img src="{signature.as_uri()}" style="height:48px">')
        if stamp.is_file():
            bits.append(f'<img src="{stamp.as_uri()}" style="height:72px">')
        if bits:
            break
    return "".join(bits)


def build_docx(title: str, blocks: list[str], table: list[list[str]] | None = None) -> bytes:
    paragraphs = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>' for line in [title, *blocks]
    )
    table_xml = ""
    if table:
        rows = []
        for row in table:
            cells = "".join(
                f'<w:tc><w:p><w:r><w:t xml:space="preserve">{escape(cell)}</w:t></w:r></w:p></w:tc>' for cell in row
            )
            rows.append(f"<w:tr>{cells}</w:tr>")
        table_xml = (
            '<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/>'
            '<w:tblBorders>'
            '<w:top w:val="single" w:sz="4"/><w:left w:val="single" w:sz="4"/>'
            '<w:bottom w:val="single" w:sz="4"/><w:right w:val="single" w:sz="4"/>'
            '<w:insideH w:val="single" w:sz="4"/><w:insideV w:val="single" w:sz="4"/>'
            "</w:tblBorders></w:tblPr>"
            + "".join(rows)
            + "</w:tbl>"
        )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}{table_xml}<w:sectPr/></w:body></w:document>"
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


def _header(entity: LegalEntity) -> str:
    if not entity.brand:
        return (
            f"<h1>{html.escape(entity.title)}</h1>"
            f"<p>ИНН {_dash(entity.inn)} · ОГРНИП {_dash(entity.ogrn)}</p>"
        )
    return f"""
    <div class="brand">
      <div>
        <div class="logo">MEDIALIVE</div>
        <div class="slogan">/ СОЗДАЕМ ЯРКИЕ ВПЕЧАТЛЕНИЯ!</div>
      </div>
      <div class="brand-meta">{html.escape(entity.phone or "")}<br>{html.escape(entity.email or "")}</div>
    </div>
    """


def _party(title: str, name: str, inn: str | None, kpp: str | None, address: str | None) -> str:
    return (
        f"<p><b>{html.escape(title)}:</b> {html.escape(name)}<br>"
        f"ИНН {_dash(inn)} · КПП {_dash(kpp)}<br>"
        f"Адрес: {html.escape(_dash(address))}</p>"
    )


def _items_table(items: list[dict]) -> str:
    rows = []
    for index, item in enumerate(items, start=1):
        qty = int(item.get("qty") or 1)
        price = item.get("price")
        numeric = isinstance(price, (int, float)) and not isinstance(price, bool)
        amount = Decimal(str(price)) * qty if numeric else Decimal("0")
        rows.append(
            "<tr>"
            f"<td>{index}</td>"
            f"<td>{html.escape(str(item.get('name') or ''))}</td>"
            f"<td>{qty}</td>"
            f"<td>{html.escape(str(item.get('unit') or 'шт'))}</td>"
            f"<td>{_money(price) if numeric else html.escape(str(price))}</td>"
            f"<td>{_money(amount) if numeric else '—'}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>№</th><th>Товары (работы, услуги)</th><th>Кол-во</th>"
        "<th>Ед.</th><th>Цена</th><th>Сумма</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def extra_lines(doc_type: str, ctx: dict) -> list[str]:
    entity: LegalEntity = ctx["entity"]
    buyer = ctx["buyer_name"]
    subject = ctx["subject"]
    if doc_type == "supply_install_contract":
        return [
            f"{entity.title}, именуемое «Поставщик», и {buyer}, именуемый «Покупатель», заключили настоящий договор.",
            "1. Предмет договора. Поставщик обязуется поставить и смонтировать светодиодный экран, а Покупатель — принять и оплатить его.",
            f"2. Комплектация. {subject}",
            "3. Цена договора определяется спецификацией и таблицей позиций. НДС начисляется, если поставщик применяет общую систему.",
            "4. Оплата: предоплата 80% по счёту, оставшиеся 20% в течение 5 рабочих дней после подписания УПД.",
            "5. Срок поставки и монтажа — 20 рабочих дней с даты поступления предоплаты, если стороны не согласовали иное.",
            "6. Гарантия 3 года, включая монтаж, при соблюдении правил эксплуатации.",
            "7. Споры рассматриваются в Арбитражном суде города Москвы.",
        ]
    if doc_type == "install_contract":
        return [
            f"{entity.title} («Подрядчик») и {buyer} («Заказчик») заключили договор подряда на монтаж.",
            f"1. Предмет. Подрядчик выполняет монтаж: {subject}",
            "2. Стоимость работ указана в таблице. Материалы экрана передаются по спецификации.",
            "3. Срок выполнения — по согласованной дате монтажа.",
            "4. Гарантия на монтажные работы — 3 года.",
        ]
    if doc_type == "work_act":
        return [
            "Мы, нижеподписавшиеся, составили настоящий акт о том, что работы выполнены и переданы Заказчику.",
            f"Объект: {subject}",
            "Работы выполнены в полном объёме. Заказчик претензий по объёму, качеству и срокам не имеет.",
        ]
    if doc_type == "upd":
        return [
            "Универсальный передаточный документ. Статус 1: счёт-фактура и передаточный документ (СЧФДОП).",
            f"Продавец: {entity.title}. Покупатель: {buyer}.",
            "Грузоотправитель совпадает с продавцом, грузополучатель — с покупателем, если иное не указано.",
            "Товар (работы, услуги) передан. Документ составлен на одном листе.",
        ]
    if doc_type == "waybill":
        return [
            "Товарная накладная.",
            f"Грузоотправитель: {entity.title}, ИНН {_dash(entity.inn)}.",
            f"Грузополучатель: {buyer}, ИНН {_dash(ctx.get('buyer_inn'))}.",
            "Товар передан по количеству и комплектности. Претензий нет.",
        ]
    if doc_type == "specification":
        return [
            "Спецификация является неотъемлемой частью договора поставки и монтажа.",
            f"Предмет поставки: {subject}",
            "Цены указаны в рублях. Итог без НДС и с НДС приведён ниже.",
        ]
    if doc_type == "warranty_letter":
        return [
            f"{entity.title} гарантирует безотказную работу поставленного оборудования в течение 3 лет, включая монтаж.",
            f"Гарантия распространяется на: {subject}",
            "Гарантия покрывает модули, блоки питания, приёмные карты и контроллер при соблюдении условий эксплуатации.",
            "Гарантийный случай устраняется заменой модуля из ЗИП или ремонтом в согласованный срок.",
        ]
    if doc_type == "screen_passport":
        return [
            "Паспорт изделия.",
            f"Параметры экрана: {subject}",
            "Изготовитель: MEDIALIVE. Страна происхождения: Россия.",
            "Гарантийный срок: 36 месяцев с даты ввода в эксплуатацию, включая монтаж.",
            "Комплектность соответствует спецификации и таблице позиций.",
            "Правила эксплуатации: питание по проекту, вентиляция, запрет механических повреждений модулей.",
        ]
    return []


def render_document_html(ctx: dict) -> str:
    entity: LegalEntity = ctx["entity"]
    css = """
      @page { size: A4; margin: 14mm; }
      body { font-family: 'DejaVu Sans', sans-serif; color: #1c1917; font-size: 11px; }
      .brand { background:#151324; color:#fff; padding:14px 16px; display:flex; justify-content:space-between; }
      .logo { font-size:20px; letter-spacing:.12em; }
      .slogan { color:#867ec3; margin-top:4px; }
      h1 { font-size:18px; margin:14px 0 8px; }
      table { width:100%; border-collapse:collapse; margin:10px 0; }
      th, td { border:1px solid #d6d3d1; padding:5px 6px; text-align:left; vertical-align:top; }
      th { background:#f5f5f4; }
      .bank td { width:25%; }
      .muted { color:#57534e; }
      .sign { margin-top:24px; display:flex; justify-content:space-between; }
    """
    bank = ""
    if ctx["doc_type"] == "invoice":
        bank = f"""
        <table class="bank">
          <tr><td rowspan="2">{html.escape(_dash(entity.bank_name))}<br><span class="muted">Банк получателя</span></td>
              <td>БИК</td><td>{html.escape(_dash(entity.bank_bik))}</td>
              <td rowspan="4" style="text-align:center">{ctx.get("qr_svg") or ""}</td></tr>
          <tr><td>Сч. №</td><td>{html.escape(_dash(entity.bank_corr_account))}</td></tr>
          <tr><td>ИНН {html.escape(_dash(entity.inn))}</td><td>КПП</td><td>{html.escape(_dash(entity.kpp))}</td></tr>
          <tr><td colspan="3">{html.escape(entity.title)}<br>Сч. № {html.escape(_dash(entity.bank_account))}<br><span class="muted">Получатель</span></td></tr>
        </table>
        """
    vat_block = ctx["vat_block"]
    body = f"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><style>{css}</style></head><body>
    {_header(entity)}
    {bank}
    <h1>{html.escape(ctx["title"])}</h1>
    {_party("Поставщик", entity.title, entity.inn, entity.kpp, entity.legal_address)}
    {_party("Покупатель", ctx["buyer_name"], ctx["buyer_inn"], ctx["buyer_kpp"], ctx["buyer_address"])}
    <p>{html.escape(ctx["subject"])}</p>
    {_items_table(ctx["items"])}
    {"".join(f"<p>{html.escape(line)}</p>" for line in extra_lines(ctx["doc_type"], ctx))}
    {vat_block}
    <p><b>Сумма прописью:</b> {html.escape(ctx["words"])}</p>
    <p>{html.escape(ctx["terms"])}</p>
    <div class="sign">
      <div>Руководитель ________________ / {html.escape(_dash(entity.director))} /<br>Главный бухгалтер ________________</div>
      <div>{_sign_images(entity.brand)}</div>
    </div>
    </body></html>"""
    return body


def build_pdf_html(markup: str) -> bytes:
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


def _quote_items(quote: Quote | None, deal: Deal) -> list[dict]:
    if quote and quote.result_data:
        items = list((quote.result_data or {}).get("items") or [])
        if items:
            return items
    amount = Decimal(str((quote.total_without_vat if quote else deal.amount) or 0))
    return [{"name": f"Светодиодный экран {deal.width_mm or '—'}×{deal.height_mm or '—'} мм", "qty": 1, "unit": "шт", "price": float(amount)}]


def _base_without_vat(quote: Quote | None, deal: Deal, items: list[dict]) -> Decimal:
    if quote and quote.total_without_vat:
        return Decimal(str(quote.total_without_vat))
    total = Decimal("0")
    for item in items:
        price = item.get("price")
        if isinstance(price, (int, float)) and not isinstance(price, bool):
            total += Decimal(str(price)) * int(item.get("qty") or 1)
    if total:
        return total
    return Decimal(str(deal.amount or 0))


def document_filename(doc_type: str, number: str, client: str, ext: str) -> str:
    prefix = FILE_PREFIX.get(doc_type, "Документ")
    if doc_type == "invoice":
        return f"Счёт_№_{number}_Medialive_{_safe_name(client)}.{ext}"
    return f"{prefix}_{number}_Medialive_{_safe_name(client)}.{ext}"


async def generate_document(
    session: AsyncSession,
    *,
    deal_id: UUID,
    doc_type: str,
    quote_id: UUID | None = None,
    invoice_kind: str | None = None,
    legal_code: str | None = None,
) -> Document:
    if doc_type not in DOC_TYPES:
        raise ValueError("Неизвестный тип документа")
    deal, quote, company = await _context(session, deal_id, quote_id)
    entity = await get_legal_entity(session, legal_code)
    seq = await next_number(session, "document")
    number = f"ML-{seq:04d}"
    client = company.name if company else (deal.contact.name if deal.contact else "Клиент")
    items = _quote_items(quote, deal)
    base = _base_without_vat(quote, deal, items)
    share = INVOICE_SHARE.get(invoice_kind or "full_100", Decimal("1")) if doc_type == "invoice" else Decimal("1")
    payable_base = (base * share).quantize(Decimal("0.01"))
    taxed = vat_split(payable_base, with_vat=entity.vat_mode == "vat22")
    full = vat_split(base, with_vat=entity.vat_mode == "vat22")
    title = f"{DOC_TYPES[doc_type]} № {number} от {date.today().strftime('%d.%m.%Y')}"
    if entity.vat_mode == "vat22":
        vat_block = (
            f"<p>Итого без НДС: {_money(taxed['without_vat'])} руб.<br>"
            f"НДС 22%: {_money(taxed['vat'])} руб.<br>"
            f"<b>Всего к оплате с НДС 22%: {_money(taxed['with_vat'])} руб.</b></p>"
        )
    else:
        vat_block = f"<p><b>Всего к оплате: {_money(taxed['with_vat'])} руб.</b><br>Без налога (НДС).</p>"
    if doc_type == "invoice" and share != 1:
        vat_block += (
            f"<p>Счёт на {int(share * 100)}% от суммы договора. "
            f"Полная стоимость без НДС {_money(full['without_vat'])} руб., "
            f"с НДС {_money(full['with_vat'])} руб.</p>"
        )
    terms = (
        "Оплата: предоплата 80% по счёту, оставшиеся 20% в течение 5 рабочих дней после подписания УПД. "
        "Срок действия 14 дней. Курс ЦБ РФ, отклонение более 3% пересматривается. Гарантия 3 года, включая монтаж."
    )
    calc = ((quote.result_data or {}).get("calc") if quote else {}) or {}
    size = calc.get("size") or [deal.width_mm, deal.height_mm]
    construction = str(calc.get("construction") or calc.get("mount") or deal.construction or "monolith")
    if "640" in construction:
        construction_label = "кабинетный 640×640"
    elif "cabinet" in construction or "960" in construction:
        construction_label = "кабинетный 960×960"
    elif "frontal" in construction:
        construction_label = "фронтальное обслуживание"
    else:
        construction_label = "монолитный"
    subject = (
        f"Экран {size[0]}×{size[1]} мм, шаг {calc.get('pitch') or deal.pitch or '—'}, "
        f"{'уличный' if (calc.get('env') or deal.env) == 'outdoor' else 'интерьерный'}, "
        f"конструкция {construction_label}."
    )
    qr = ""
    if doc_type == "invoice":
        qr = qr_svg(payment_qr(entity, taxed["with_vat"], f"Оплата по счёту № {number}"))
    ctx = {
        "entity": entity,
        "doc_type": doc_type,
        "title": title,
        "buyer_name": client,
        "buyer_inn": company.inn if company else None,
        "buyer_kpp": company.kpp if company else None,
        "buyer_address": company.legal_address if company else None,
        "subject": subject,
        "items": items,
        "vat_block": vat_block,
        "words": rub_in_words(taxed["with_vat"]),
        "terms": terms,
        "qr_svg": qr,
    }
    markup = render_document_html(ctx)
    pdf = build_pdf_html(markup)
    blocks = [
        title,
        f"Поставщик: {entity.title}, ИНН {_dash(entity.inn)}, КПП {_dash(entity.kpp)}",
        f"Банк: {_dash(entity.bank_name)}, БИК {_dash(entity.bank_bik)}, р/с {_dash(entity.bank_account)}, к/с {_dash(entity.bank_corr_account)}",
        f"Покупатель: {client}, ИНН {_dash(company.inn if company else None)}, КПП {_dash(company.kpp if company else None)}",
        subject,
        *extra_lines(doc_type, {
            "entity": entity,
            "buyer_name": client,
            "buyer_inn": company.inn if company else None,
            "subject": subject,
        }),
        f"Без НДС: {_money(taxed['without_vat'])}",
        f"НДС: {_money(taxed['vat'])}",
        f"Всего: {_money(taxed['with_vat'])}",
        rub_in_words(taxed["with_vat"]),
        terms,
    ]
    table = [["№", "Наименование", "Кол-во", "Ед.", "Цена", "Сумма"]]
    for index, item in enumerate(items, start=1):
        price = item.get("price")
        numeric = isinstance(price, (int, float)) and not isinstance(price, bool)
        qty = int(item.get("qty") or 1)
        table.append(
            [
                str(index),
                str(item.get("name") or ""),
                str(qty),
                str(item.get("unit") or "шт"),
                _money(price) if numeric else str(price),
                _money(Decimal(str(price)) * qty) if numeric else "—",
            ]
        )
    docx = build_docx(title, blocks, table)
    storage = get_storage()
    pdf_name = document_filename(doc_type, number, client, "pdf")
    docx_name = document_filename(doc_type, number, client, "docx")
    pdf_stored = storage.put(f"deals/{deal.id}/documents/{pdf_name}", pdf, "application/pdf")
    docx_stored = storage.put(
        f"deals/{deal.id}/documents/{docx_name}",
        docx,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    pdf_row = StoredFile(
        deal_id=deal.id,
        storage_key=pdf_stored.key,
        filename=pdf_name,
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
        filename=docx_name,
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
        payload={
            "legal_code": entity.code,
            "without_vat": str(taxed["without_vat"]),
            "vat": str(taxed["vat"]),
            "with_vat": str(taxed["with_vat"]),
            "words": rub_in_words(taxed["with_vat"]),
            "html": markup,
            "filename": pdf_name,
        },
    )
    session.add(document)
    await session.flush()
    return document
