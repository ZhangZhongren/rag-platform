from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

try:
    import bcrypt
    import jwt
    from jwt.exceptions import PyJWTError
except ImportError as e:
    raise ImportError(
        '认证依赖未安装。请在 backend 目录执行: pip install "pyjwt>=2.9" "bcrypt>=4.2" '
        "或 pip install -e ."
    ) from e

from app.core.config import get_settings

__all__ = ["PyJWTError", "hash_password", "verify_password", "create_access_token", "decode_access_token"]


def _hs256_signing_key(secret: str) -> bytes:
    """HS256 需至少 32 字节密钥；较短字符串经 SHA-256 派生，避免 PyJWT 的 InsecureKeyLengthWarning。"""
    raw = secret.encode("utf-8")
    if len(raw) >= 32:
        return raw
    return hashlib.sha256(raw).digest()


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(plain: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def create_access_token(*, subject: str, role: str) -> str:
    settings = get_settings()
    exp = datetime.now(tz=UTC) + timedelta(minutes=settings.auth.jwt_expire_minutes)
    payload = {"sub": subject, "role": role, "exp": exp}
    return jwt.encode(payload, _hs256_signing_key(settings.auth.jwt_secret), algorithm="HS256")


def decode_access_token(token: str) -> dict[str, str]:
    settings = get_settings()
    data = jwt.decode(token, _hs256_signing_key(settings.auth.jwt_secret), algorithms=["HS256"])
    sub = data.get("sub")
    role = data.get("role")
    if not isinstance(sub, str) or not isinstance(role, str):
        raise PyJWTError("invalid payload")
    return {"sub": sub, "role": role}
