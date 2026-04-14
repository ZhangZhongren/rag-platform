"""RAG 系统提示词预设与用户默认

Revision ID: 20260421_0011
Revises: 20260420_0010
Create Date: 2026-04-21
"""

import sqlalchemy as sa
from alembic import op

revision = "20260421_0011"
down_revision = "20260420_0010"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.create_table(
        "rag_system_prompt",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prompt_rag", sa.Text(), nullable=False),
        sa.Column("prompt_no_kb", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rag_system_prompt"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.app_user.id"],
            name="fk_rag_system_prompt_user_id_app_user",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_rag_system_prompt_user_id_sort",
        "rag_system_prompt",
        ["user_id", "sort_order"],
        schema=SCHEMA,
    )

    op.add_column(
        "app_user",
        sa.Column("rag_default_system_prompt_id", sa.String(length=36), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_app_user_rag_default_system_prompt",
        "app_user",
        "rag_system_prompt",
        ["rag_default_system_prompt_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_app_user_rag_default_system_prompt",
        "app_user",
        schema=SCHEMA,
        type_="foreignkey",
    )
    op.drop_column("app_user", "rag_default_system_prompt_id", schema=SCHEMA)

    op.drop_index("ix_rag_system_prompt_user_id_sort", table_name="rag_system_prompt", schema=SCHEMA)
    op.drop_table("rag_system_prompt", schema=SCHEMA)
