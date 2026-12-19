from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UUIDTimestampMixin


class User(UUIDTimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    login: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(40), default="owner")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class PipelineStage(Base):
    __tablename__ = "pipeline_stages"

    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_won: Mapped[bool] = mapped_column(Boolean, default=False)
    is_lost: Mapped[bool] = mapped_column(Boolean, default=False)


class Company(UUIDTimestampMixin, Base):
    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(String(255), index=True)
    inn: Mapped[str | None] = mapped_column(String(12), index=True)
    kpp: Mapped[str | None] = mapped_column(String(9))
    ogrn: Mapped[str | None] = mapped_column(String(15))
    legal_address: Mapped[str | None] = mapped_column(Text)
    bank_name: Mapped[str | None] = mapped_column(String(255))
    bank_bik: Mapped[str | None] = mapped_column(String(9))
    bank_account: Mapped[str | None] = mapped_column(String(34))
    bank_corr_account: Mapped[str | None] = mapped_column(String(34))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    v1_contact_id: Mapped[str | None] = mapped_column(String(36), unique=True)


class Contact(UUIDTimestampMixin, Base):
    __tablename__ = "contacts"

    company_id: Mapped[UUID | None] = mapped_column(ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(40), index=True)
    normalized_phone: Mapped[str | None] = mapped_column(String(40), index=True)
    email: Mapped[str | None] = mapped_column(String(255), index=True)
    telegram: Mapped[str | None] = mapped_column(String(160), index=True)
    max_id: Mapped[str | None] = mapped_column(String(80), index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    v1_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    company: Mapped[Company | None] = relationship()


class Deal(UUIDTimestampMixin, Base):
    __tablename__ = "deals"

    title: Mapped[str] = mapped_column(String(255), index=True)
    stage_code: Mapped[str] = mapped_column(ForeignKey("pipeline_stages.code"), index=True)
    source: Mapped[str] = mapped_column(String(50), default="manual")
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    company_id: Mapped[UUID | None] = mapped_column(ForeignKey("companies.id"), index=True)
    contact_id: Mapped[UUID | None] = mapped_column(ForeignKey("contacts.id"), index=True)
    responsible_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    next_contact_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    lost_reason: Mapped[str | None] = mapped_column(Text)
    env: Mapped[str] = mapped_column(String(20), default="indoor")
    placement: Mapped[str] = mapped_column(String(40), default="wall")
    construction: Mapped[str] = mapped_column(String(40), default="monolith")
    pitch: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    width_mm: Mapped[int | None] = mapped_column(Integer)
    height_mm: Mapped[int | None] = mapped_column(Integer)
    installation: Mapped[str] = mapped_column(String(40), default="install")
    max_chat_id: Mapped[str | None] = mapped_column(String(80), index=True)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(80), index=True)
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_outbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_outbound_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    followup_needed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    followup_reason: Mapped[str | None] = mapped_column(String(80))
    v1_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    specs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    kind: Mapped[str] = mapped_column(String(16), default="deal", server_default="deal", index=True)
    lead_status: Mapped[str] = mapped_column(String(20), default="new", server_default="new", index=True)
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped[Company | None] = relationship()
    contact: Mapped[Contact | None] = relationship()
    stage: Mapped[PipelineStage] = relationship()


class DealStageEvent(UUIDTimestampMixin, Base):
    __tablename__ = "deal_stage_events"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    from_code: Mapped[str | None] = mapped_column(String(40))
    to_code: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))


class Message(UUIDTimestampMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("channel", "external_message_id", name="uq_messages_channel_ext"),)

    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    channel: Mapped[str] = mapped_column(String(20), index=True)
    external_message_id: Mapped[str] = mapped_column(String(255))
    direction: Mapped[str] = mapped_column(String(10), default="in")
    body: Mapped[str | None] = mapped_column(Text)
    sender_name: Mapped[str | None] = mapped_column(String(160))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.id"))
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class MailboxState(Base):
    __tablename__ = "mailbox_state"

    folder: Mapped[str] = mapped_column(String(80), primary_key=True)
    uidvalidity: Mapped[int | None] = mapped_column(Integer)
    uidnext: Mapped[int | None] = mapped_column(Integer)
    last_uid: Mapped[int] = mapped_column(Integer, default=0)


