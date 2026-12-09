"""Medialive commercial offers, legal entities, office templates and boss chat.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def upgrade() -> None:
    op.create_table(
        "number_counters",
        sa.Column("name", sa.String(40), primary_key=True),
        sa.Column("last_value", sa.Integer(), nullable=False),
    )
    op.create_table(
        "legal_entities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("inn", sa.String(12), nullable=False),
        sa.Column("kpp", sa.String(9)),
        sa.Column("ogrn", sa.String(15)),
        sa.Column("address", sa.Text()),
        sa.Column("bank_name", sa.String(255)),
        sa.Column("bank_account", sa.String(34)),
        sa.Column("bank_corr_account", sa.String(34)),
        sa.Column("bik", sa.String(9)),
        sa.Column("phone", sa.String(40)),
        sa.Column("email", sa.String(255)),
        sa.Column("director_name", sa.String(160)),
        sa.Column("director_title", sa.String(160)),
        sa.Column("edo", sa.String(120)),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
    )
    op.add_column("leads", sa.Column("application_number", sa.Integer()))
    op.add_column("leads", sa.Column("legal_entity_id", sa.Uuid()))
    op.create_index("ix_leads_application_number", "leads", ["application_number"], unique=True)
    op.create_foreign_key(
        "fk_leads_legal_entity_id_legal_entities",
        "leads",
        "legal_entities",
        ["legal_entity_id"],
        ["id"],
    )
    op.create_table(
        "screen_quotes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("number", sa.String(40), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("input_data", sa.JSON(), nullable=False),
        sa.Column("result_data", sa.JSON(), nullable=False),
        sa.Column("total_without_vat", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_with_vat", sa.Numeric(14, 2), nullable=False),
        sa.Column("purchase_rub", sa.Numeric(14, 2), nullable=False),
        sa.Column("profit_rub", sa.Numeric(14, 2), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_screen_quotes_lead_id", "screen_quotes", ["lead_id"])
    op.create_index("ix_screen_quotes_number", "screen_quotes", ["number"])
    op.create_table(
        "quote_dispatches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("quote_id", sa.Uuid(), sa.ForeignKey("screen_quotes.id"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("connection_id", sa.Integer(), nullable=False),
        sa.Column("chat_id", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("external_message_id", sa.String(80)),
        sa.Column("file_name_confirmed", sa.String(255)),
        sa.Column("sent_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_quote_dispatches_lead_id", "quote_dispatches", ["lead_id"])
    op.create_index("ix_quote_dispatches_quote_id", "quote_dispatches", ["quote_id"])
    op.create_table(
        "boss_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_boss_messages_lead_id", "boss_messages", ["lead_id"])
    op.create_table(
        "office_templates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id")),
        sa.Column("quote_id", sa.Uuid(), sa.ForeignKey("screen_quotes.id")),
        sa.Column("number", sa.String(40), nullable=False, unique=True),
        sa.Column("supplier", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("total_rub", sa.Numeric(14, 2), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_purchase_orders_lead_id", "purchase_orders", ["lead_id"])
    op.create_table(
        "purchase_lines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("purchase_orders.id"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_cost_rub", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_rub", sa.Numeric(14, 2), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_purchase_lines_order_id", "purchase_lines", ["order_id"])
    op.create_table(
        "rental_bookings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("leads.id")),
        sa.Column("quote_id", sa.Uuid(), sa.ForeignKey("screen_quotes.id")),
        sa.Column("sku_code", sa.String(80), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("start_on", sa.Date()),
        sa.Column("end_on", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_rental_bookings_lead_id", "rental_bookings", ["lead_id"])


def downgrade() -> None:
    for table in (
        "rental_bookings",
        "purchase_lines",
        "purchase_orders",
        "office_templates",
        "boss_messages",
        "quote_dispatches",
        "screen_quotes",
    ):
        op.drop_table(table)
    op.drop_constraint("fk_leads_legal_entity_id_legal_entities", "leads", type_="foreignkey")
    op.drop_index("ix_leads_application_number", table_name="leads")
    op.drop_column("leads", "legal_entity_id")
    op.drop_column("leads", "application_number")
    op.drop_table("legal_entities")
    op.drop_table("number_counters")
