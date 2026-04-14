"""RAG 模型预设、用户默认检索配置、对话关联预设

Revision ID: 20260419_0009
Revises: 20260418_0008
Create Date: 2026-04-19
"""

import sqlalchemy as sa
from alembic import op

revision = "20260419_0009"
down_revision = "20260418_0008"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.create_table(
        "rag_model_preset",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="openai_compatible"),
        sa.Column("base_url", sa.Text(), nullable=True),
        sa.Column("api_key", sa.Text(), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=False, server_default="4096"),
        sa.Column("temperature", sa.Float(), nullable=False, server_default="0.3"),
        sa.Column("top_p", sa.Float(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_rag_model_preset"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.app_user.id"],
            name="fk_rag_model_preset_user_id_app_user",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_rag_model_preset_user_id_sort",
        "rag_model_preset",
        ["user_id", "sort_order"],
        schema=SCHEMA,
    )

    op.add_column(
        "app_user",
        sa.Column("rag_default_kb_ids_json", sa.Text(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "app_user",
        sa.Column("rag_default_model_preset_id", sa.String(length=36), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_app_user_rag_default_model_preset",
        "app_user",
        "rag_model_preset",
        ["rag_default_model_preset_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )

    op.add_column(
        "chat_conversation",
        sa.Column("model_preset_id", sa.String(length=36), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_chat_conversation_model_preset",
        "chat_conversation",
        "rag_model_preset",
        ["model_preset_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_chat_conversation_model_preset",
        "chat_conversation",
        schema=SCHEMA,
        type_="foreignkey",
    )
    op.drop_column("chat_conversation", "model_preset_id", schema=SCHEMA)

    op.drop_constraint(
        "fk_app_user_rag_default_model_preset",
        "app_user",
        schema=SCHEMA,
        type_="foreignkey",
    )
    op.drop_column("app_user", "rag_default_model_preset_id", schema=SCHEMA)
    op.drop_column("app_user", "rag_default_kb_ids_json", schema=SCHEMA)

    op.drop_index("ix_rag_model_preset_user_id_sort", table_name="rag_model_preset", schema=SCHEMA)
    op.drop_table("rag_model_preset", schema=SCHEMA)
