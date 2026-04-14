"""document_library 表与 document.library_id

Revision ID: 20260415_0005
Revises: 20260414_0004
Create Date: 2026-04-15
"""

from alembic import op
import sqlalchemy as sa


revision = "20260415_0005"
down_revision = "20260414_0004"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.create_table(
        "document_library",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("kb_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=1024), nullable=True),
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
            ["tenant_id"],
            [f"{SCHEMA}.tenant.id"],
            ondelete="CASCADE",
            name="fk_document_library_tenant_id_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["kb_id"],
            [f"{SCHEMA}.knowledge_base.id"],
            ondelete="CASCADE",
            name="fk_document_library_kb_id_knowledge_base",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_library"),
        schema=SCHEMA,
    )
    op.create_index("ix_document_library_tenant_id", "document_library", ["tenant_id"], unique=False, schema=SCHEMA)
    op.create_index("ix_document_library_kb_id", "document_library", ["kb_id"], unique=False, schema=SCHEMA)

    op.add_column("document", sa.Column("library_id", sa.String(length=36), nullable=True), schema=SCHEMA)
    op.create_index("ix_document_library_id", "document", ["library_id"], unique=False, schema=SCHEMA)
    op.create_foreign_key(
        "fk_document_library_id_document_library",
        "document",
        "document_library",
        ["library_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_document_library_id_document_library", "document", schema=SCHEMA, type_="foreignkey")
    op.drop_index("ix_document_library_id", table_name="document", schema=SCHEMA)
    op.drop_column("document", "library_id", schema=SCHEMA)

    op.drop_index("ix_document_library_kb_id", table_name="document_library", schema=SCHEMA)
    op.drop_index("ix_document_library_tenant_id", table_name="document_library", schema=SCHEMA)
    op.drop_table("document_library", schema=SCHEMA)
