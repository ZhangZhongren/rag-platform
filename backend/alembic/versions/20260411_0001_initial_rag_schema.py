"""initial rag schema

Revision ID: 20260411_0001
Revises: None
Create Date: 2026-04-11 23:50:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260411_0001"
down_revision = None
branch_labels = None
depends_on = None


SCHEMA = "rag"


def upgrade() -> None:
    op.execute(sa.text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))

    op.create_table(
        "tenant",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_tenant"),
        sa.UniqueConstraint("name", name="uq_tenant_name"),
        schema=SCHEMA,
    )

    op.create_table(
        "knowledge_base",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=1024), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], [f"{SCHEMA}.tenant.id"], ondelete="CASCADE", name="fk_knowledge_base_tenant_id_tenant"),
        sa.PrimaryKeyConstraint("id", name="pk_knowledge_base"),
        schema=SCHEMA,
    )
    op.create_index("ix_knowledge_base_tenant_id", "knowledge_base", ["tenant_id"], unique=False, schema=SCHEMA)

    op.create_table(
        "document",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=False),
        sa.Column("source_uri", sa.String(length=1024), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["kb_id"], [f"{SCHEMA}.knowledge_base.id"], ondelete="CASCADE", name="fk_document_kb_id_knowledge_base"),
        sa.PrimaryKeyConstraint("id", name="pk_document"),
        schema=SCHEMA,
    )
    op.create_index("ix_document_kb_id", "document", ["kb_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_document_tenant_id", "document", ["tenant_id"], unique=False, schema=SCHEMA)

    op.create_table(
        "chunk",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], [f"{SCHEMA}.document.id"], ondelete="CASCADE", name="fk_chunk_document_id_document"),
        sa.PrimaryKeyConstraint("id", name="pk_chunk"),
        schema=SCHEMA,
    )
    op.create_index("ix_chunk_document_id", "chunk", ["document_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_chunk_kb_id", "chunk", ["kb_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_chunk_tenant_id", "chunk", ["tenant_id"], unique=False, schema=SCHEMA)

    op.create_table(
        "ingestion_task",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.String(length=1024), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], [f"{SCHEMA}.document.id"], ondelete="CASCADE", name="fk_ingestion_task_document_id_document"),
        sa.PrimaryKeyConstraint("id", name="pk_ingestion_task"),
        schema=SCHEMA,
    )
    op.create_index("ix_ingestion_task_document_id", "ingestion_task", ["document_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_ingestion_task_kb_id", "ingestion_task", ["kb_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_ingestion_task_tenant_id", "ingestion_task", ["tenant_id"], unique=False, schema=SCHEMA)

    op.create_table(
        "config_instance",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=True),
        sa.Column("module", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_config_instance"),
        schema=SCHEMA,
    )
    op.create_index("ix_config_instance_kb_id", "config_instance", ["kb_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_config_instance_module", "config_instance", ["module"], unique=False, schema=SCHEMA)
    op.create_index("ix_config_instance_tenant_id", "config_instance", ["tenant_id"], unique=False, schema=SCHEMA)

    op.create_table(
        "retrieval_log",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=False),
        sa.Column("query_text", sa.String(length=2048), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("result_payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_retrieval_log"),
        schema=SCHEMA,
    )
    op.create_index("ix_retrieval_log_kb_id", "retrieval_log", ["kb_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_retrieval_log_tenant_id", "retrieval_log", ["tenant_id"], unique=False, schema=SCHEMA)


def downgrade() -> None:
    op.drop_index("ix_retrieval_log_tenant_id", table_name="retrieval_log", schema=SCHEMA)
    op.drop_index("ix_retrieval_log_kb_id", table_name="retrieval_log", schema=SCHEMA)
    op.drop_table("retrieval_log", schema=SCHEMA)

    op.drop_index("ix_config_instance_tenant_id", table_name="config_instance", schema=SCHEMA)
    op.drop_index("ix_config_instance_module", table_name="config_instance", schema=SCHEMA)
    op.drop_index("ix_config_instance_kb_id", table_name="config_instance", schema=SCHEMA)
    op.drop_table("config_instance", schema=SCHEMA)

    op.drop_index("ix_ingestion_task_tenant_id", table_name="ingestion_task", schema=SCHEMA)
    op.drop_index("ix_ingestion_task_kb_id", table_name="ingestion_task", schema=SCHEMA)
    op.drop_index("ix_ingestion_task_document_id", table_name="ingestion_task", schema=SCHEMA)
    op.drop_table("ingestion_task", schema=SCHEMA)

    op.drop_index("ix_chunk_tenant_id", table_name="chunk", schema=SCHEMA)
    op.drop_index("ix_chunk_kb_id", table_name="chunk", schema=SCHEMA)
    op.drop_index("ix_chunk_document_id", table_name="chunk", schema=SCHEMA)
    op.drop_table("chunk", schema=SCHEMA)

    op.drop_index("ix_document_tenant_id", table_name="document", schema=SCHEMA)
    op.drop_index("ix_document_kb_id", table_name="document", schema=SCHEMA)
    op.drop_table("document", schema=SCHEMA)

    op.drop_index("ix_knowledge_base_tenant_id", table_name="knowledge_base", schema=SCHEMA)
    op.drop_table("knowledge_base", schema=SCHEMA)

    op.drop_table("tenant", schema=SCHEMA)
