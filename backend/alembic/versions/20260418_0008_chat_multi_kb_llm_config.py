"""chat_conversation 多知识库顺序与 LLM 配置 JSON

Revision ID: 20260418_0008
Revises: 20260417_0007
Create Date: 2026-04-18
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "20260418_0008"
down_revision = "20260417_0007"
branch_labels = None
depends_on = None

SCHEMA = "rag"


def upgrade() -> None:
    op.add_column(
        "chat_conversation",
        sa.Column("kb_ids_json", sa.Text(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "chat_conversation",
        sa.Column("llm_config_json", sa.Text(), nullable=True),
        schema=SCHEMA,
    )

    conn = op.get_bind()
    rows = conn.execute(sa.text(f'SELECT id, kb_id, llm_model FROM "{SCHEMA}".chat_conversation')).fetchall()
    for id_, kb_id, llm_model in rows:
        kb_ids = json.dumps([kb_id], ensure_ascii=False)
        cfg = json.dumps(
            {
                "provider": "openai_compatible",
                "base_url": None,
                "api_key": None,
                "model": (llm_model or "gpt-4o-mini"),
                "max_tokens": 4096,
                "temperature": 0.3,
                "top_p": None,
            },
            ensure_ascii=False,
        )
        conn.execute(
            sa.text(
                f'UPDATE "{SCHEMA}".chat_conversation '
                "SET kb_ids_json = :kj, llm_config_json = :lc WHERE id = :id"
            ),
            {"kj": kb_ids, "lc": cfg, "id": id_},
        )


def downgrade() -> None:
    op.drop_column("chat_conversation", "llm_config_json", schema=SCHEMA)
    op.drop_column("chat_conversation", "kb_ids_json", schema=SCHEMA)
