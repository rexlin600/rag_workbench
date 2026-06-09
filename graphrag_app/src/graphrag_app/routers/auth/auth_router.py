"""Authentication API for graphrag_app frontend."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.core.auth.jwt import hash_password
from graphrag_app.core.database import get_session
from graphrag_app.schemas.auth.auth_req import UserLogin, UserProfileUpdate, UserRegister
from graphrag_app.schemas.auth.auth_resp import TokenResponse, UserInfo
from graphrag_app.services.auth.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=TokenResponse)
async def register(payload: UserRegister, session: AsyncSession = Depends(get_session)):
    service = AuthService(session)
    existing = await service.get_by_email(payload.email)
    if existing:
        raise HTTPException(status_code=400, detail="Email already exists")

    user = await service.register(email=payload.email, password=payload.password)
    access_token = await service.login(user)
    return TokenResponse(access_token=access_token, user=UserInfo.model_validate(user))


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin, session: AsyncSession = Depends(get_session)):
    service = AuthService(session)
    user = await service.authenticate(payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = await service.login(user)
    return TokenResponse(access_token=access_token, user=UserInfo.model_validate(user))


@router.post("/logout")
async def logout(request: Request, session: AsyncSession = Depends(get_session)):
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")

    token = auth_header.split(" ", 1)[1].strip()
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")

    service = AuthService(session)
    await service.logout(user.id, token)
    return {"success": True}


@router.get("/profile", response_model=UserInfo)
async def get_profile(request: Request):
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")
    return UserInfo.model_validate(user)


@router.put("/profile", response_model=UserInfo)
async def update_profile(
    payload: UserProfileUpdate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")

    service = AuthService(session)

    if payload.account and payload.account != user.account:
        existing = await service.get_by_account(payload.account)
        if existing and existing.id != user.id:
            raise HTTPException(status_code=400, detail="Account already exists")
        user.account = payload.account

    if payload.nickname is not None:
        nickname = payload.nickname.strip()
        user.nickname = nickname or None

    if payload.password:
        user.password_hash = hash_password(payload.password)

    session.add(user)
    await session.flush()
    await session.refresh(user)
    return UserInfo.model_validate(user)
