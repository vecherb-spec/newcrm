"""Mark boss questions answered when a later reply already exists.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("boss_messages", sa.Column("author_name", sa.String(160)))
    op.execute(
        sa.text(
            """
            UPDATE boss_messages
            SET status = 'answered'
            WHERE direction = 'user'
              AND status <> 'answered'
              AND EXISTS (
                SELECT 1 FROM boss_messages AS reply
                WHERE reply.lead_id = boss_messages.lead_id
                  AND reply.direction = 'boss'
                  AND (
                    reply.created_at > boss_messages.created_at
                    OR (
                      reply.created_at = boss_messages.created_at
                      AND reply.id > boss_messages.id
                    )
                  )
              )
            """
        )
    )


def downgrade() -> None:
    op.drop_column("boss_messages", "author_name")
