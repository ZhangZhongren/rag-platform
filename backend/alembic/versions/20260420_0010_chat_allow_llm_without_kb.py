"""chat_conversation 未检索到知识时是否仍调用大模型

Revision ID: 20260420_0010
Revises: 20260419_0009
Create Date: 2026-04-20
"""

import sqlalchemy as sa
from alembic import op

revision = "20260420_0010"
down_revision = "20260419_0009"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.add_column(
        "chat_conversation",
        sa.Column(
            "allow_llm_without_kb",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("chat_conversation", "allow_llm_without_kb", schema=SCHEMA)
