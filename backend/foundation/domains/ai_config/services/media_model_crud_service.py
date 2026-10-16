"""视觉/语音模型配置 CRUD 服务（ai_media_model_configs · 知识库直配媒体加工）。

知识库媒体配置直接外键绑定本表实例；服务层职责：
- model_kind 合法性（vision|asr）与 (provider, model_name) 唯一；
- 敏感参数不落本表：API Key 经 credential_id 托管凭据库；
- 删除为软删；已启用模型禁用前由调用方（KB 配置校验）负责提示。
"""

import logging
from typing import Any

from sqlalchemy import select

from foundation.domains.ai_config.models.media_model import MediaModelConfig
from foundation.domains.ai_config.services.credential_binding import validate_credential_binding

logger = logging.getLogger(__name__)

MEDIA_KINDS = ("vision", "asr")


class MediaModelCRUDService:
    def __init__(self, session):
        self.session = session

    async def list_all(self, model_kind: str | None = None, *, enabled_only: bool = False) -> list[MediaModelConfig]:
        stmt = select(MediaModelConfig).where(MediaModelConfig.deleted_flag.is_(False))
        if model_kind:
            if model_kind not in MEDIA_KINDS:
                raise ValueError(f"非法 model_kind: {model_kind}，仅支持 {', '.join(MEDIA_KINDS)}")
            stmt = stmt.where(MediaModelConfig.model_kind == model_kind)
        if enabled_only:
            stmt = stmt.where(MediaModelConfig.is_enabled.is_(True))
        stmt = stmt.order_by(MediaModelConfig.id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_by_id(self, config_id: int) -> MediaModelConfig | None:
        return await self.session.get(MediaModelConfig, config_id)

    async def get_by_provider_model(self, provider: str, model_name: str) -> MediaModelConfig | None:
        stmt = select(MediaModelConfig).where(
            MediaModelConfig.provider == provider,
            MediaModelConfig.model_name == model_name,
            MediaModelConfig.deleted_flag.is_(False),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create(self, data: dict[str, Any]) -> MediaModelConfig:
        model_kind = (data.get("model_kind") or "").strip().lower()
        if model_kind not in MEDIA_KINDS:
            raise ValueError(f"非法 model_kind: {model_kind}，仅支持 {', '.join(MEDIA_KINDS)}")
        data["model_kind"] = model_kind
        provider = (data.get("provider") or "").strip()
        model_name = (data.get("model_name") or "").strip()
        if not provider or not model_name:
            raise ValueError("provider 与 model_name 必填")
        data["provider"] = provider
        data["model_name"] = model_name
        await validate_credential_binding(
            self.session, model_kind, data.get("credential_id"), provider
        )
        existing = await self.get_by_provider_model(provider, model_name)
        if existing:
            raise ValueError(f"模型 {provider}/{model_name} 已存在（id={existing.id}），可直接编辑")
        row = MediaModelConfig(**data)
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def update(self, config_id: int, data: dict[str, Any]) -> MediaModelConfig | None:
        row = await self.get_by_id(config_id)
        if not row or row.deleted_flag:
            return None
        if "model_kind" in data:
            kind = str(data["model_kind"]).strip().lower()
            if kind not in MEDIA_KINDS:
                raise ValueError(f"非法 model_kind: {kind}，仅支持 {', '.join(MEDIA_KINDS)}")
            data["model_kind"] = kind
        if "provider" in data or "model_name" in data:
            provider = str(data.get("provider") or row.provider).strip()
            model_name = str(data.get("model_name") or row.model_name).strip()
            existing = await self.get_by_provider_model(provider, model_name)
            if existing and existing.id != config_id:
                raise ValueError(f"模型 {provider}/{model_name} 已存在（id={existing.id}）")
        await validate_credential_binding(
            self.session,
            str(data.get("model_kind") or row.model_kind),
            data.get("credential_id", row.credential_id),
            str(data.get("provider") or row.provider),
        )
        for key, value in data.items():
            if value is not None and hasattr(row, key) and key != "id":
                setattr(row, key, value)
        row.config_revision += 1
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def toggle_enable(self, config_id: int, enabled: bool) -> MediaModelConfig | None:
        row = await self.get_by_id(config_id)
        if not row or row.deleted_flag:
            return None
        row.is_enabled = enabled
        row.config_revision += 1
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def soft_delete(self, config_id: int) -> bool:
        row = await self.get_by_id(config_id)
        if not row or row.deleted_flag:
            return False
        row.deleted_flag = True
        row.is_enabled = False
        await self.session.commit()
        return True
