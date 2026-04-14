"""知识对话与用户反馈表

Revision ID: 20260417_0007
Revises: 20260416_0006
Create Date: 2026-04-17
"""

from alembic import op
import sqlalchemy as sa


revision = "20260417_0007"
down_revision = "20260416_0006"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.create_table(
        "chat_conversation",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False, server_default="新对话"),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=False),
        sa.Column("llm_model", sa.String(length=128), nullable=False, server_default="gpt-4o-mini"),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.app_user.id"],
            ondelete="CASCADE",
            name="fk_chat_conversation_user_id_app_user",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_conversation"),
        schema=SCHEMA,
    )
    op.create_index("ix_chat_conversation_user_id", "chat_conversation", ["user_id"], unique=False, schema=SCHEMA)

    op.create_table(
        "chat_message",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sources_json", sa.Text(), nullable=True),
        sa.Column("liked", sa.Boolean(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            [f"{SCHEMA}.chat_conversation.id"],
            ondelete="CASCADE",
            name="fk_chat_message_conversation_id_chat_conversation",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_message"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_chat_message_conversation_id",
        "chat_message",
        ["conversation_id"],
        unique=False,
        schema=SCHEMA,
    )

    op.create_table(
        "chat_feedback",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("user_message_id", sa.String(length=36), nullable=False),
        sa.Column("assistant_message_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=False),
        sa.Column("kb_name", sa.String(length=255), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("sources_json", sa.Text(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.app_user.id"],
            ondelete="CASCADE",
            name="fk_chat_feedback_user_id_app_user",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            [f"{SCHEMA}.chat_conversation.id"],
            ondelete="CASCADE",
            name="fk_chat_feedback_conversation_id_chat_conversation",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_feedback"),
        schema=SCHEMA,
    )
    op.create_index("ix_chat_feedback_created_at", "chat_feedback", ["created_at"], unique=False, schema=SCHEMA)
    op.create_index("ix_chat_feedback_user_id", "chat_feedback", ["user_id"], unique=False, schema=SCHEMA)


def downgrade() -> None:
    op.drop_index("ix_chat_feedback_user_id", table_name="chat_feedback", schema=SCHEMA)
    op.drop_index("ix_chat_feedback_created_at", table_name="chat_feedback", schema=SCHEMA)
    op.drop_table("chat_feedback", schema=SCHEMA)
    op.drop_index("ix_chat_message_conversation_id", table_name="chat_message", schema=SCHEMA)
    op.drop_table("chat_message", schema=SCHEMA)
    op.drop_index("ix_chat_conversation_user_id", table_name="chat_conversation", schema=SCHEMA)
    op.drop_table("chat_conversation", schema=SCHEMA)
