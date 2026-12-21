import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.db import get_session
from app.events import publish
from app.models import (
    AssistantMessage,
    AuditLog,
    BackupRun,
    CashAccount,
    CashflowEntry,
    Company,
    Contact,
    Deal,
    DealExpense,
    DeliveryEvent,
    Document,
    Installation,
    InstallationCrew,
    InstallationExpense,
    Invoice,
    LegalEntity,
    Notification,
    PipelineStage,
    Quote,
    ServiceAsset,
    ServiceTicket,
    StockMovement,
    StoredFile,
    Supplier,
    SupplierOrder,
    User,
    WarehouseItem,
)
from app.phones import normalize_phone
from app.serialize import deal_card
from app.services.archive import project_archive
from app.services.audit import write_audit
from app.services.bootstrap import next_number
from app.services.cbr import refresh_cbr_rate
from app.services.classify import classify_attachment, parse_requisites
from app.services.documents import DOC_TYPES, generate_document
from app.services.finance import VAT, deal_pnl, deals_pnl
from app.services.installs import DELIVERY_STATUSES, INSTALL_STATUSES, add_install_expense, complete_installation, refresh_overdue
from app.services.legal import ensure_legal_entities, entity_dict
from app.services.messages import ingest_message
from app.services.notify import notify

router = APIRouter(prefix="/api", tags=["modules"], dependencies=[Depends(current_user)])
assistant_bot_router = APIRouter(prefix="/api/assistant", tags=["assistant-bot"])


class LeadIn(BaseModel):
    title: str
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    company_name: str | None = None
    inn: str | None = None
    env: str = "indoor"
    width_mm: int | None = None
    height_mm: int | None = None
    source: str = "manual"


class DocumentIn(BaseModel):
    deal_id: UUID
    doc_type: str
    quote_id: UUID | None = None
    invoice_kind: str | None = "full_100"
    legal_code: str | None = "medialive"


class SendIn(BaseModel):
    channel: str


class SupplierIn(BaseModel):
    name: str
    inn: str | None = None
    kpp: str | None = None
    bank_account: str | None = None
    bank_bik: str | None = None
    phone: str | None = None
    email: str | None = None


class ReceiptIn(BaseModel):
    supplier_id: UUID
    name: str
    category: str = "module"
    sku: str | None = None
    qty: float
    batch: str | None = None
    pitch: float | None = None
    hz: int | None = None
    deal_id: UUID | None = None
    invoice_number: str | None = None
    amount: float | None = None


class ShipIn(BaseModel):
    item_id: UUID
    qty: float
    deal_id: UUID
    comment: str | None = None


class InstallIn(BaseModel):
    deal_id: UUID
    title: str
    address: str | None = None
    scheduled_on: date | None = None
    frame_note: str | None = None
    status: str | None = None


class CrewIn(BaseModel):
    name: str
    role: str = "монтажник"
    phone: str | None = None


class DeliveryIn(BaseModel):
    status: str
    comment: str | None = None
    geo: str | None = None


class ExpenseIn(BaseModel):
    title: str
    amount: float
    category: str = "installation"
    with_vat: bool = True
    place: str | None = None
    receipt_file_id: UUID | None = None


class TicketIn(BaseModel):
    title: str
    kind: str = "warranty"
    body: str | None = None


class AssistantIn(BaseModel):
    body: str


def _document(row: Document) -> dict:
    return {
        "id": str(row.id),
        "deal_id": str(row.deal_id),
        "quote_id": str(row.quote_id) if row.quote_id else None,
        "doc_type": row.doc_type,
        "type_title": DOC_TYPES.get(row.doc_type, row.doc_type),
        "number": row.number,
        "title": row.title,
        "status": row.status,
        "invoice_kind": row.invoice_kind,
        "edo_status": row.edo_status,
        "pdf_file_id": str(row.pdf_file_id) if row.pdf_file_id else None,
        "docx_file_id": str(row.docx_file_id) if row.docx_file_id else None,
        "without_vat": (row.payload or {}).get("without_vat"),
        "with_vat": (row.payload or {}).get("with_vat"),
        "words": (row.payload or {}).get("words"),
        "filename": (row.payload or {}).get("filename"),
    }


@router.get("/leads")
async def list_leads(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (
        await session.scalars(
            select(Deal)
            .options(selectinload(Deal.company), selectinload(Deal.contact))
            .where(Deal.kind == "lead", Deal.lead_status != "converted")
            .order_by(Deal.updated_at.desc())
        )
    ).all()
    return [deal_card(row) for row in rows]


@router.post("/leads")
async def create_lead(payload: LeadIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    company = None
    if payload.company_name or payload.inn:
        company = Company(name=payload.company_name or payload.title, inn=payload.inn)
        session.add(company)
        await session.flush()
    contact = None
    if payload.contact_name or payload.contact_phone or payload.contact_email:
        contact = Contact(
            company_id=company.id if company else None,
            name=payload.contact_name or payload.title,
            phone=payload.contact_phone,
            normalized_phone=normalize_phone(payload.contact_phone),
            email=payload.contact_email,
        )
        session.add(contact)
        await session.flush()
    lead = Deal(
        title=payload.title,
        stage_code="NEW_LEAD",
        source=payload.source,
        kind="lead",
        lead_status="new",
        company_id=company.id if company else None,
        contact_id=contact.id if contact else None,
        responsible_user_id=user.id,
        env=payload.env,
        construction="monolith",
        placement="wall",
        width_mm=payload.width_mm or 3840,
        height_mm=payload.height_mm or 2080,
        pitch=Decimal("2.5"),
    )
    session.add(lead)
    await session.flush()
    await notify(session, kind="new_lead", title="Новый лид", body=lead.title, deal_id=lead.id)
    await write_audit(session, entity="lead", entity_id=lead.id, action="create", detail=lead.title, user=user)
    await session.commit()
    lead = await session.scalar(select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == lead.id))
    return deal_card(lead)


@router.post("/leads/{lead_id}/convert")
async def convert_lead(lead_id: UUID, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    lead = await session.scalar(select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == lead_id))
    if lead is None or lead.kind != "lead":
        raise HTTPException(404, "Лид не найден")
    lead.kind = "deal"
    lead.lead_status = "converted"
    lead.converted_at = datetime.now(UTC)
    lead.stage_code = "QUALIFICATION"
    await ingest_message(
        session,
        channel="system",
        external_message_id=f"convert:{lead.id}:{datetime.now(UTC).timestamp()}",
        direction="out",
        body="Лид переведён в сделку. Переписка, файлы и КП сохранены.",
        deal_id=lead.id,
        sender_name=user.full_name,
    )
    await write_audit(session, entity="lead", entity_id=lead.id, action="convert", detail="Переведён в сделку", user=user)
    await session.commit()
    lead = await session.scalar(select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == lead_id))
    return deal_card(lead)


