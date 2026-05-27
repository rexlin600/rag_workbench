"""POST /api/v1/capability/token — 颁发服务间调用 token"""
from datetime import timedelta

from fastapi import APIRouter, HTTPException

from core.config import CAPABILITY_SERVICE_KEY, CAPABILITY_TOKEN_EXPIRE_HOURS
from schemas.capability.token_req import ServiceTokenRequest
from schemas.capability.token_resp import ServiceTokenResponse
from services.auth.auth_service import AuthService

router = APIRouter(tags=["capability-token"])


@router.post("/token", response_model=ServiceTokenResponse)
async def issue_service_token(body: ServiceTokenRequest) -> ServiceTokenResponse:
    if not CAPABILITY_SERVICE_KEY:
        raise HTTPException(status_code=503, detail="Capability service key not configured")
    if body.client_secret != CAPABILITY_SERVICE_KEY:
        raise HTTPException(status_code=401, detail="Invalid client credentials")
    token = AuthService.create_service_token(body.client_id)
    expires_in = int(timedelta(hours=CAPABILITY_TOKEN_EXPIRE_HOURS).total_seconds())
    return ServiceTokenResponse(access_token=token, expires_in=expires_in)
