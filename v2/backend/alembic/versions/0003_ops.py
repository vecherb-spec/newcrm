"""Legal entities, cash accounts, USD rates and assistant queue.

Revision ID: 0003_ops
Revises: 0002_modules
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_ops"
down_revision: Union[str, Sequence[str], None] = "0002_modules"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.add_column(
        "assistant_messages",
        sa.Column("status", sa.String(20), nullable=False, server_default="answered"),
    )
    op.create_index("ix_assistant_messages_status", "assistant_messages", ["status"])

    op.create_table(
        "legal_entities",
        *_timestamps(),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False, server_default="ooo"),
        sa.Column("inn", sa.String(12)),
        sa.Column("kpp", sa.String(9)),
        sa.Column("ogrn", sa.String(15)),
        sa.Column("legal_address", sa.Text()),
        sa.Column("director", sa.String(160)),
        sa.Column("bank_name", sa.String(255)),
        sa.Column("bank_bik", sa.String(9)),
        sa.Column("bank_inn", sa.String(12)),
        sa.Column("bank_kpp", sa.String(9)),
        sa.Column("bank_account", sa.String(34)),
        sa.Column("bank_corr_account", sa.String(34)),
        sa.Column("phone", sa.String(40)),
        sa.Column("email", sa.String(255)),
        sa.Column("vat_mode", sa.String(20), nullable=False, server_default="vat22"),
        sa.Column("brand", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_legal_entities_code", "legal_entities", ["code"])

    op.create_table(
        "cash_accounts",
        *_timestamps(),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("legal_code", sa.String(40), nullable=False),
        sa.Column("bank_name", sa.String(255)),
        sa.Column("account_number", sa.String(34)),
        sa.Column("opening_balance", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("source", sa.String(20), nullable=False, server_default="manual"),
    )
    op.create_index("ix_cash_accounts_legal_code", "cash_accounts", ["legal_code"])

    op.create_table(
        "usd_rates",
        *_timestamps(),
        sa.Column("rate", sa.Numeric(12, 6), nullable=False),
        sa.Column("rate_date", sa.String(20), nullable=False),
        sa.Column("previous_rate", sa.Numeric(12, 6)),
        sa.Column("source", sa.String(40), nullable=False, server_default="cbr"),
    )
    op.create_index("ix_usd_rates_rate_date", "usd_rates", ["rate_date"])

    op.add_column("cashflow_entries", sa.Column("account_id", sa.Uuid(), sa.ForeignKey("cash_accounts.id")))
    op.create_index("ix_cashflow_entries_account_id", "cashflow_entries", ["account_id"])


def downgrade() -> None:
    op.drop_index("ix_cashflow_entries_account_id", table_name="cashflow_entries")
    op.drop_column("cashflow_entries", "account_id")
    op.drop_index("ix_usd_rates_rate_date", table_name="usd_rates")
    op.drop_table("usd_rates")
    op.drop_index("ix_cash_accounts_legal_code", table_name="cash_accounts")
    op.drop_table("cash_accounts")
    op.drop_index("ix_legal_entities_code", table_name="legal_entities")
    op.drop_table("legal_entities")
    op.drop_index("ix_assistant_messages_status", table_name="assistant_messages")
    op.drop_column("assistant_messages", "status")