@router.get("/documents")
async def list_documents(deal_id: UUID | None = None, session: AsyncSession = Depends(get_session)) -> list[dict]:
    stmt = select(Document).order_by(Document.created_at.desc())
    if deal_id:
        stmt = stmt.where(Document.deal_id == deal_id)
    return [_document(row) for row in (await session.scalars(stmt)).all()]


@router.get("/documents/types")
async def document_types() -> list[dict]:
    return [{"code": code, "title": title} for code, title in DOC_TYPES.items()]


@router.post("/documents")
async def create_document(payload: DocumentIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    try:
        document = await generate_document(
            session,
            deal_id=payload.deal_id,
            doc_type=payload.doc_type,
            quote_id=payload.quote_id,
            invoice_kind=payload.invoice_kind,
            legal_code=payload.legal_code,
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    await write_audit(session, entity="document", entity_id=document.id, action="create", detail=document.title, user=user)
    await session.commit()
    return _document(document)


@router.post("/documents/{document_id}/send")
async def send_document(document_id: UUID, payload: SendIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Документ не найден")
    deal = await session.get(Deal, document.deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    channel = payload.channel
    if channel == "edo":
        document.edo_status = "sent_edo"
        document.status = "sent_edo"
        note = "Отправлен в ЭДО"
        if not get_settings().diadoc_token:
            note = "Отправлен в ЭДО. Диадок не настроен, статус ведётся в CRM."
        document.payload = {**(document.payload or {}), "edo_note": note}
    elif channel in {"email", "telegram", "max", "note"}:
        body = f"Направляем документ {document.title}."
        stored = await session.get(StoredFile, document.pdf_file_id) if document.pdf_file_id else None
        if channel == "email":
            from app.integrations.mail import YandexMailbox
            from app.storage import get_storage

            contact = await session.get(Contact, deal.contact_id) if deal.contact_id else None
            if contact is None or not contact.email:
                raise HTTPException(422, "У контакта нет email")
            if not get_settings().yandex_app_password:
                raise HTTPException(422, "Почта не настроена")
            attachments = []
            if stored is not None:
                attachments.append((stored.filename, get_storage().get(stored.storage_key), stored.content_type or "application/pdf"))
            await asyncio.to_thread(
                YandexMailbox().send_smtp,
                to_addr=contact.email,
                subject=document.title,
                body=body,
                attachments=attachments,
            )
        elif channel in {"telegram", "max"}:
            from app.integrations.bridges import BridgeError, send_bridge_message

            chat_id = deal.max_chat_id if channel == "max" else deal.telegram_chat_id
            if not chat_id:
                raise HTTPException(422, "У сделки нет идентификатора чата")
            file_path = None
            if stored is not None:
                file_path = str(Path(get_settings().storage_dir) / stored.storage_key)
            try:
                await send_bridge_message(channel, chat_id, body, file_path=file_path)
            except BridgeError as error:
                raise HTTPException(502, str(error)) from error
        await ingest_message(
            session,
            channel="system" if channel == "note" else channel,
            external_message_id=f"doc:{document.id}:{channel}:{datetime.now(UTC).timestamp()}",
            direction="out",
            body=body,
            deal_id=deal.id,
            sender_name=user.full_name,
            file_id=document.pdf_file_id,
        )
        document.status = "sent"
    else:
        raise HTTPException(422, "Неизвестный канал")
    await write_audit(session, entity="document", entity_id=document.id, action="send", detail=channel, user=user)
    await session.commit()
    return _document(document)


@router.post("/documents/{document_id}/edo-status")
async def edo_status(document_id: UUID, status: str, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    if status not in {"draft", "sent_edo", "signed", "rejected"}:
        raise HTTPException(422, "Неизвестный статус ЭДО")
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Документ не найден")
    document.edo_status = status
    document.status = status
    await write_audit(session, entity="document", entity_id=document.id, action="edo", detail=status, user=user)
    await session.commit()
    return _document(document)


@router.post("/deals/{deal_id}/files/{file_id}/classify")
async def classify_file(deal_id: UUID, file_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    row = await session.get(StoredFile, file_id)
    if row is None or row.deal_id != deal_id:
        raise HTTPException(404, "Файл не найден")
    row.doc_class = classify_attachment(row.filename)
    folder = {"config": "configs", "firmware": "firmware", "photo": "photos", "drawing": "manuals"}.get(row.doc_class, "documents")
    row.folder = folder
    parsed = {}
    if row.doc_class == "company_card":
        try:
            from app.storage import get_storage

            text = get_storage().get(row.storage_key).decode("utf-8", errors="ignore")
        except Exception:
            text = row.filename
        parsed = parse_requisites(text)
        deal = await session.scalar(select(Deal).options(selectinload(Deal.company)).where(Deal.id == deal_id))
        if deal and parsed:
            if deal.company is None:
                deal.company = Company(name=parsed.get("name") or deal.title)
                session.add(deal.company)
                await session.flush()
                deal.company_id = deal.company.id
            for key, value in parsed.items():
                if hasattr(deal.company, key):
                    setattr(deal.company, key, value)
    await session.commit()
    return {"id": str(row.id), "doc_class": row.doc_class, "folder": row.folder, "requisites": parsed}


@router.post("/deals/{deal_id}/requisites/parse")
async def parse_deal_requisites(deal_id: UUID, payload: dict, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    parsed = parse_requisites(str(payload.get("text") or ""))
    if not parsed:
        raise HTTPException(422, "Реквизиты не найдены")
    deal = await session.scalar(select(Deal).options(selectinload(Deal.company)).where(Deal.id == deal_id))
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    if deal.company is None:
        deal.company = Company(name=parsed.get("name") or deal.title)
        session.add(deal.company)
        await session.flush()
        deal.company_id = deal.company.id
    for key, value in parsed.items():
        if hasattr(deal.company, key):
            setattr(deal.company, key, value)
    await write_audit(session, entity="company", entity_id=deal.company.id, action="requisites", detail=parsed.get("inn"), user=user)
    await session.commit()
    return parsed


@router.get("/deals/{deal_id}/archive")
async def archive(deal_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    deal = await session.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    return await project_archive(session, deal_id)


@router.get("/deals/{deal_id}/expenses")
async def deal_expenses(deal_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    deal = await session.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    return await deal_pnl(session, deal)


@router.post("/deals/{deal_id}/expenses")
async def add_deal_expense(deal_id: UUID, payload: ExpenseIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    deal = await session.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    amount = Decimal(str(payload.amount))
    vat = (amount * Decimal("22") / Decimal("122")).quantize(Decimal("0.01")) if payload.with_vat else Decimal("0")
    row = DealExpense(
        deal_id=deal.id,
        category=payload.category,
        title=payload.title,
        amount=amount,
        with_vat=payload.with_vat,
        vat_amount=vat,
        receipt_file_id=payload.receipt_file_id,
        source="manual",
    )
    session.add(row)
    await write_audit(session, entity="deal", entity_id=deal.id, action="expense", detail=payload.title, user=user)
    await session.commit()
    return await deal_pnl(session, deal)


@router.get("/suppliers")
async def suppliers(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(Supplier).order_by(Supplier.name))).all()
    result = []
    for row in rows:
        payments = (
            await session.scalars(select(CashflowEntry).where(or_(CashflowEntry.supplier_id == row.id, CashflowEntry.inn == row.inn)))
        ).all()
        result.append(
            {
                "id": str(row.id),
                "name": row.name,
                "inn": row.inn,
                "kpp": row.kpp,
                "bank_account": row.bank_account,
                "phone": row.phone,
                "email": row.email,
                "paid_out": float(sum((item.amount for item in payments if item.direction == "out"), Decimal("0"))),
            }
        )
    return result


@router.post("/suppliers")
async def create_supplier(payload: SupplierIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    row = Supplier(**payload.model_dump())
    session.add(row)
    await session.flush()
    await write_audit(session, entity="supplier", entity_id=row.id, action="create", detail=row.name, user=user)
    await session.commit()
    return {"id": str(row.id), "name": row.name, "inn": row.inn}


@router.get("/warehouse")
async def warehouse(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(WarehouseItem).order_by(WarehouseItem.name))).all()
    return [
        {
            "id": str(row.id),
            "sku": row.sku,
            "name": row.name,
            "category": row.category,
            "batch": row.batch,
            "pitch": float(row.pitch) if row.pitch is not None else None,
            "hz": row.hz,
            "qty_on_hand": float(row.qty_on_hand),
            "qty_reserved": float(row.qty_reserved),
            "deal_id": str(row.deal_id) if row.deal_id else None,
            "supplier_id": str(row.supplier_id) if row.supplier_id else None,
        }
        for row in rows
    ]


@router.post("/warehouse/receipts")
async def receive_stock(payload: ReceiptIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    supplier = await session.get(Supplier, payload.supplier_id)
    if supplier is None:
        raise HTTPException(404, "Поставщик не найден")
    qty = Decimal(str(payload.qty))
    item = WarehouseItem(
        sku=payload.sku or payload.name,
        name=payload.name,
        category=payload.category,
        pitch=Decimal(str(payload.pitch)) if payload.pitch is not None else None,
        hz=payload.hz,
        batch=payload.batch,
        qty_on_hand=qty,
        qty_reserved=Decimal("0"),
        deal_id=payload.deal_id,
        supplier_id=supplier.id,
    )
    session.add(item)
    await session.flush()
    order = None
    if payload.invoice_number or payload.amount:
        order = SupplierOrder(
            supplier_id=supplier.id,
            deal_id=payload.deal_id,
            number=payload.invoice_number or f"ЗК-{await next_number(session, 'supplier_order'):04d}",
            status="received",
            amount=Decimal(str(payload.amount or 0)),
            invoice_number=payload.invoice_number,
            paid=False,
        )
        session.add(order)
        await session.flush()
    session.add(
        StockMovement(
            item_id=item.id,
            supplier_id=supplier.id,
            deal_id=payload.deal_id,
            order_id=order.id if order else None,
            direction="in",
            qty=qty,
            batch=payload.batch,
            comment="Приход на склад",
        )
    )
    if payload.amount:
        session.add(
            CashflowEntry(
                deal_id=payload.deal_id,
                supplier_id=supplier.id,
                direction="out",
                amount=Decimal(str(payload.amount)),
                occurred_on=date.today(),
                purpose=f"Закупка {payload.name}",
                counterparty=supplier.name,
                inn=supplier.inn,
                source="warehouse",
            )
        )
    await write_audit(session, entity="warehouse", entity_id=item.id, action="receipt", detail=payload.name, user=user)
    await session.commit()
    return {"id": str(item.id), "qty_on_hand": float(item.qty_on_hand), "batch": item.batch}


@router.post("/warehouse/ship")
async def ship_stock(payload: ShipIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    item = await session.get(WarehouseItem, payload.item_id)
    if item is None:
        raise HTTPException(404, "Позиция не найдена")
    qty = Decimal(str(payload.qty))
    if item.qty_on_hand < qty:
        raise HTTPException(422, "Недостаточно остатка")
    item.qty_on_hand -= qty
    item.deal_id = payload.deal_id
    session.add(
        StockMovement(
            item_id=item.id,
            supplier_id=item.supplier_id,
            deal_id=payload.deal_id,
            direction="out",
            qty=qty,
            batch=item.batch,
            comment=payload.comment or "Отгрузка на сделку",
        )
    )
    await write_audit(session, entity="warehouse", entity_id=item.id, action="ship", detail=str(payload.deal_id), user=user)
    await session.commit()
    return {"id": str(item.id), "qty_on_hand": float(item.qty_on_hand), "batch": item.batch, "deal_id": str(item.deal_id)}


@router.get("/installations")
async def installations(session: AsyncSession = Depends(get_session)) -> list[dict]:
    await refresh_overdue(session)
    await session.commit()
    rows = (await session.scalars(select(Installation).order_by(Installation.scheduled_on.nulls_last()))).all()
    return [_installation(row) for row in rows]


def _installation(row: Installation) -> dict:
    return {
        "id": str(row.id),
        "deal_id": str(row.deal_id),
        "title": row.title,
        "address": row.address,
        "scheduled_on": row.scheduled_on.isoformat() if row.scheduled_on else None,
        "status": row.status,
        "delivery_status": row.delivery_status,
        "frame_note": row.frame_note,
    }


@router.post("/installations")
async def create_installation(payload: InstallIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    deal = await session.get(Deal, payload.deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    row = Installation(
        deal_id=deal.id,
        title=payload.title,
        address=payload.address,
        scheduled_on=payload.scheduled_on,
        status=payload.status or ("waiting_date" if payload.scheduled_on is None else "created"),
        delivery_status="waiting",
        frame_note=payload.frame_note,
    )
    session.add(row)
    await session.flush()
    await write_audit(session, entity="installation", entity_id=row.id, action="create", detail=row.title, user=user)
    await session.commit()
    return _installation(row)


@router.get("/installations/{installation_id}")
async def installation_card(installation_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    row = await session.get(Installation, installation_id)
    if row is None:
        raise HTTPException(404, "Монтаж не найден")
    crew = (await session.scalars(select(InstallationCrew).where(InstallationCrew.installation_id == row.id))).all()
    delivery = (await session.scalars(select(DeliveryEvent).where(DeliveryEvent.installation_id == row.id).order_by(DeliveryEvent.occurred_at))).all()
    quote = await session.scalar(select(Quote).where(Quote.deal_id == row.deal_id, Quote.is_current.is_(True)))
    stock = (await session.scalars(select(WarehouseItem).where(WarehouseItem.deal_id == row.deal_id))).all()
    data = _installation(row)
    data["crew"] = [{"id": str(item.id), "name": item.name, "role": item.role, "phone": item.phone} for item in crew]
    data["delivery"] = [
        {"status": item.status, "comment": item.comment, "geo": item.geo, "occurred_at": item.occurred_at.isoformat() if item.occurred_at else None}
        for item in delivery
    ]
    data["parts"] = [{"name": item.name, "batch": item.batch, "qty": float(item.qty_on_hand)} for item in stock]
    data["quote_parts"] = ((quote.result_data or {}).get("calc") if quote else {}) or {}
    expenses = (await session.scalars(select(InstallationExpense).where(InstallationExpense.installation_id == row.id))).all()
    data["expenses"] = [
        {"id": str(item.id), "title": item.title, "amount": float(item.amount), "category": item.category, "place": item.place}
        for item in expenses
    ]
    files = (await session.scalars(select(StoredFile).where(StoredFile.deal_id == row.deal_id))).all()
    data["files"] = [{"id": str(item.id), "filename": item.filename, "folder": item.folder, "doc_class": item.doc_class} for item in files]
    return data


@router.post("/installations/{installation_id}/crew")
async def add_crew(installation_id: UUID, payload: CrewIn, session: AsyncSession = Depends(get_session)) -> dict:
    row = await session.get(Installation, installation_id)
    if row is None:
        raise HTTPException(404, "Монтаж не найден")
    member = InstallationCrew(installation_id=row.id, name=payload.name, role=payload.role, phone=payload.phone)
    session.add(member)
    await session.commit()
    return {"id": str(member.id), "name": member.name}


@router.post("/installations/{installation_id}/status")
async def set_install_status(installation_id: UUID, status: str, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    if status not in INSTALL_STATUSES:
        raise HTTPException(422, "Неизвестный статус монтажа")
    from app.services.installs import STATUS_ALIASES

    status = STATUS_ALIASES.get(status, status)
    row = await session.get(Installation, installation_id)
    if row is None:
        raise HTTPException(404, "Монтаж не найден")
    row.status = status
    asset = None
    if status == "completed":
        asset = await complete_installation(session, row)
    await write_audit(session, entity="installation", entity_id=row.id, action="status", detail=status, user=user)
    await session.commit()
    data = _installation(row)
    if asset:
        data["service_asset_id"] = str(asset.id)
    return data


@router.post("/installations/{installation_id}/delivery")
async def set_delivery(installation_id: UUID, payload: DeliveryIn, session: AsyncSession = Depends(get_session)) -> dict:
    if payload.status not in DELIVERY_STATUSES:
        raise HTTPException(422, "Неизвестный статус доставки")
    row = await session.get(Installation, installation_id)
    if row is None:
        raise HTTPException(404, "Монтаж не найден")
    row.delivery_status = payload.status
    session.add(DeliveryEvent(installation_id=row.id, status=payload.status, comment=payload.comment, geo=payload.geo, occurred_at=datetime.now(UTC)))
    await session.commit()
    return _installation(row)


@router.post("/installations/{installation_id}/expenses")
async def install_expense(installation_id: UUID, payload: ExpenseIn, session: AsyncSession = Depends(get_session)) -> dict:
    row = await session.get(Installation, installation_id)
    if row is None:
        raise HTTPException(404, "Монтаж не найден")
    expense = await add_install_expense(
        session,
        row,
        title=payload.title,
        amount=Decimal(str(payload.amount)),
        category=payload.category,
        with_vat=payload.with_vat,
        place=payload.place,
        receipt_file_id=payload.receipt_file_id,
    )
    await session.commit()
    deal = await session.get(Deal, row.deal_id)
    pnl = await deal_pnl(session, deal)
    return {"id": str(expense.id), "pnl": pnl}


@router.get("/service")
async def service_assets(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(ServiceAsset).order_by(ServiceAsset.commissioned_on.desc()))).all()
    result = []
    for row in rows:
        stock = 0
        if row.batch:
            stock = int(
                await session.scalar(
                    select(func.coalesce(func.sum(WarehouseItem.qty_on_hand), 0)).where(WarehouseItem.batch == row.batch)
                )
                or 0
            )
        result.append(
            {
                "id": str(row.id),
                "deal_id": str(row.deal_id),
                "client_name": row.client_name,
                "site": row.site,
                "screen_model": row.screen_model,
                "width_mm": row.width_mm,
                "height_mm": row.height_mm,
                "commissioned_on": row.commissioned_on.isoformat() if row.commissioned_on else None,
                "warranty_until": row.warranty_until.isoformat() if row.warranty_until else None,
                "serials": row.serials,
                "batch": row.batch,
                "modules_installed": row.modules_installed,
                "spare_required": row.spare_required,
                "batch_stock": stock,
            }
        )
    return result


@router.post("/service/{asset_id}/tickets")
async def create_ticket(asset_id: UUID, payload: TicketIn, session: AsyncSession = Depends(get_session)) -> dict:
    asset = await session.get(ServiceAsset, asset_id)
    if asset is None:
        raise HTTPException(404, "Объект сервиса не найден")
    ticket = ServiceTicket(asset_id=asset.id, deal_id=asset.deal_id, kind=payload.kind, title=payload.title, body=payload.body, status="open")
    session.add(ticket)
    await session.commit()
    return {"id": str(ticket.id), "title": ticket.title, "status": ticket.status}


@router.get("/service/{asset_id}/tickets")
async def list_tickets(asset_id: UUID, session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(ServiceTicket).where(ServiceTicket.asset_id == asset_id))).all()
    return [{"id": str(row.id), "title": row.title, "kind": row.kind, "status": row.status, "body": row.body} for row in rows]


class TicketStatusIn(BaseModel):
    status: str
    body: str | None = None
    spare_qty: int | None = None


@router.post("/service/tickets/{ticket_id}/status")
async def ticket_status(ticket_id: UUID, payload: TicketStatusIn, session: AsyncSession = Depends(get_session)) -> dict:
    ticket = await session.get(ServiceTicket, ticket_id)
    if ticket is None:
        raise HTTPException(404, "Заявка не найдена")
    ticket.status = payload.status
    if payload.body:
        ticket.body = payload.body
    if payload.spare_qty:
        asset = await session.get(ServiceAsset, ticket.asset_id)
        if asset and asset.batch:
            item = await session.scalar(
                select(WarehouseItem).where(WarehouseItem.batch == asset.batch, WarehouseItem.qty_on_hand > 0).order_by(WarehouseItem.qty_on_hand.desc())
            )
            if item is None or item.qty_on_hand < payload.spare_qty:
                raise HTTPException(422, "Недостаточно модулей ЗИП на складе")
            item.qty_on_hand -= payload.spare_qty
            session.add(
                StockMovement(
                    item_id=item.id,
                    deal_id=ticket.deal_id,
                    direction="out",
                    qty=payload.spare_qty,
                    batch=item.batch,
                    comment=f"Списание по заявке {ticket.title}",
                )
            )
    await session.commit()
    return {"id": str(ticket.id), "status": ticket.status}


async def _account_balances(session: AsyncSession) -> list[dict]:
    await ensure_legal_entities(session)
    accounts = (await session.scalars(select(CashAccount).order_by(CashAccount.name))).all()
    cash = (await session.scalars(select(CashflowEntry))).all()
    default_id = accounts[0].id if accounts else None
    result = []
    tbank_live = None
    settings = get_settings()
    if settings.tbank_token:
        try:
            from app.integrations.tbank import TBankClient

            client = TBankClient()
            statement = await client.statement(date.today().replace(day=1), date.today())
            tbank_live = sum((Decimal(str(item.get("amount") or item.get("operationAmount") or 0)) for item in statement), Decimal("0"))
        except Exception:
            tbank_live = None
    for account in accounts:
        related = [row for row in cash if row.account_id == account.id or (row.account_id is None and account.id == default_id)]
        incoming = sum((row.amount for row in related if row.direction == "in"), Decimal("0"))
        outgoing = sum((row.amount for row in related if row.direction == "out"), Decimal("0"))
        balance = Decimal(str(account.opening_balance or 0)) + incoming - outgoing
        result.append(
            {
                "id": str(account.id),
                "name": account.name,
                "legal_code": account.legal_code,
                "bank_name": account.bank_name,
                "account_number": account.account_number,
                "opening_balance": float(account.opening_balance or 0),
                "balance": float(balance),
                "source": "tbank" if account.source == "tbank" and tbank_live is not None else account.source,
                "tbank_period_delta": float(tbank_live) if account.source == "tbank" and tbank_live is not None else None,
            }
        )
    return result


@router.get("/dashboard")
async def dashboard(session: AsyncSession = Depends(get_session)) -> dict:
    cash = (await session.scalars(select(CashflowEntry))).all()
    turnover = sum((row.amount for row in cash if row.direction == "in"), Decimal("0"))
    deals = list((await session.scalars(select(Deal).where(Deal.kind == "deal"))).all())
    revenue = sum((Decimal(str(deal.amount or 0)) for deal in deals), Decimal("0"))
    invoices = (await session.scalars(select(Invoice).where(Invoice.status != "paid"))).all()
    receivable = sum((Decimal(str(item.amount)) for item in invoices), Decimal("0"))
    profits = await deals_pnl(session, deals)
    net = sum((Decimal(str(item["net_profit"])) for item in profits), Decimal("0"))
    leads_total = await session.scalar(select(func.count()).select_from(Deal).where(Deal.kind == "lead"))
    leads = await session.scalar(select(func.count()).select_from(Deal).where(Deal.kind == "lead", Deal.lead_status != "converted"))
    converted = await session.scalar(select(func.count()).select_from(Deal).where(Deal.kind == "deal", Deal.converted_at.is_not(None)))
    active_deals = await session.scalar(
        select(func.count()).select_from(Deal).where(Deal.kind == "deal", Deal.stage_code.notin_(["CLOSED_WON", "CLOSED_LOST"]))
    )
    installs = await session.scalar(
        select(func.count()).select_from(Installation).where(Installation.status.in_(["created", "waiting_date", "in_progress", "overdue"]))
    )
    warranty = await session.scalar(select(func.count()).select_from(ServiceAsset))
    overdue = await session.scalar(select(func.count()).select_from(Deal).where(Deal.followup_needed.is_(True)))
    month_start = date.today().replace(day=1)
    month_in = sum((row.amount for row in cash if row.direction == "in" and row.occurred_on >= month_start), Decimal("0"))
    month_deals = sum((Decimal(str(deal.amount or 0)) for deal in deals if deal.created_at and deal.created_at.date() >= month_start), Decimal("0"))
    months: dict[str, dict[str, float]] = {}
    for row in cash:
        key = row.occurred_on.strftime("%Y-%m")
        bucket = months.setdefault(key, {"in": 0, "out": 0})
        bucket["in" if row.direction == "in" else "out"] += float(row.amount)
    stages = (await session.scalars(select(PipelineStage).order_by(PipelineStage.sort_order))).all()
    funnel = []
    for stage in stages:
        stage_deals = [deal for deal in deals if deal.stage_code == stage.code]
        funnel.append(
            {
                "code": stage.code,
                "name": stage.name,
                "count": len(stage_deals),
                "amount": float(sum((Decimal(str(deal.amount or 0)) for deal in stage_deals), Decimal("0"))),
            }
        )
    rate = await refresh_cbr_rate(session)
    accounts = await _account_balances(session)
    await session.commit()
    taxes_row = await taxes(session)
    lead_count = int(leads_total or 0)
    return {
        "turnover": float(turnover),
        "revenue": float(revenue),
        "revenue_month_paid": float(month_in),
        "revenue_month_deals": float(month_deals),
        "balance": float(sum((Decimal(str(item["balance"])) for item in accounts), Decimal("0"))),
        "receivable": float(receivable),
        "net_profit": float(net),
        "leads": int(leads or 0),
        "lead_conversion": round((int(converted or 0) / lead_count) * 100, 1) if lead_count else 0,
        "deals": int(active_deals or 0),
        "installations": int(installs or 0),
        "warranty": int(warranty or 0),
        "overdue_followups": int(overdue or 0),
        "chart": [{"month": key, **value} for key, value in sorted(months.items())],
        "usd": rate,
        "accounts": accounts,
        "funnel": funnel,
        "vat_payable": taxes_row["vat_payable"],
        "input_vat": taxes_row["input_vat"],
    }


@router.get("/finance/taxes")
async def taxes(session: AsyncSession = Depends(get_session)) -> dict:
    cash = (await session.scalars(select(CashflowEntry))).all()
    incoming_payments = sum((row.amount for row in cash if row.direction == "in"), Decimal("0"))
    outgoing_vat = (incoming_payments * VAT / (1 + VAT)).quantize(Decimal("0.01"))
    expenses = (await session.scalars(select(DealExpense).where(DealExpense.with_vat.is_(True)))).all()
    input_vat = sum((Decimal(str(row.vat_amount or 0)) for row in expenses), Decimal("0"))
    deals = list((await session.scalars(select(Deal).where(Deal.kind == "deal"))).all())
    profits = await deals_pnl(session, deals)
    profit = sum((Decimal(str(item["net_profit"])) for item in profits), Decimal("0"))
    profit_tax = (max(profit, Decimal("0")) * Decimal("0.25")).quantize(Decimal("0.01"))
    return {
        "outgoing_vat": float(outgoing_vat),
        "input_vat": float(input_vat),
        "vat_payable": float(outgoing_vat - input_vat),
        "profit_tax": float(profit_tax),
        "note": "Предварительный расчёт, сверять с бухгалтером.",
    }


@router.get("/notifications")
async def notifications(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(40))).all()
    return [
        {
            "id": str(row.id),
            "kind": row.kind,
            "title": row.title,
            "body": row.body,
            "is_read": row.is_read,
            "deal_id": str(row.deal_id) if row.deal_id else None,
        }
        for row in rows
    ]


@router.post("/notifications/{notification_id}/read")
async def read_notification(notification_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    row = await session.get(Notification, notification_id)
    if row is None:
        raise HTTPException(404, "Уведомление не найдено")
    row.is_read = True
    await session.commit()
    return {"id": str(row.id), "is_read": True}


@router.get("/audit")
async def audit(entity_id: str | None = None, session: AsyncSession = Depends(get_session)) -> list[dict]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(80)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    rows = (await session.scalars(stmt)).all()
    return [
        {
            "id": str(row.id),
            "actor_name": row.actor_name,
            "entity": row.entity,
            "entity_id": row.entity_id,
            "action": row.action,
            "detail": row.detail,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


@router.get("/assistant")
async def assistant_feed(session: AsyncSession = Depends(get_session)) -> dict:
    notes = (await session.scalars(select(AssistantMessage).order_by(AssistantMessage.created_at.asc()).limit(80))).all()
    notices = (await session.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(12))).all()
    tasks_open = await session.scalar(select(func.count()).select_from(Deal).where(Deal.followup_needed.is_(True)))
    return {
        "activity": [{"title": row.title, "kind": row.kind, "body": row.body} for row in notices],
        "open_followups": int(tasks_open or 0),
        "messages": [
            {
                "id": str(row.id),
                "role": row.role,
                "body": row.body,
                "author_name": row.author_name,
                "status": row.status,
            }
            for row in notes
        ],
        "waiting": any(row.role == "user" and row.status == "pending" for row in notes),
    }


async def _notify_assistant(body: str) -> None:
    settings = get_settings()
    if settings.assistant_webhook_url:
        try:
            import httpx

            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(settings.assistant_webhook_url, json={"body": body, "source": "crm"})
        except Exception:
            pass
    if settings.assistant_telegram_chat_id:
        try:
            from app.integrations.bridges import send_bridge_message

            await send_bridge_message("telegram", settings.assistant_telegram_chat_id, body)
        except Exception:
            pass


@router.post("/assistant")
async def assistant_note(payload: AssistantIn, session: AsyncSession = Depends(get_session), user: User = Depends(current_user)) -> dict:
    row = AssistantMessage(role="user", body=payload.body, author_name=user.full_name, status="pending")
    session.add(row)
    await session.commit()
    await _notify_assistant(payload.body)
    publish("assistant", {"id": str(row.id), "status": "pending"})
    return {"id": str(row.id), "status": "pending"}


@router.delete("/assistant")
async def clear_assistant(session: AsyncSession = Depends(get_session)) -> dict:
    rows = (await session.scalars(select(AssistantMessage))).all()
    for row in rows:
        await session.delete(row)
    await session.commit()
    return {"ok": True}


@router.get("/backups")
async def backups(session: AsyncSession = Depends(get_session)) -> dict:
    folder = Path(get_settings().backup_dir)
    latest = None
    if folder.is_dir():
        files = sorted(folder.glob("*.dump"), key=lambda item: item.stat().st_mtime, reverse=True)
        if files:
            latest = files[0]
    status = "ok" if latest else "missing"
    detail = f"Последний дамп: {latest.name}" if latest else "Дамп PostgreSQL не найден. Проверьте расписание pg_dump."
    row = BackupRun(status=status, path=str(latest) if latest else None, size=latest.stat().st_size if latest else 0, detail=detail)
    session.add(row)
    await session.commit()
    return {"status": status, "detail": detail, "path": row.path, "size": row.size}


@router.get("/search/all")
async def search_all(q: str, session: AsyncSession = Depends(get_session)) -> dict:
    like = f"%{q}%"
    deals = (
        await session.scalars(
            select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(or_(Deal.title.ilike(like), Deal.kind.ilike(like))).limit(8)
        )
    ).all()
    companies = (await session.scalars(select(Company).where(or_(Company.name.ilike(like), Company.inn.ilike(like))).limit(6))).all()
    contacts = (
        await session.scalars(select(Contact).where(or_(Contact.name.ilike(like), Contact.phone.ilike(like), Contact.email.ilike(like))).limit(6))
    ).all()
    documents = (await session.scalars(select(Document).where(or_(Document.title.ilike(like), Document.number.ilike(like))).limit(6))).all()
    suppliers = (await session.scalars(select(Supplier).where(or_(Supplier.name.ilike(like), Supplier.inn.ilike(like))).limit(6))).all()
    assets = (
        await session.scalars(
            select(ServiceAsset)
            .where(or_(ServiceAsset.client_name.ilike(like), ServiceAsset.serials.ilike(like), ServiceAsset.batch.ilike(like)))
            .limit(6)
        )
    ).all()
    batches = (await session.scalars(select(WarehouseItem).where(or_(WarehouseItem.batch.ilike(like), WarehouseItem.name.ilike(like))).limit(6))).all()
    return {
        "deals": [deal_card(item) for item in deals if item.kind == "deal"],
        "leads": [deal_card(item) for item in deals if item.kind == "lead"],
        "companies": [{"id": str(item.id), "name": item.name, "inn": item.inn} for item in companies],
        "contacts": [{"id": str(item.id), "name": item.name, "phone": item.phone} for item in contacts],
        "documents": [_document(item) for item in documents],
        "suppliers": [{"id": str(item.id), "name": item.name, "inn": item.inn} for item in suppliers],
        "assets": [{"id": str(item.id), "client_name": item.client_name, "deal_id": str(item.deal_id), "batch": item.batch} for item in assets],
        "batches": [{"id": str(item.id), "name": item.name, "batch": item.batch} for item in batches],
    }


class LegalPatch(BaseModel):
    bank_account: str | None = None
    bank_corr_account: str | None = None
    legal_address: str | None = None
    phone: str | None = None
    email: str | None = None


class AccountPatch(BaseModel):
    opening_balance: float


class RateIn(BaseModel):
    value: float | None = None


class ReplyIn(BaseModel):
    body: str
    reply_to: UUID | None = None


def _assistant_key_ok(header_key: str | None, query_key: str | None) -> bool:
    settings = get_settings()
    expected = settings.assistant_api_key.get_secret_value() if settings.assistant_api_key else settings.secret_key.get_secret_value()
    return bool(expected) and (header_key == expected or query_key == expected)


@assistant_bot_router.get("/pending")
async def assistant_pending(
    session: AsyncSession = Depends(get_session),
    x_assistant_key: str | None = Header(default=None, alias="X-Assistant-Key"),
    key: str | None = Query(default=None),
) -> list[dict]:
    if not _assistant_key_ok(x_assistant_key, key):
        raise HTTPException(401, "Неверный ключ ассистента")
    rows = (
        await session.scalars(
            select(AssistantMessage).where(AssistantMessage.role == "user", AssistantMessage.status == "pending").order_by(AssistantMessage.created_at)
        )
    ).all()
    return [{"id": str(row.id), "body": row.body, "author_name": row.author_name, "created_at": row.created_at.isoformat()} for row in rows]


@assistant_bot_router.post("/reply")
async def assistant_reply(
    payload: ReplyIn,
    session: AsyncSession = Depends(get_session),
    x_assistant_key: str | None = Header(default=None, alias="X-Assistant-Key"),
    key: str | None = Query(default=None),
) -> dict:
    if not _assistant_key_ok(x_assistant_key, key):
        raise HTTPException(401, "Неверный ключ ассистента")
    if payload.reply_to:
        original = await session.get(AssistantMessage, payload.reply_to)
        if original:
            original.status = "answered"
    else:
        pending = (
            await session.scalars(
                select(AssistantMessage).where(AssistantMessage.role == "user", AssistantMessage.status == "pending").order_by(AssistantMessage.created_at)
            )
        ).all()
        for row in pending:
            row.status = "answered"
    reply = AssistantMessage(role="assistant", body=payload.body, author_name="Малыш", status="delivered")
    session.add(reply)
    await session.commit()
    publish("assistant", {"id": str(reply.id), "body": reply.body, "role": "assistant"})
    return {"id": str(reply.id), "status": "delivered"}


@router.get("/legal-entities")
async def legal_entities(session: AsyncSession = Depends(get_session)) -> list[dict]:
    await ensure_legal_entities(session)
    await session.commit()
    rows = (await session.scalars(select(LegalEntity).order_by(LegalEntity.code))).all()
    return [entity_dict(row) for row in rows]


@router.patch("/legal-entities/{code}")
async def patch_legal(code: str, payload: LegalPatch, session: AsyncSession = Depends(get_session)) -> dict:
    await ensure_legal_entities(session)
    row = await session.scalar(select(LegalEntity).where(LegalEntity.code == code))
    if row is None:
        raise HTTPException(404, "Юрлицо не найдено")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    await session.commit()
    return entity_dict(row)


@router.get("/finance/accounts")
async def finance_accounts(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = await _account_balances(session)
    await session.commit()
    return rows


@router.patch("/finance/accounts/{account_id}")
async def patch_account(account_id: UUID, payload: AccountPatch, session: AsyncSession = Depends(get_session)) -> dict:
    row = await session.get(CashAccount, account_id)
    if row is None:
        raise HTTPException(404, "Счёт не найден")
    row.opening_balance = Decimal(str(payload.opening_balance))
    await session.commit()
    return {"id": str(row.id), "opening_balance": float(row.opening_balance)}


@router.post("/finance/rate")
async def refresh_rate(payload: RateIn | None = None, session: AsyncSession = Depends(get_session)) -> dict:
    if payload and payload.value:
        from app.models import UsdRate

        current = await refresh_cbr_rate(session)
        session.add(
            UsdRate(
                rate=Decimal(str(payload.value)),
                rate_date=date.today().isoformat(),
                previous_rate=Decimal(str(current["value"])),
                source="manual",
            )
        )
        await session.commit()
        return await refresh_cbr_rate(session)
    data = await refresh_cbr_rate(session, force=True)
    await session.commit()
    return data


@router.get("/finance/rate")
async def current_rate(session: AsyncSession = Depends(get_session)) -> dict:
    data = await refresh_cbr_rate(session)
    await session.commit()
    return data
