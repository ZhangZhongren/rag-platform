from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User
from app.db.repositories.base import SQLAlchemyRepository


class UserRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def count(self) -> int:
        stmt = select(func.count()).select_from(User)
        return int((await self.session.execute(stmt)).scalar_one())

    async def get_by_username(self, username: str) -> User | None:
        stmt: Select[tuple[User]] = select(User).where(User.username == username)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_id(self, user_id: str) -> User | None:
        stmt: Select[tuple[User]] = select(User).where(User.id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_all(self) -> list[User]:
        stmt = select(User).order_by(User.created_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        username: str,
        password_hash: str,
        role: str = "user",
        is_active: bool = True,
    ) -> User:
        entity = User(username=username, password_hash=password_hash, role=role, is_active=is_active)
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def update_rag_defaults(
        self,
        user_id: str,
        *,
        rag_default_kb_ids_json: str | None = None,
        rag_default_model_preset_id: str | None = None,
        set_preset_null: bool = False,
    ) -> None:
        values: dict[str, object] = {}
        if rag_default_kb_ids_json is not None:
            values["rag_default_kb_ids_json"] = rag_default_kb_ids_json
        if set_preset_null:
            values["rag_default_model_preset_id"] = None
        elif rag_default_model_preset_id is not None:
            values["rag_default_model_preset_id"] = rag_default_model_preset_id
        if not values:
            return
        await self.session.execute(update(User).where(User.id == user_id).values(**values))

    async def update_rag_profile_fields(self, user_id: str, values: dict[str, Any]) -> None:
        if not values:
            return
        await self.session.execute(update(User).where(User.id == user_id).values(**values))
