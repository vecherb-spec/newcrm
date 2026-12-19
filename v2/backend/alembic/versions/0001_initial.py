"""Initial v2 schema created before the operations modules.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "users",
        *_timestamps(),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("login", sa.String(80), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_login", "users", ["login"], unique=True)

    op.create_table(
        "pipeline_stages",
        sa.Column("code", sa.String(40), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_won", sa.Boolean(), nullable=False),
        sa.Column("is_lost", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_pipeline_stages_sort_order", "pipeline_stages", ["sort_order"])

    op.create_table(
        "companies",
        *_timestamps(),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("inn", sa.String(12)),
        sa.Column("kpp", sa.String(9)),
        sa.Column("ogrn", sa.String(15)),
        sa.Column("legal_address", sa.Text()),
        sa.Column("bank_name", sa.String(255)),
        sa.Column("bank_bik", sa.String(9)),
        sa.Column("bank_account", sa.String(34)),
        sa.Column("bank_corr_account", sa.String(34)),
        sa.Column("phone", sa.String(40)),
        sa.Column("email", sa.String(255)),
        sa.Column("v1_contact_id", sa.String(36), unique=True),
    )
    op.create_index("ix_companies_name", "companies", ["name"])
    op.create_index("ix_companies_inn", "companies", ["inn"])

    op.create_table(
        "contacts",
        *_timestamps(),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id")),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("phone", sa.String(40)),
        sa.Column("normalized_phone", sa.String(40)),
        sa.Column("email", sa.String(255)),
        sa.Column("telegram", sa.String(160)),
        sa.Column("max_id", sa.String(80)),
        sa.Column("notes", sa.Text()),
        sa.Column("v1_id", sa.String(36), unique=True),
    )
    op.create_index("ix_contacts_company_id", "contacts", ["company_id"])
    op.create_index("ix_contacts_phone", "contacts", ["phone"])
    op.create_index("ix_contacts_normalized_phone", "contacts", ["normalized_phone"])
    op.create_index("ix_contacts_email", "contacts", ["email"])
    op.create_index("ix_contacts_telegram", "contacts", ["telegram"])
    op.create_index("ix_contacts_max_id", "contacts", ["max_id"])

    op.create_table(
        "deals",
        *_timestamps(),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("stage_code", sa.String(40), sa.ForeignKey("pipeline_stages.code"), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2)),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id")),
        sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id")),
        sa.Column("responsible_user_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("next_contact_at", sa.DateTime(timezone=True)),
        sa.Column("lost_reason", sa.Text()),
        sa.Column("env", sa.String(20), nullable=False),
        sa.Column("placement", sa.String(40), nullable=False),
        sa.Column("construction", sa.String(40), nullable=False),
        sa.Column("pitch", sa.Numeric(8, 3)),
        sa.Column("width_mm", sa.Integer()),
        sa.Column("height_mm", sa.Integer()),
        sa.Column("installation", sa.String(40), nullable=False),
        sa.Column("max_chat_id", sa.String(80)),
        sa.Column("telegram_chat_id", sa.String(80)),
        sa.Column("last_inbound_at", sa.DateTime(timezone=True)),
        sa.Column("last_outbound_at", sa.DateTime(timezone=True)),
        sa.Column("last_outbound_read_at", sa.DateTime(timezone=True)),
        sa.Column("followup_needed", sa.Boolean(), nullable=False),
        sa.Column("followup_reason", sa.String(80)),
        sa.Column("v1_id", sa.String(36), unique=True),
        sa.Column("specs", sa.JSON(), nullable=False),
    )
    op.create_index("ix_deals_title", "deals", ["title"])
    op.create_index("ix_deals_stage_code", "deals", ["stage_code"])
    op.create_index("ix_deals_company_id", "deals", ["company_id"])
    op.create_index("ix_deals_contact_id", "deals", ["contact_id"])
    op.create_index("ix_deals_responsible_user_id", "deals", ["responsible_user_id"])
    op.create_index("ix_deals_next_contact_at", "deals", ["next_contact_at"])
    op.create_index("ix_deals_max_chat_id", "deals", ["max_chat_id"])
    op.create_index("ix_deals_telegram_chat_id", "deals", ["telegram_chat_id"])
    op.create_index("ix_deals_followup_needed", "deals", ["followup_needed"])

    op.create_table(
        "deal_stage_events",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("from_code", sa.String(40)),
        sa.Column("to_code", sa.String(40), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id")),
    )
    op.create_index("ix_deal_stage_events_deal_id", "deal_stage_events", ["deal_id"])

    op.create_table(
        "stored_files",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(120)),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64)),
        sa.Column("kind", sa.String(40), nullable=False),
    )
    op.create_index("ix_stored_files_deal_id", "stored_files", ["deal_id"])

    op.create_table(
        "messages",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("external_message_id", sa.String(255), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("sender_name", sa.String(160)),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("file_id", sa.Uuid(), sa.ForeignKey("stored_files.id")),
        sa.Column("extra", sa.JSON(), nullable=False),
        sa.UniqueConstraint("channel", "external_message_id", name="uq_messages_channel_ext"),
    )
    op.create_index("ix_messages_deal_id", "messages", ["deal_id"])
    op.create_index("ix_messages_channel", "messages", ["channel"])
    op.create_index("ix_messages_occurred_at", "messages", ["occurred_at"])

    op.create_table(
        "mailbox_state",
        sa.Column("folder", sa.String(80), primary_key=True),
        sa.Column("uidvalidity", sa.Integer()),
        sa.Column("uidnext", sa.Integer()),
        sa.Column("last_uid", sa.Integer(), nullable=False),
    )
    op.create_table(
        "email_threads",
        *_timestamps(),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id")),
        sa.Column("unread_count", sa.Integer(), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True)),
        sa.Column("participants", sa.Text()),
    )
    op.create_index("ix_email_threads_deal_id", "email_threads", ["deal_id"])
    op.create_index("ix_email_threads_contact_id", "email_threads", ["contact_id"])
    op.create_index("ix_email_threads_last_message_at", "email_threads", ["last_message_at"])

    op.create_table(
        "email_messages",
        *_timestamps(),
        sa.Column("thread_id", sa.Uuid(), sa.ForeignKey("email_threads.id"), nullable=False),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("message_id", sa.String(500), nullable=False, unique=True),
        sa.Column("in_reply_to", sa.String(500)),
        sa.Column("references", sa.Text()),
        sa.Column("imap_uid", sa.Integer()),
        sa.Column("folder", sa.String(80), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("from_addr", sa.String(255)),
        sa.Column("to_addr", sa.Text()),
        sa.Column("subject", sa.String(500)),
        sa.Column("body_text", sa.Text()),
        sa.Column("occurred_at", sa.DateTime(timezone=True)),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("raw_headers", sa.JSON(), nullable=False),
    )
    op.create_index("ix_email_messages_thread_id", "email_messages", ["thread_id"])
    op.create_index("ix_email_messages_deal_id", "email_messages", ["deal_id"])
    op.create_index("ix_email_messages_in_reply_to", "email_messages", ["in_reply_to"])
    op.create_index("ix_email_messages_occurred_at", "email_messages", ["occurred_at"])

    op.create_table(
        "quotes",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("number", sa.String(40), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("input_data", sa.JSON(), nullable=False),
        sa.Column("result_data", sa.JSON(), nullable=False),
        sa.Column("total_without_vat", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_with_vat", sa.Numeric(14, 2), nullable=False),
        sa.Column("purchase_rub", sa.Numeric(14, 2), nullable=False),
        sa.Column("screen_profit_rub", sa.Numeric(14, 2), nullable=False),
        sa.Column("frame_cost_rub", sa.Numeric(14, 2), nullable=False),
        sa.Column("profit_rub", sa.Numeric(14, 2), nullable=False),
        sa.Column("pdf_file_id", sa.Uuid(), sa.ForeignKey("stored_files.id")),
        sa.Column("v1_id", sa.String(36), unique=True),
    )
    op.create_index("ix_quotes_deal_id", "quotes", ["deal_id"])
    op.create_index("ix_quotes_number", "quotes", ["number"])

    op.create_table(
        "tasks",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("auto_key", sa.String(160), unique=True),
    )
    op.create_index("ix_tasks_deal_id", "tasks", ["deal_id"])
    op.create_index("ix_tasks_due_at", "tasks", ["due_at"])

    op.create_table(
        "invoices",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id"), nullable=False),
        sa.Column("number", sa.String(80), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("due_date", sa.Date()),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("company_inn", sa.String(12)),
    )
    op.create_index("ix_invoices_deal_id", "invoices", ["deal_id"])
    op.create_index("ix_invoices_company_inn", "invoices", ["company_inn"])

    op.create_table(
        "cashflow_entries",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("invoice_id", sa.Uuid(), sa.ForeignKey("invoices.id")),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("purpose", sa.String(500)),
        sa.Column("counterparty", sa.String(255)),
        sa.Column("inn", sa.String(12)),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("external_id", sa.String(120), unique=True),
    )
    op.create_index("ix_cashflow_entries_deal_id", "cashflow_entries", ["deal_id"])
    op.create_index("ix_cashflow_entries_invoice_id", "cashflow_entries", ["invoice_id"])
    op.create_index("ix_cashflow_entries_occurred_on", "cashflow_entries", ["occurred_on"])
    op.create_index("ix_cashflow_entries_inn", "cashflow_entries", ["inn"])

    op.create_table(
        "tenders",
        *_timestamps(),
        sa.Column("purchase_number", sa.String(80), nullable=False, unique=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("customer", sa.String(255)),
        sa.Column("amount", sa.Numeric(14, 2)),
        sa.Column("url", sa.String(500)),
        sa.Column("raw", sa.JSON(), nullable=False),
    )
    op.create_table(
        "integration_flags",
        sa.Column("key", sa.String(40), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("extra", sa.JSON(), nullable=False),
    )
    op.create_table(
        "number_counters",
        sa.Column("name", sa.String(40), primary_key=True),
        sa.Column("last_value", sa.Integer(), nullable=False),
    )
    op.create_table(
        "edo_documents",
        *_timestamps(),
        sa.Column("deal_id", sa.Uuid(), sa.ForeignKey("deals.id")),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("packet_note", sa.Text()),
    )
    op.create_index("ix_edo_documents_deal_id", "edo_documents", ["deal_id"])


def downgrade() -> None:
    for table in (
        "edo_documents",
        "number_counters",
        "integration_flags",
        "tenders",
        "cashflow_entries",
        "invoices",
        "tasks",
        "quotes",
        "email_messages",
        "email_threads",
        "mailbox_state",
        "messages",
        "stored_files",
        "deal_stage_events",
        "deals",
        "contacts",
        "companies",
        "pipeline_stages",
        "users",
    ):
        op.drop_table(table)
