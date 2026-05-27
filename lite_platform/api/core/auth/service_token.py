"""FastAPI dependency for verifying service-to-service tokens on capability endpoints."""
from typing import Annotated

from fastapi import Header, HTTPException
from jose import JWTError, jwt

from core.config import JWT_ALGORITHM, JWT_SECRET_KEY

_ISSUER = "lite_platform"
_TOKEN_TYPE = "service"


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
