from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_admin_user, get_current_user, get_session, get_user_repository
from app.api.schemas.auth import LoginRequest, TokenResponse, UserCreateRequest, UserOut
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository

login_router = APIRouter(tags=["auth"])
current_user_router = APIRouter(tags=["auth"])
admin_users_router = APIRouter(tags=["auth"])


@login_router.post("/auth/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    repo = UserRepository(session)
    user = await repo.get_by_username(body.username.strip())
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    # 与 .env CRLF 等处理一致，避免复制粘贴带入 \r 导致校验失败
    pwd_in = body.password.replace("\r", "")
    if not verify_password(pwd_in, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    token = create_access_token(subject=user.username, role=user.role)
    return TokenResponse(access_token=token)


@current_user_router.get("/auth/me", response_model=UserOut)
async def me(current: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current)


@admin_users_router.get("/auth/users", response_model=list[UserOut])
async def list_users(
    _: User = Depends(get_admin_user),
    repo: UserRepository = Depends(get_user_repository),
) -> list[UserOut]:
    rows = await repo.list_all()
    return [UserOut.model_validate(u) for u in rows]


@admin_users_router.post("/auth/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreateRequest,
    _: User = Depends(get_admin_user),
    repo: UserRepository = Depends(get_user_repository),
) -> UserOut:
    username = body.username.strip()
    existing = await repo.get_by_username(username)
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="用户名已存在")
    user = await repo.create(
        username=username,
        password_hash=hash_password(body.password),
        role="user",
        is_active=True,
    )
    return UserOut.model_validate(user)
