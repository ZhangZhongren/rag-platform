"""enable pgvector extension

Revision ID: 20260412_0002
Revises: 20260411_0001
Create Date: 2026-04-12
"""

from alembic import op
import sqlalchemy as sa


revision = "20260412_0002"
down_revision = "20260411_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))


def downgrade() -> None:
    # 扩展可能被同一实例上的其他库共享；降级时不 DROP，避免误伤共享开发库。
    pass
