from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UUIDTimestampMixin


class NumberCounter(Base):
    __tablename__ = "number_counters"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, default=0)


class LegalEntity(UUIDTimestampMixin, Base):
    __tablename__ = "legal_entities"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    inn: Mapped[str] = mapped_column(String(12))
    kpp: Mapped[str | None] = mapped_column(String(9))
    ogrn: Mapped[str | None] = mapped_column(String(15))
    address: Mapped[str | None] = mapped_column(Text)
    bank_name: Mapped[str | None] = mapped_column(String(255))
    bank_account: Mapped[str | None] = mapped_column(String(34))
    bank_corr_account: Mapped[str | None] = mapped_column(String(34))
    bik: Mapped[str | None] = mapped_column(String(9))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    director_name: Mapped[str | None] = mapped_column(String(160))
    director_title: Mapped[str | None] = mapped_column(String(160))
    edo: Mapped[str | None] = mapped_column(String(120))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class ScreenQuote(UUIDTimestampMixin, Base):
    __tablename__ = "screen_quotes"

    lead_id: Mapped[UUID] = mapped_column(ForeignKey("leads.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    number: Mapped[str] = mapped_column(String(40), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    input_data: Mapped[dict] = mapped_column(JSON)
    result_data: Mapped[dict] = mapped_column(JSON)
    total_without_vat: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total_with_vat: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    purchase_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    profit_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class QuoteDispatch(UUIDTimestampMixin, Base):
    __tablename__ = "quote_dispatches"

    lead_id: Mapped[UUID] = mapped_column(ForeignKey("leads.id"), index=True)
    quote_id: Mapped[UUID] = mapped_column(ForeignKey("screen_quotes.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    connection_id: Mapped[int] = mapped_column(Integer)
    chat_id: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="sent")
    external_message_id: Mapped[str | None] = mapped_column(String(80))
    file_name_confirmed: Mapped[str | None] = mapped_column(String(255))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BossMessage(UUIDTimestampMixin, Base):
    __tablename__ = "boss_messages"

    lead_id: Mapped[UUID] = mapped_column(ForeignKey("leads.id"), index=True)
    direction: Mapped[str] = mapped_column(String(10))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    author_name: Mapped[str | None] = mapped_column(String(160))


class OfficeTemplate(UUIDTimestampMixin, Base):
    __tablename__ = "office_templates"

    kind: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    filename: Mapped[str] = mapped_column(String(255))
    content: Mapped[bytes] = mapped_column(LargeBinary)


class PurchaseOrder(UUIDTimestampMixin, Base):
    __tablename__ = "purchase_orders"

    lead_id: Mapped[UUID | None] = mapped_column(ForeignKey("leads.id"), index=True)
    quote_id: Mapped[UUID | None] = mapped_column(ForeignKey("screen_quotes.id"))
    number: Mapped[str] = mapped_column(String(40), unique=True)
    supplier: Mapped[str] = mapped_column(String(255), default="по прайсу")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    total_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)


class PurchaseLine(UUIDTimestampMixin, Base):
    __tablename__ = "purchase_lines"

    order_id: Mapped[UUID] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_cost_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total_rub: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class RentalBooking(UUIDTimestampMixin, Base):
    __tablename__ = "rental_bookings"

    lead_id: Mapped[UUID | None] = mapped_column(ForeignKey("leads.id"), index=True)
    quote_id: Mapped[UUID | None] = mapped_column(ForeignKey("screen_quotes.id"))
    sku_code: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    start_on: Mapped[date | None] = mapped_column(Date)
    end_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="reserved")
