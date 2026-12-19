"""Operations modules: leads, documents, warehouse, installs, service, audit.

Revision ID: 0002_modules
Revises: 0001_initial
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_modules"
down_revision: Union[str, Sequence[str], None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.add_column("deals", sa.Column("kind", sa.String(16), nullable=False, server_default="deal"))
    op.add_column("deals", sa.Column("lead_status", sa.String(20), nullable=False, server_default="new"))
    op.add_column("deals", sa.Column("converted_at", sa.DateTime(timezone=True)))
    op.create_index("ix_deals_kind", "deals", ["kind"])
    op.create_index("ix_deals_lead_status", "deals", ["lead_status"])

    op.add_column("stored_files", sa.Column("folder", sa.String(40), nullable=False, server_default="documents"))
    op.add_column("stored_files", sa.Column("doc_class", sa.String(40), nullable=False, server_default="other"))
    op.add_column("stored_files", sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.create_index("ix_stored_files_folder", "stored_files", ["folder"])
    op.create_index("ix_stored_files_doc_class", "stored_files", ["doc_class"])

    op.create_table(
        "suppliers",
        *_timestamps(),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("inn", sa.String(12)),
        sa.Column("kpp", sa.String(9)),
        sa.Column("bank_account", sa.String(34)),
        sa.Column("bank_bik", sa.String(9)),
        sa.Column("phone", sa.String(40)),
        sa.Column("email", sa.String(255)),
        sa.Column("notes", sa.Text()),
    )
    op.create_index("ix_suppliers_name", "suppliers", ["name"])
    op.create_index("ix_suppliers_inn", "suppliers", ["inn"])

    op.add_column("cashflow_entries", sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id")))
    op.add_column("cashflow_entries", sa.Column("vat_amount", sa.Numeric(14, 2)))
    op.create_index("ix_cashflow_entries_supplier_id", "cashflow_entries", ["supplier_id"])

    op.create_table(
        "documents",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("quote_id", sa.Uuid(), sa.ForeignKey("quotes.id")),
        sa.Column("doc_type", sa.String(40), nullable=False),
        sa.Column("number", sa.String(40), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("invoice_kind", sa.String(20)),
        sa.Column("pdf_file_id", sa.Uuid(), sa.ForeignKey("stored_files.id")),
        sa.Column("docx_file_id", sa.Uuid(), sa.ForeignKey("stored_files.id")),
        sa.Column("edo_status", sa.String(30), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
    )
    op.create_index("ix_documents_deal_id", "documents", ["deal_id"])
    op.create_index("ix_documents_quote_id", "documents", ["quote_id"])
    op.create_index("ix_documents_doc_type", "documents", ["doc_type"])
    op.create_index("ix_documents_number", "documents", ["number"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_index("ix_documents_edo_status", "documents", ["edo_status"])

    op.create_table(
        "warehouse_items",
        *_timestamps(),
        sa.Column("sku", sa.String(80), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("pitch", sa.Numeric(8, 3)),
        sa.Column("hz", sa.Integer()),
        sa.Column("batch", sa.String(80)),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("qty_on_hand", sa.Numeric(14, 3), nullable=False),
        sa.Column("qty_reserved", sa.Numeric(14, 3), nullable=False),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id")),
        sa.Column("serials", sa.Text()),
    )
    op.create_index("ix_warehouse_items_sku", "warehouse_items", ["sku"])
    op.create_index("ix_warehouse_items_name", "warehouse_items", ["name"])
    op.create_index("ix_warehouse_items_category", "warehouse_items", ["category"])
    op.create_index("ix_warehouse_items_batch", "warehouse_items", ["batch"])
    op.create_index("ix_warehouse_items_deal_id", "warehouse_items", ["deal_id"])
    op.create_index("ix_warehouse_items_supplier_id", "warehouse_items", ["supplier_id"])

    op.create_table(
        "supplier_orders",
        *_timestamps(),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("number", sa.String(40), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("invoice_number", sa.String(80)),
        sa.Column("paid", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_supplier_orders_supplier_id", "supplier_orders", ["supplier_id"])
    op.create_index("ix_supplier_orders_deal_id", "supplier_orders", ["deal_id"])
    op.create_index("ix_supplier_orders_number", "supplier_orders", ["number"])

    op.create_table(
        "stock_movements",
        *_timestamps(),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("warehouse_items.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id")),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("supplier_orders.id")),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("qty", sa.Numeric(14, 3), nullable=False),
        sa.Column("batch", sa.String(80)),
        sa.Column("comment", sa.Text()),
    )
    op.create_index("ix_stock_movements_item_id", "stock_movements", ["item_id"])
    op.create_index("ix_stock_movements_supplier_id", "stock_movements", ["supplier_id"])
    op.create_index("ix_stock_movements_deal_id", "stock_movements", ["deal_id"])
    op.create_index("ix_stock_movements_order_id", "stock_movements", ["order_id"])
    op.create_index("ix_stock_movements_direction", "stock_movements", ["direction"])
    op.create_index("ix_stock_movements_batch", "stock_movements", ["batch"])

    op.create_table(
        "installations",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("address", sa.Text()),
        sa.Column("scheduled_on", sa.Date()),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("delivery_status", sa.String(30), nullable=False),
        sa.Column("frame_note", sa.Text()),
        sa.Column("drawing_file_id", sa.Uuid(), sa.ForeignKey("stored_files.id")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_installations_deal_id", "installations", ["deal_id"])
    op.create_index("ix_installations_scheduled_on", "installations", ["scheduled_on"])
    op.create_index("ix_installations_status", "installations", ["status"])
    op.create_index("ix_installations_delivery_status", "installations", ["delivery_status"])

    op.create_table(
        "installation_crew",
        *_timestamps(),
        sa.Column("installation_id", sa.Uuid(), sa.ForeignKey("installations.id"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("role", sa.String(80), nullable=False),
        sa.Column("phone", sa.String(40)),
    )
    op.create_index("ix_installation_crew_installation_id", "installation_crew", ["installation_id"])

    op.create_table(
        "delivery_events",
        *_timestamps(),
        sa.Column("installation_id", sa.Uuid(), sa.ForeignKey("installations.id"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("comment", sa.Text()),
        sa.Column("geo", sa.String(120)),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_delivery_events_installation_id", "delivery_events", ["installation_id"])

    op.create_table(
        "installation_expenses",
        *_timestamps(),
        sa.Column("installation_id", sa.Uuid(), sa.ForeignKey("installations.id"), nullable=False),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("with_vat", sa.Boolean(), nullable=False),
        sa.Column("place", sa.String(255)),
        sa.Column("receipt_file_id", sa.Uuid(), sa.ForeignKey("stored_files.id")),
    )
    op.create_index("ix_installation_expenses_installation_id", "installation_expenses", ["installation_id"])
    op.create_index("ix_installation_expenses_deal_id", "installation_expenses", ["deal_id"])

    op.create_table(
        "deal_expenses",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("installation_id", sa.Uuid(), sa.ForeignKey("installations.id")),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("with_vat", sa.Boolean(), nullable=False),
        sa.Column("vat_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("receipt_file_id", sa.Uuid(), sa.ForeignKey("stored_files.id")),
        sa.Column("source", sa.String(40), nullable=False),
    )
    op.create_index("ix_deal_expenses_deal_id", "deal_expenses", ["deal_id"])
    op.create_index("ix_deal_expenses_installation_id", "deal_expenses", ["installation_id"])
    op.create_index("ix_deal_expenses_category", "deal_expenses", ["category"])

    op.create_table(
        "service_assets",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("installation_id", sa.Uuid(), sa.ForeignKey("installations.id")),
        sa.Column("client_name", sa.String(255), nullable=False),
        sa.Column("site", sa.Text()),
        sa.Column("screen_model", sa.String(160)),
        sa.Column("width_mm", sa.Integer()),
        sa.Column("height_mm", sa.Integer()),
        sa.Column("commissioned_on", sa.Date()),
        sa.Column("warranty_until", sa.Date()),
        sa.Column("serials", sa.Text()),
        sa.Column("batch", sa.String(80)),
        sa.Column("modules_installed", sa.Integer(), nullable=False),
        sa.Column("spare_required", sa.Integer(), nullable=False),
    )
    op.create_index("ix_service_assets_deal_id", "service_assets", ["deal_id"])
    op.create_index("ix_service_assets_installation_id", "service_assets", ["installation_id"])
    op.create_index("ix_service_assets_warranty_until", "service_assets", ["warranty_until"])
    op.create_index("ix_service_assets_batch", "service_assets", ["batch"])

    op.create_table(
        "service_tickets",
        *_timestamps(),
        sa.Column("asset_id", sa.Uuid(), sa.ForeignKey("service_assets.id"), nullable=False),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("body", sa.Text()),
    )
    op.create_index("ix_service_tickets_asset_id", "service_tickets", ["asset_id"])
    op.create_index("ix_service_tickets_deal_id", "service_tickets", ["deal_id"])
    op.create_index("ix_service_tickets_status", "service_tickets", ["status"])

    op.create_table(
        "notifications",
        *_timestamps(),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("telegram_sent", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_notifications_kind", "notifications", ["kind"])
    op.create_index("ix_notifications_deal_id", "notifications", ["deal_id"])
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"])

    op.create_table(
        "audit_log",
        *_timestamps(),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("actor_name", sa.String(160)),
        sa.Column("entity", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("detail", sa.Text()),
    )
    op.create_index("ix_audit_log_actor_id", "audit_log", ["actor_id"])
    op.create_index("ix_audit_log_entity", "audit_log", ["entity"])
    op.create_index("ix_audit_log_entity_id", "audit_log", ["entity_id"])

    op.create_table(
        "assistant_messages",
        *_timestamps(),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("author_name", sa.String(160)),
    )
    op.create_table(
        "backup_runs",
        *_timestamps(),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("path", sa.String(500)),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("detail", sa.Text()),
    )


def downgrade() -> None:
    for table in (
        "backup_runs",
        "assistant_messages",
        "audit_log",
        "notifications",
        "service_tickets",
        "service_assets",
        "deal_expenses",
        "installation_expenses",
        "delivery_events",
        "installation_crew",
        "installations",
        "stock_movements",
        "supplier_orders",
        "warehouse_items",
        "documents",
    ):
        op.drop_table(table)
    op.drop_index("ix_cashflow_entries_supplier_id", table_name="cashflow_entries")
    op.drop_column("cashflow_entries", "vat_amount")
    op.drop_column("cashflow_entries", "supplier_id")
    op.drop_table("suppliers")
    op.drop_index("ix_stored_files_doc_class", table_name="stored_files")
    op.drop_index("ix_stored_files_folder", table_name="stored_files")
    op.drop_column("stored_files", "meta")
    op.drop_column("stored_files", "doc_class")
    op.drop_column("stored_files", "folder")
    op.drop_index("ix_deals_lead_status", table_name="deals")
    op.drop_index("ix_deals_kind", table_name="deals")
    op.drop_column("deals", "converted_at")
    op.drop_column("deals", "lead_status")
    op.drop_column("deals", "kind")
