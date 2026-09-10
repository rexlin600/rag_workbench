"""Security utilities for password hashing and JWT handling."""

from datetime import UTC, datetime, timedelta
from typing import Any, Dict, Optional

import bcrypt
from jose import JWTError, jwt

from rag_workbench.core.config import JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_ISSUER, JWT_SECRET_KEY


def hash_password(password: str) -> str:
    pwd = password.encode('utf-8')[:72]
    return bcrypt.hashpw(pwd, bcrypt.gensalt(rounds=12)).decode('utf-8')


def verify_password(password: str, password_hash: str) -> bool:
    pwd = password.encode('utf-8')[:72]
    return bcrypt.checkpw(pwd, password_hash.encode('utf-8'))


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
