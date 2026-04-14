"""retrieval_log 增加 latency_ms

Revision ID: 20260413_0003
Revises: 20260412_0002
Create Date: 2026-04-13
"""

from alembic import op
import sqlalchemy as sa


revision = "20260413_0003"
down_revision = "20260412_0002"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.add_column(
        "retrieval_log",
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("retrieval_log", "latency_ms", schema=SCHEMA)
