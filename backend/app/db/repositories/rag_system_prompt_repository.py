from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.rag_system_prompt import RagSystemPrompt
from app.db.repositories.base import SQLAlchemyRepository


class RagSystemPromptRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_for_user(self, user_id: str) -> list[RagSystemPrompt]:
        stmt = (
            select(RagSystemPrompt)
            .where(RagSystemPrompt.user_id == user_id)
            .order_by(RagSystemPrompt.sort_order.asc(), RagSystemPrompt.created_at.asc())
        )
        r = await self.session.execute(stmt)
        return list(r.scalars().all())

    async def get_for_user(self, prompt_id: str, user_id: str) -> RagSystemPrompt | None:
        stmt: Select[tuple[RagSystemPrompt]] = select(RagSystemPrompt).where(
            RagSystemPrompt.id == prompt_id,
            RagSystemPrompt.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def max_sort_order(self, user_id: str) -> int:
        stmt = select(func.coalesce(func.max(RagSystemPrompt.sort_order), -1)).where(
            RagSystemPrompt.user_id == user_id
        )
        v = (await self.session.execute(stmt)).scalar_one()
        return int(v)

    async def create(
        self,
        *,
        user_id: str,
        name: str,
        prompt_rag: str,
        prompt_no_kb: str | None,
    ) -> RagSystemPrompt:
        nxt = (await self.max_sort_order(user_id)) + 1
        row = RagSystemPrompt(
            user_id=user_id,
            name=name,
            sort_order=nxt,
            prompt_rag=prompt_rag,
            prompt_no_kb=prompt_no_kb,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def update(
        self,
        prompt_id: str,
        user_id: str,
        *,
        name: str | None = None,
        prompt_rag: str | None = None,
        prompt_no_kb: str | None = None,
        clear_prompt_no_kb: bool = False,
    ) -> RagSystemPrompt | None:
        row = await self.get_for_user(prompt_id, user_id)
        if row is None:
            return None
        values: dict[str, Any] = {"updated_at": datetime.now(tz=UTC)}
        if name is not None:
            values["name"] = name
        if prompt_rag is not None:
            values["prompt_rag"] = prompt_rag
        if clear_prompt_no_kb:
            values["prompt_no_kb"] = None
        elif prompt_no_kb is not None:
            values["prompt_no_kb"] = prompt_no_kb
        await self.session.execute(
            update(RagSystemPrompt)
            .where(RagSystemPrompt.id == prompt_id, RagSystemPrompt.user_id == user_id)
            .values(**values)
        )
        return await self.get_for_user(prompt_id, user_id)

    async def delete(self, prompt_id: str, user_id: str) -> bool:
        r = await self.session.execute(
            delete(RagSystemPrompt).where(
                RagSystemPrompt.id == prompt_id,
                RagSystemPrompt.user_id == user_id,
            )
        )
        return r.rowcount > 0

    async def reorder(self, user_id: str, ordered_ids: list[str]) -> None:
        for i, pid in enumerate(ordered_ids):
            await self.session.execute(
                update(RagSystemPrompt)
                .where(RagSystemPrompt.id == pid, RagSystemPrompt.user_id == user_id)
                .values(sort_order=i, updated_at=datetime.now(tz=UTC))
            )