class EmailThread(UUIDTimestampMixin, Base):
    __tablename__ = "email_threads"

    subject: Mapped[str] = mapped_column(String(500), default="")
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    contact_id: Mapped[UUID | None] = mapped_column(ForeignKey("contacts.id"), index=True)
    unread_count: Mapped[int] = mapped_column(Integer, default=0)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    participants: Mapped[str | None] = mapped_column(Text)


class EmailMessage(UUIDTimestampMixin, Base):
    __tablename__ = "email_messages"

    thread_id: Mapped[UUID] = mapped_column(ForeignKey("email_threads.id"), index=True)
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    message_id: Mapped[str] = mapped_column(String(500), unique=True)
    in_reply_to: Mapped[str | None] = mapped_column(String(500), index=True)
    references: Mapped[str | None] = mapped_column(Text)
    imap_uid: Mapped[int | None] = mapped_column(Integer)
    folder: Mapped[str] = mapped_column(String(80), default="INBOX")
    direction: Mapped[str] = mapped_column(String(10), default="in")
    from_addr: Mapped[str | None] = mapped_column(String(255))
    to_addr: Mapped[str | None] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(String(500))
    body_text: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_headers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class StoredFile(UUIDTimestampMixin, Base):
    __tablename__ = "stored_files"

    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str | None] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(40), default="attachment")
    folder: Mapped[str] = mapped_column(String(40), default="documents", server_default="documents", index=True)
    doc_class: Mapped[str] = mapped_column(String(40), default="other", server_default="other", index=True)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Quote(UUIDTimestampMixin, Base):
    __tablename__ = "quotes"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    number: Mapped[str] = mapped_column(String(40), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    input_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    total_without_vat: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total_with_vat: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    purchase_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    screen_profit_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    frame_cost_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    profit_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    pdf_file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.id"))
    v1_id: Mapped[str | None] = mapped_column(String(36), unique=True)


class Task(UUIDTimestampMixin, Base):
    __tablename__ = "tasks"

    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(20), default="todo")
    kind: Mapped[str] = mapped_column(String(40), default="manual")
    auto_key: Mapped[str | None] = mapped_column(String(160), unique=True)


class Invoice(UUIDTimestampMixin, Base):
    __tablename__ = "invoices"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    number: Mapped[str] = mapped_column(String(80), unique=True)
    kind: Mapped[str] = mapped_column(String(20), default="prepay_80")
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="issued")
    due_date: Mapped[date | None] = mapped_column(Date)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    company_inn: Mapped[str | None] = mapped_column(String(12), index=True)


class CashflowEntry(UUIDTimestampMixin, Base):
    __tablename__ = "cashflow_entries"

    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    invoice_id: Mapped[UUID | None] = mapped_column(ForeignKey("invoices.id"), index=True)
    direction: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    occurred_on: Mapped[date] = mapped_column(Date, index=True)
    purpose: Mapped[str | None] = mapped_column(String(500))
    counterparty: Mapped[str | None] = mapped_column(String(255))
    inn: Mapped[str | None] = mapped_column(String(12), index=True)
    source: Mapped[str] = mapped_column(String(40), default="manual")
    external_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id"), index=True)
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("cash_accounts.id"), index=True)
    vat_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))


class Tender(UUIDTimestampMixin, Base):
    __tablename__ = "tenders"

    purchase_number: Mapped[str] = mapped_column(String(80), unique=True)
    title: Mapped[str] = mapped_column(String(500))
    customer: Mapped[str | None] = mapped_column(String(255))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    url: Mapped[str | None] = mapped_column(String(500))
    raw: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class IntegrationFlag(Base):
    __tablename__ = "integration_flags"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class NumberCounter(Base):
    __tablename__ = "number_counters"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, default=0)


class EdoDocument(UUIDTimestampMixin, Base):
    __tablename__ = "edo_documents"

    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(40), default="draft")
    packet_note: Mapped[str | None] = mapped_column(Text)


