from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.rag_model_preset import RagModelPreset
from app.db.repositories.base import SQLAlchemyRepository


class RagModelPresetRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_for_user(self, user_id: str) -> list[RagModelPreset]:
        stmt = (
            select(RagModelPreset)
            .where(RagModelPreset.user_id == user_id)
            .order_by(RagModelPreset.sort_order.asc(), RagModelPreset.created_at.asc())
        )
        r = await self.session.execute(stmt)
        return list(r.scalars().all())

    async def get_for_user(self, preset_id: str, user_id: str) -> RagModelPreset | None:
        stmt: Select[tuple[RagModelPreset]] = select(RagModelPreset).where(
            RagModelPreset.id == preset_id,
            RagModelPreset.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def max_sort_order(self, user_id: str) -> int:
        stmt = select(func.coalesce(func.max(RagModelPreset.sort_order), -1)).where(
            RagModelPreset.user_id == user_id
        )
        v = (await self.session.execute(stmt)).scalar_one()
        return int(v)

    async def create(
        self,
        *,
        user_id: str,
        name: str,
        provider: str,
        base_url: str | None,
        api_key: str | None,
        model: str,
        max_tokens: int,
        temperature: float,
        top_p: float | None,
    ) -> RagModelPreset:
        nxt = (await self.max_sort_order(user_id)) + 1
        row = RagModelPreset(
            user_id=user_id,
            name=name,
            sort_order=nxt,
            provider=provider,
            base_url=base_url,
            api_key=api_key,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def update(
        self,
        preset_id: str,
        user_id: str,
        *,
        name: str | None = None,
        provider: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        clear_api_key: bool = False,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
    ) -> RagModelPreset | None:
        row = await self.get_for_user(preset_id, user_id)
        if row is None:
            return None
        values: dict[str, Any] = {"updated_at": datetime.now(tz=UTC)}
        if name is not None:
            values["name"] = name
        if provider is not None:
            values["provider"] = provider
        if base_url is not None:
            values["base_url"] = base_url
        if clear_api_key:
            values["api_key"] = None
        elif api_key is not None:
            if api_key.strip():
                values["api_key"] = api_key.strip()
        if model is not None:
            values["model"] = model
        if max_tokens is not None:
            values["max_tokens"] = max_tokens
        if temperature is not None:
            values["temperature"] = temperature
        if top_p is not None:
            values["top_p"] = top_p
        await self.session.execute(
            update(RagModelPreset)
            .where(RagModelPreset.id == preset_id, RagModelPreset.user_id == user_id)
            .values(**values)
        )
        return await self.get_for_user(preset_id, user_id)

    async def delete(self, preset_id: str, user_id: str) -> bool:
        r = await self.session.execute(
            delete(RagModelPreset).where(
                RagModelPreset.id == preset_id,
                RagModelPreset.user_id == user_id,
            )
        )
        return r.rowcount > 0

    async def reorder(self, user_id: str, ordered_ids: list[str]) -> None:
        for i, pid in enumerate(ordered_ids):
            await self.session.execute(
                update(RagModelPreset)
                .where(RagModelPreset.id == pid, RagModelPreset.user_id == user_id)
                .values(sort_order=i, updated_at=datetime.now(tz=UTC))
            )
