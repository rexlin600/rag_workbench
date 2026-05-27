"""Service-to-service token utilities for capability endpoint authentication."""
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Header, HTTPException
from jose import JWTError, jwt

from core.config import CAPABILITY_TOKEN_EXPIRE_HOURS, JWT_ALGORITHM, JWT_SECRET_KEY

_ISSUER = "lite_platform"
_TOKEN_TYPE = "service"


def create_service_token(client_id: str) -> str:
    expire = datetime.now(UTC) + timedelta(hours=CAPABILITY_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": client_id,
        "type": _TOKEN_TYPE,
        "iss": _ISSUER,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


async def verify_service_token(
    authorization: Annotated[str, Header(alias="Authorization")] = "",
) -> str:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing service token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid service token") from exc
    if payload.get("iss") != _ISSUER:
        raise HTTPException(status_code=401, detail="Invalid token issuer")
    if payload.get("type") != _TOKEN_TYPE:
        raise HTTPException(status_code=403, detail="Not a service token")
    return payload.get("sub", "")
