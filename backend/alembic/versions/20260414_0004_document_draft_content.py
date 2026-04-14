"""document 增加 draft_content、vector_synced_at、updated_at

Revision ID: 20260414_0004
Revises: 20260413_0003
Create Date: 2026-04-14
"""

from alembic import op
import sqlalchemy as sa


revision = "20260414_0004"
down_revision = "20260413_0003"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.add_column(
        "document",
        sa.Column("draft_content", sa.JSON(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "document",
        sa.Column("vector_synced_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "document",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("document", "updated_at", schema=SCHEMA)
    op.drop_column("document", "vector_synced_at", schema=SCHEMA)
    op.drop_column("document", "draft_content", schema=SCHEMA)