class Document(UUIDTimestampMixin, Base):
    __tablename__ = "documents"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    quote_id: Mapped[UUID | None] = mapped_column(ForeignKey("quotes.id"), index=True)
    doc_type: Mapped[str] = mapped_column(String(40), index=True)
    number: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    invoice_kind: Mapped[str | None] = mapped_column(String(20))
    pdf_file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.id"))
    docx_file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.id"))
    edo_status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Supplier(UUIDTimestampMixin, Base):
    __tablename__ = "suppliers"

    name: Mapped[str] = mapped_column(String(255), index=True)
    inn: Mapped[str | None] = mapped_column(String(12), index=True)
    kpp: Mapped[str | None] = mapped_column(String(9))
    bank_account: Mapped[str | None] = mapped_column(String(34))
    bank_bik: Mapped[str | None] = mapped_column(String(9))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)


class WarehouseItem(UUIDTimestampMixin, Base):
    __tablename__ = "warehouse_items"

    sku: Mapped[str] = mapped_column(String(80), index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    pitch: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    hz: Mapped[int | None] = mapped_column(Integer)
    batch: Mapped[str | None] = mapped_column(String(80), index=True)
    unit: Mapped[str] = mapped_column(String(20), default="шт")
    qty_on_hand: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    qty_reserved: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id"), index=True)
    serials: Mapped[str | None] = mapped_column(Text)


class SupplierOrder(UUIDTimestampMixin, Base):
    __tablename__ = "supplier_orders"

    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    number: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(30), default="ordered")
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    invoice_number: Mapped[str | None] = mapped_column(String(80))
    paid: Mapped[bool] = mapped_column(Boolean, default=False)


class StockMovement(UUIDTimestampMixin, Base):
    __tablename__ = "stock_movements"

    item_id: Mapped[UUID] = mapped_column(ForeignKey("warehouse_items.id"), index=True)
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id"), index=True)
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    order_id: Mapped[UUID | None] = mapped_column(ForeignKey("supplier_orders.id"), index=True)
    direction: Mapped[str] = mapped_column(String(16), index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    batch: Mapped[str | None] = mapped_column(String(80), index=True)
    comment: Mapped[str | None] = mapped_column(Text)


class Installation(UUIDTimestampMixin, Base):
    __tablename__ = "installations"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    scheduled_on: Mapped[date | None] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(30), default="created", index=True)
    delivery_status: Mapped[str] = mapped_column(String(30), default="waiting", index=True)
    frame_note: Mapped[str | None] = mapped_column(Text)
    drawing_file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.id"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InstallationCrew(UUIDTimestampMixin, Base):
    __tablename__ = "installation_crew"

    installation_id: Mapped[UUID] = mapped_column(ForeignKey("installations.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(80), default="монтажник")
    phone: Mapped[str | None] = mapped_column(String(40))


class DeliveryEvent(UUIDTimestampMixin, Base):
    __tablename__ = "delivery_events"

    installation_id: Mapped[UUID] = mapped_column(ForeignKey("installations.id"), index=True)
    status: Mapped[str] = mapped_column(String(30))
    comment: Mapped[str | None] = mapped_column(Text)
    geo: Mapped[str | None] = mapped_column(String(120))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InstallationExpense(UUIDTimestampMixin, Base):
    __tablename__ = "installation_expenses"

    installation_id: Mapped[UUID] = mapped_column(ForeignKey("installations.id"), index=True)
    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(40), default="installation")
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    with_vat: Mapped[bool] = mapped_column(Boolean, default=True)
    place: Mapped[str | None] = mapped_column(String(255))
    receipt_file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.id"))


class DealExpense(UUIDTimestampMixin, Base):
    __tablename__ = "deal_expenses"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    installation_id: Mapped[UUID | None] = mapped_column(ForeignKey("installations.id"), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(255))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    with_vat: Mapped[bool] = mapped_column(Boolean, default=False)
    vat_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    receipt_file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.id"))
    source: Mapped[str] = mapped_column(String(40), default="manual")


class ServiceAsset(UUIDTimestampMixin, Base):
    __tablename__ = "service_assets"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    installation_id: Mapped[UUID | None] = mapped_column(ForeignKey("installations.id"), index=True)
    client_name: Mapped[str] = mapped_column(String(255))
    site: Mapped[str | None] = mapped_column(Text)
    screen_model: Mapped[str | None] = mapped_column(String(160))
    width_mm: Mapped[int | None] = mapped_column(Integer)
    height_mm: Mapped[int | None] = mapped_column(Integer)
    commissioned_on: Mapped[date | None] = mapped_column(Date)
    warranty_until: Mapped[date | None] = mapped_column(Date, index=True)
    serials: Mapped[str | None] = mapped_column(Text)
    batch: Mapped[str | None] = mapped_column(String(80), index=True)
    modules_installed: Mapped[int] = mapped_column(Integer, default=0)
    spare_required: Mapped[int] = mapped_column(Integer, default=0)


class ServiceTicket(UUIDTimestampMixin, Base):
    __tablename__ = "service_tickets"

    asset_id: Mapped[UUID] = mapped_column(ForeignKey("service_assets.id"), index=True)
    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30), default="warranty")
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)
    body: Mapped[str | None] = mapped_column(Text)


