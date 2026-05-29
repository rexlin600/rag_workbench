"""Security utilities for password hashing and JWT handling."""

from datetime import UTC, datetime, timedelta
from typing import Any, Dict, Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from graphrag_app.core.config import JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_ISSUER, JWT_SECRET_KEY

# 使用 bcrypt_and_pbkdf2_sha256 或单独的 bcrypt，并设置 truncate_error=True
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    truncate_error=True,  # 自动截断超过72字节的密码
    bcrypt__rounds=12,
)


def hash_password(password: str) -> str:
    # bcrypt 限制密码最长 72 字节，需要截断
    if isinstance(password, str):
        password = password.encode('utf-8')
    if len(password) > 72:
        password = password[:72]
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    # bcrypt 限制密码最长 72 字节，需要截断
    if isinstance(password, str):
        password = password.encode('utf-8')
    if len(password) > 72:
        password = password[:72]
    return pwd_context.verify(password, password_hash)


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(UTC) + (expires_delta or timedelta(minutes=JWT_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "iss": JWT_ISSUER})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    return jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])


def is_token_invalid(token: str) -> bool:
    try:
        decode_access_token(token)
        return False
    except JWTError:
        return True
