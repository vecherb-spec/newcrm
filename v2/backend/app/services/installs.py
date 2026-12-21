from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    CashflowEntry,
    Deal,
    DealExpense,
    Installation,
    InstallationExpense,
    ServiceAsset,
    StockMovement,
    StoredFile,
    WarehouseItem,
)
from app.services.archive import place_in_archive
from app.services.notify import notify

INSTALL_STATUSES = ("created", "planned", "waiting_date", "in_progress", "completed", "incomplete", "overdue", "delayed")
STATUS_ALIASES = {"planned": "created", "delayed": "overdue"}
DELIVERY_STATUSES = ("waiting", "shipped", "in_transit", "arrived")


async def refresh_overdue(session: AsyncSession, today: date | None = None) -> int:
    today = today or date.today()
    rows = (
        await session.scalars(
            select(Installation).where(
                Installation.status.in_(["created", "waiting_date", "in_progress"]),
                Installation.scheduled_on.is_not(None),
                Installation.scheduled_on < today,
            )
        )
    ).all()
    for row in rows:
        row.status = "overdue"
        await notify(session, kind="install_overdue", title="Просрочен монтаж", body=row.title, deal_id=row.deal_id)
    await session.flush()
    return len(rows)


async def add_install_expense(
    session: AsyncSession,
    installation: Installation,
    *,
    title: str,
    amount: Decimal,
    category: str,
    with_vat: bool,
    place: str | None,
    receipt_file_id: UUID | None,
) -> InstallationExpense:
    expense = InstallationExpense(
        installation_id=installation.id,
        deal_id=installation.deal_id,
        title=title,
        category=category,
        amount=amount,
        with_vat=with_vat,
        place=place,
        receipt_file_id=receipt_file_id,
    )
    session.add(expense)
    vat = (amount * Decimal("22") / Decimal("122")).quantize(Decimal("0.01")) if with_vat else Decimal("0")
    session.add(
        DealExpense(
            deal_id=installation.deal_id,
            installation_id=installation.id,
            category=category,
            title=title,
            amount=amount,
            with_vat=with_vat,
            vat_amount=vat,
            receipt_file_id=receipt_file_id,
            source="installation",
        )
    )
    session.add(
        CashflowEntry(
            deal_id=installation.deal_id,
            direction="out",
            amount=amount,
            occurred_on=date.today(),
            purpose=title,
            counterparty=place,
            source="installation",
            vat_amount=vat,
        )
    )
    await session.flush()
    return expense


async def complete_installation(session: AsyncSession, installation: Installation) -> ServiceAsset:
    installation.status = "completed"
    installation.completed_at = datetime.now(UTC)
    deal = await session.scalar(select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == installation.deal_id))
    files = (await session.scalars(select(StoredFile).where(StoredFile.deal_id == installation.deal_id))).all()
    for item in files:
        if item.doc_class in {"photo"} or item.folder == "photos":
            await place_in_archive(session, item, "photos")
        elif item.doc_class == "config" or item.filename.casefold().endswith(".rcfgx"):
            await place_in_archive(session, item, "configs")
        elif item.doc_class == "firmware":
            await place_in_archive(session, item, "firmware")
        elif item.doc_class in {"drawing"} or item.folder == "manuals":
            await place_in_archive(session, item, "manuals")
        else:
            await place_in_archive(session, item, item.folder or "documents")

    batch_row = await session.scalar(
        select(WarehouseItem).where(WarehouseItem.deal_id == installation.deal_id, WarehouseItem.category == "module").order_by(WarehouseItem.updated_at.desc())
    )
    modules = 0
    if batch_row:
        shipped = await session.scalar(
            select(func.coalesce(func.sum(StockMovement.qty), 0)).where(
                StockMovement.item_id == batch_row.id,
                StockMovement.direction == "out",
                StockMovement.deal_id == installation.deal_id,
            )
        )
        modules = int(shipped or 0)
    spare_stock = 0
    if batch_row and batch_row.batch:
        spare_stock = int(
            await session.scalar(
                select(func.coalesce(func.sum(WarehouseItem.qty_on_hand), 0)).where(
                    WarehouseItem.batch == batch_row.batch,
                    WarehouseItem.deal_id.is_(None),
                )
            )
            or 0
        )
    client = deal.company.name if deal and deal.company else (deal.contact.name if deal and deal.contact else installation.title)
    asset = await session.scalar(select(ServiceAsset).where(ServiceAsset.installation_id == installation.id))
    if asset is None:
        asset = ServiceAsset(deal_id=installation.deal_id, installation_id=installation.id, client_name=client)
        session.add(asset)
    asset.client_name = client
    asset.site = installation.address
    asset.screen_model = f"P{deal.pitch}" if deal and deal.pitch else None
    asset.width_mm = deal.width_mm if deal else None
    asset.height_mm = deal.height_mm if deal else None
    asset.commissioned_on = date.today()
    asset.warranty_until = date.today() + timedelta(days=365 * 3)
    asset.serials = batch_row.serials if batch_row else None
    asset.batch = batch_row.batch if batch_row else None
    asset.modules_installed = modules
    asset.spare_required = max(1, modules // 20) if modules else 1
    if spare_stock < asset.spare_required and batch_row:
        batch_row.qty_reserved = Decimal(asset.spare_required)
    await session.flush()
    return asset