class Notification(UUIDTimestampMixin, Base):
    __tablename__ = "notifications"

    kind: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str | None] = mapped_column(Text)
    deal_id: Mapped[UUID | None] = mapped_column(ForeignKey("deals.id"), index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    telegram_sent: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(UUIDTimestampMixin, Base):
    __tablename__ = "audit_log"

    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    actor_name: Mapped[str | None] = mapped_column(String(160))
    entity: Mapped[str] = mapped_column(String(40), index=True)
    entity_id: Mapped[str] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str | None] = mapped_column(Text)


class AssistantMessage(UUIDTimestampMixin, Base):
    __tablename__ = "assistant_messages"

    role: Mapped[str] = mapped_column(String(20), default="user")
    body: Mapped[str] = mapped_column(Text)
    author_name: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", index=True)


class LegalEntity(UUIDTimestampMixin, Base):
    __tablename__ = "legal_entities"

    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(20), default="ooo")
    inn: Mapped[str | None] = mapped_column(String(12))
    kpp: Mapped[str | None] = mapped_column(String(9))
    ogrn: Mapped[str | None] = mapped_column(String(15))
    legal_address: Mapped[str | None] = mapped_column(Text)
    director: Mapped[str | None] = mapped_column(String(160))
    bank_name: Mapped[str | None] = mapped_column(String(255))
    bank_bik: Mapped[str | None] = mapped_column(String(9))
    bank_inn: Mapped[str | None] = mapped_column(String(12))
    bank_kpp: Mapped[str | None] = mapped_column(String(9))
    bank_account: Mapped[str | None] = mapped_column(String(34))
    bank_corr_account: Mapped[str | None] = mapped_column(String(34))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    vat_mode: Mapped[str] = mapped_column(String(20), default="vat22")
    brand: Mapped[bool] = mapped_column(Boolean, default=True)


class CashAccount(UUIDTimestampMixin, Base):
    __tablename__ = "cash_accounts"

    name: Mapped[str] = mapped_column(String(160))
    legal_code: Mapped[str] = mapped_column(String(40), index=True)
    bank_name: Mapped[str | None] = mapped_column(String(255))
    account_number: Mapped[str | None] = mapped_column(String(34))
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    source: Mapped[str] = mapped_column(String(20), default="manual")


class UsdRate(UUIDTimestampMixin, Base):
    __tablename__ = "usd_rates"

    rate: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    rate_date: Mapped[str] = mapped_column(String(20), index=True)
    previous_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    source: Mapped[str] = mapped_column(String(40), default="cbr")


class BackupRun(UUIDTimestampMixin, Base):
    __tablename__ = "backup_runs"

    status: Mapped[str] = mapped_column(String(20), default="unknown")
    path: Mapped[str | None] = mapped_column(String(500))
    size: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[str | None] = mapped_column(Text)
