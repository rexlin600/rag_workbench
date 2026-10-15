"""运行时方案管理路由（资源绑定改造 Phase 4）。

草稿 → 发布（不可变）→ 版本列表/比较；发布后不可篡改（只可 deprecated）。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import select

from foundation.domains.ai_config.models.runtime_profile import (
    SCOPE_ROLES,
    RuntimeProfile,
    RuntimeProfileBinding,
    RuntimeProfileVersion,
)
from foundation.infra.database import get_session

router = APIRouter(prefix="/runtime-profiles", tags=["pipeline"])


class BindingInput(BaseModel):
    role: str
    resource_type: str
    resource_id: int
    parameters: dict[str, Any] = Field(default_factory=dict)


class ProfileCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    scope: str
    description: str | None = None


class VersionCreateRequest(BaseModel):
    settings: dict[str, Any] = Field(default_factory=dict)
    bindings: list[BindingInput] = Field(default_factory=list)
    copy_from_version_id: int | None = Field(
        None, description="复制既有版本为草稿（资源变更迁移路径第一步）"
    )


class VersionPublishRequest(BaseModel):
    note: str | None = None


class BindingView(BindingInput):
    id: int


class VersionView(BaseModel):
    id: int
    profile_id: int
    version: int
    state: str
    settings: dict[str, Any]
    published_at: str | None
    bindings: list[BindingView] = Field(default_factory=list)


class ProfileView(BaseModel):
    id: int
    name: str
    scope: str
    description: str | None
    current_version_id: int | None
    versions: list[VersionView] = Field(default_factory=list)


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def _binding_view(b: RuntimeProfileBinding) -> BindingView:
    return BindingView(
        id=b.id, role=b.role, resource_type=b.resource_type,
        resource_id=b.resource_id, parameters=dict(b.parameters or {}),
    )


async def _version_view(session, version: RuntimeProfileVersion) -> VersionView:
    bindings = (
        (await session.execute(
            select(RuntimeProfileBinding).where(RuntimeProfileBinding.version_id == version.id)
        ))
        .scalars()
        .all()
    )
    return VersionView(
        id=version.id, profile_id=version.profile_id, version=version.version,
        state=version.state, settings=dict(version.settings or {}),
        published_at=_iso(version.published_at),
        bindings=[_binding_view(b) for b in bindings],
    )


async def _profile_view(session, profile: RuntimeProfile) -> ProfileView:
    versions = (
        (await session.execute(
            select(RuntimeProfileVersion)
            .where(RuntimeProfileVersion.profile_id == profile.id)
            .order_by(RuntimeProfileVersion.version.desc())
        ))
        .scalars()
        .all()
    )
    return ProfileView(
        id=profile.id, name=profile.name, scope=profile.scope,
        description=profile.description, current_version_id=profile.current_version_id,
        versions=[await _version_view(session, v) for v in versions],
    )


@router.get("", operation_id="listRuntimeProfiles", response_model=list[ProfileView])
async def list_runtime_profiles(session: Any = Depends(get_session)):
    rows = (
        (await session.execute(
            select(RuntimeProfile)
            .where(RuntimeProfile.deleted_flag == False)  # noqa: E712
            .order_by(RuntimeProfile.id)
        ))
        .scalars()
        .all()
    )
    return [await _profile_view(session, p) for p in rows]


@router.post("", operation_id="createRuntimeProfile", response_model=ProfileView, status_code=201)
async def create_runtime_profile(body: ProfileCreateRequest, session: Any = Depends(get_session)):
    if body.scope not in SCOPE_ROLES:
        raise HTTPException(422, f"不支持 scope: {body.scope}（允许: {', '.join(SCOPE_ROLES)}）")
    profile = RuntimeProfile(name=body.name, scope=body.scope, description=body.description)
    session.add(profile)
    await session.commit()
    await session.refresh(profile)
    return await _profile_view(session, profile)


@router.post("/{profile_id}/versions", operation_id="createRuntimeProfileVersion", response_model=VersionView, status_code=201)
async def create_version(profile_id: int, body: VersionCreateRequest, session: Any = Depends(get_session)):
    """新建草稿版本；copy_from_version_id 提供时复制既有版本（草稿化复制）。"""
    profile = (
        (await session.execute(select(RuntimeProfile).where(RuntimeProfile.id == profile_id)))
        .scalars()
        .first()
    )
    if profile is None:
        raise HTTPException(404, f"运行时方案不存在: {profile_id}")

    settings = body.settings
    bindings = [b.model_dump() for b in body.bindings]
    if body.copy_from_version_id:
        source = (
            (await session.execute(
                select(RuntimeProfileVersion).where(
                    RuntimeProfileVersion.id == body.copy_from_version_id,
                    RuntimeProfileVersion.profile_id == profile_id,
                )
            ))
            .scalars()
            .first()
        )
        if source is None:
            raise HTTPException(404, f"来源版本不存在: {body.copy_from_version_id}")
        if not settings:
            settings = dict(source.settings or {})
        if not bindings:
            src_bindings = (
                (await session.execute(
                    select(RuntimeProfileBinding).where(
                        RuntimeProfileBinding.version_id == source.id
                    )
                ))
                .scalars()
                .all()
            )
            bindings = [
                {"role": b.role, "resource_type": b.resource_type,
                 "resource_id": b.resource_id, "parameters": dict(b.parameters or {})}
                for b in src_bindings
            ]

    _validate_bindings(profile.scope, bindings)

    max_version = (
        (await session.execute(
            select(RuntimeProfileVersion.version)
            .where(RuntimeProfileVersion.profile_id == profile_id)
            .order_by(RuntimeProfileVersion.version.desc())
        ))
        .scalars()
        .first()
    ) or 0
    version = RuntimeProfileVersion(
        profile_id=profile_id, version=max_version + 1, state="draft", settings=settings,
    )
    session.add(version)
    await session.flush()
    for b in bindings:
        session.add(RuntimeProfileBinding(
            version_id=version.id, role=b["role"], resource_type=b["resource_type"],
            resource_id=b["resource_id"], parameters=b.get("parameters") or {},
        ))
    await session.commit()
    await session.refresh(version)
    return await _version_view(session, version)


def _validate_bindings(scope: str, bindings: list[dict[str, Any]]) -> None:
    from foundation.domains.ai_config.services.runtime_resolver import (
        RuntimeProfileResolver,
    )

    allowed = SCOPE_ROLES.get(scope, ())
    seen: set[str] = set()
    for b in bindings:
        role = b.get("role")
        if role not in allowed:
            raise HTTPException(422, f"角色 {role!r} 不属于 scope {scope!r}（允许: {', '.join(allowed)}）")
        if role in seen:
            raise HTTPException(422, f"角色 {role!r} 重复绑定")
        seen.add(role)


@router.post("/versions/{version_id}/publish", operation_id="publishRuntimeProfileVersion", response_model=VersionView)
async def publish_version(version_id: int, body: VersionPublishRequest, session: Any = Depends(get_session)):
    """草稿 → 发布（不可变）；同方案旧发布版本转 deprecated。"""
    version = (
        (await session.execute(
            select(RuntimeProfileVersion).where(RuntimeProfileVersion.id == version_id)
        ))
        .scalars()
        .first()
    )
    if version is None:
        raise HTTPException(404, f"运行时版本不存在: {version_id}")
    if version.state != "draft":
        raise HTTPException(409, f"版本状态为 {version.state}，仅草稿可发布")
    _validate_bindings(
        (await session.execute(
            select(RuntimeProfile).where(RuntimeProfile.id == version.profile_id)
        )).scalars().first().scope,
        [
            {"role": b.role}
            for b in (
                (await session.execute(
                    select(RuntimeProfileBinding).where(
                        RuntimeProfileBinding.version_id == version.id
                    ))
                ).scalars().all()
            )
        ],
    )
    siblings = (
        (await session.execute(
            select(RuntimeProfileVersion).where(
                RuntimeProfileVersion.profile_id == version.profile_id,
                RuntimeProfileVersion.state == "published",
            )
        ))
        .scalars()
        .all()
    )
    for sibling in siblings:
        sibling.state = "deprecated"
        session.add(sibling)
    version.state = "published"
    version.published_at = datetime.now()
    session.add(version)
    profile = (
        (await session.execute(
            select(RuntimeProfile).where(RuntimeProfile.id == version.profile_id)
        ))
        .scalars()
        .first()
    )
    profile.current_version_id = version.id
    session.add(profile)
    await session.commit()
    await session.refresh(version)
    return await _version_view(session, version)


@router.get("/versions/{version_id}", operation_id="getRuntimeProfileVersion", response_model=VersionView)
async def get_version(version_id: int, session: Any = Depends(get_session)):
    version = (
        (await session.execute(
            select(RuntimeProfileVersion).where(RuntimeProfileVersion.id == version_id)
        ))
        .scalars()
        .first()
    )
    if version is None:
        raise HTTPException(404, f"运行时版本不存在: {version_id}")
    return await _version_view(session, version)
