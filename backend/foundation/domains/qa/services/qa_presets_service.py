"""G5 问答模版服务（持久化于 cfg_qa_config.answer_llm_config.presets JSONB）。

存储口径（对齐 WeKnora agent_type_presets）：
- 模版三节 + 能力约束（基本信息 / 检索 retrieval_config / 上下文 context_config /
  知识库能力过滤 kb_filter）合并写入激活配置行的 ``presets`` 列表结构——该结构
  承接旧应答模型预设（``llm_config_id/prompt_template_id/is_default``）所在
  JSONB 键，读旧行时补默认值、保留旧键不丢失（``AnswerLLMConfig`` 读取时
  整体弹出 presets，互不干扰）。
- 全局只允许一个 ``is_current``，切换与删除在同一事务内完成；删除当前模版
  后无当前模版，问答回退系统默认（激活编排行）。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.schemas.dto.qa_config_sections_dto import RetrievalConfig
from foundation.domains.qa.schemas.workspace.preset import (
    PresetContextConfig,
    PresetCreate,
    PresetKBFilter,
    PresetPatch,
    PresetRetrievalConfig,
    PresetUpdate,
)
from foundation.domains.qa.services.qa_workspace_errors import (
    QaInvalidRequestError,
    QaNotFoundError,
)
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)

PRESETS_JSON_KEY = "presets"

# 读旧行时的检索节默认值来源（RetrievalConfig 默认即系统默认口径）
_DEFAULT_RETRIEVAL = RetrievalConfig()


def _default_retrieval_dict() -> dict[str, Any]:
    return {
        "retrieve_n": _DEFAULT_RETRIEVAL.retrieve_n,
        "top_k": _DEFAULT_RETRIEVAL.top_k,
        "similarity_threshold": _DEFAULT_RETRIEVAL.similarity_threshold,
        "retrieval_mode": _DEFAULT_RETRIEVAL.retrieval_mode,
        "enable_rerank": _DEFAULT_RETRIEVAL.enable_rerank,
        "rerank_model_id": _DEFAULT_RETRIEVAL.rerank_model_id,
        "rerank_top_n": _DEFAULT_RETRIEVAL.rerank_top_n,
    }


def _default_context_dict() -> dict[str, Any]:
    return PresetContextConfig().model_dump()


def _normalize_kb_filter(raw: Any) -> dict[str, list[str]] | None:
    """旧行兼容：knowledge_base_ids 时代的数据无 kb_filter → None（任意库）；
    非法结构一律回退 None，不让历史脏数据炸列表。"""
    if not isinstance(raw, dict):
        return None
    keys = ("any_of", "all_of", "none_of")
    if not any(isinstance(raw.get(k), list) and raw.get(k) for k in keys):
        return None
    return {k: [str(v) for v in raw[k] if v] for k in keys if isinstance(raw.get(k), list) and raw.get(k)}


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_created_at(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw:
        try:
            parsed = datetime.fromisoformat(raw)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


class QaPresetsService(BaseService):
    """问答模版 CRUD（唯一当前模版约束 + 旧行兼容读取）。"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def _active_record(self) -> QAConfigDefaults | None:
        stmt = (
            self.filter_not_deleted(select(QAConfigDefaults), QAConfigDefaults)
            .where(QAConfigDefaults.is_active)
            .order_by(QAConfigDefaults.updated_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def _require_active_record(self) -> QAConfigDefaults:
        record = await self._active_record()
        if record is None:
            raise QaNotFoundError("问答编排配置（cfg_qa_config 激活行）", "active")
        return record

    @staticmethod
    def _raw_presets(record: QAConfigDefaults) -> list[Any]:
        raw = (record.answer_llm_config or {}).get(PRESETS_JSON_KEY)
        return list(raw) if isinstance(raw, list) else []

    @staticmethod
    def _next_preset_id(items: list[dict[str, Any]]) -> int:
        return max((int(item.get("id") or 0) for item in items), default=0) + 1

    @classmethod
    def _normalize_item(cls, raw: Any, fallback_id: int) -> dict[str, Any]:
        """旧行兼容：G5 字段缺失时补默认值（is_default → is_current）。"""
        if not isinstance(raw, dict):
            raw = {}
        preset_id = int(raw.get("id") or fallback_id)
        retrieval = dict(_default_retrieval_dict())
        retrieval.update(raw.get("retrieval_config") or {})
        context = dict(_default_context_dict())
        context.update(raw.get("context_config") or {})
        return {
            "id": preset_id,
            "name": str(raw.get("name") or f"模版 {preset_id}"),
            "description": raw.get("description"),
            "enabled": bool(raw.get("enabled", True)),
            "is_current": bool(raw.get("is_current") or raw.get("is_default")),
            "kb_filter": _normalize_kb_filter(raw.get("kb_filter")),
            "retrieval_config": retrieval,
            "context_config": context,
            "created_at": _parse_created_at(raw.get("created_at")),
            # 旧应答模型预设键原样保留（写回不丢失）
            "llm_config_id": raw.get("llm_config_id"),
            "prompt_template_id": raw.get("prompt_template_id"),
            "is_default": raw.get("is_default"),
        }

    async def _load_items(self, record: QAConfigDefaults) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        fallback = 1
        seen: set[int] = set()
        for raw in self._raw_presets(record):
            item = self._normalize_item(raw, fallback)
            if item["id"] in seen:
                item["id"] = self._next_preset_id(items)
                seen.add(item["id"])
            else:
                seen.add(item["id"])
            fallback = item["id"] + 1
            items.append(item)
        return items

    def _validate_persistable(self, items: list[dict[str, Any]]) -> None:
        """落库前校验：检索节约束（top_k ≤ rerank_top_n ≤ retrieve_n → 422）
        与高级字段必须是 RetrievalConfig 合法键。"""
        legal_keys = set(RetrievalConfig.model_fields)
        for item in items:
            raw_retrieval = dict(item.get("retrieval_config") or {})
            try:
                PresetRetrievalConfig.model_validate(raw_retrieval)
            except ValidationError as exc:
                raise QaInvalidRequestError(
                    f"模版「{item.get('name')}」检索节配置不合法",
                    detail=exc.errors(include_url=False),
                ) from exc
            extras = {
                key
                for key in raw_retrieval
                if key not in PresetRetrievalConfig.model_fields
            }
            illegal = extras - legal_keys
            if illegal:
                raise QaInvalidRequestError(
                    f"模版「{item.get('name')}」检索节含 RetrievalConfig 不支持的字段: {sorted(illegal)}"
                )
            try:
                PresetContextConfig.model_validate(item.get("context_config") or {})
            except ValidationError as exc:
                raise QaInvalidRequestError(
                    f"模版「{item.get('name')}」上下文节配置不合法",
                    detail=exc.errors(include_url=False),
                ) from exc
            raw_filter = item.get("kb_filter")
            if raw_filter is not None:
                try:
                    PresetKBFilter.model_validate(raw_filter)
                except ValidationError as exc:
                    raise QaInvalidRequestError(
                        f"模版「{item.get('name')}」知识库能力过滤配置不合法",
                        detail=exc.errors(include_url=False),
                    ) from exc

    @staticmethod
    def _strip_item(item: dict[str, Any]) -> dict[str, Any]:
        """写回 JSONB：created_at 转 ISO 字符串（JSON 可序列化）；保留旧应答预设键。"""
        payload = dict(item)
        created_at = payload.get("created_at")
        if isinstance(created_at, datetime):
            payload["created_at"] = created_at.isoformat()
        return payload

    async def _save_items(
        self,
        record: QAConfigDefaults,
        items: list[dict[str, Any]],
    ) -> None:
        self._validate_persistable(items)
        payload = [self._strip_item(item) for item in items]
        record.answer_llm_config = {**(record.answer_llm_config or {}), PRESETS_JSON_KEY: payload}
        await self.session.commit()
        await self.session.refresh(record)

    async def list_presets(self) -> list[dict[str, Any]]:
        record = await self._active_record()
        if record is None:
            return []
        return await self._load_items(record)

    async def resolve_effective_preset(
        self, preset_id: int | None
    ) -> dict[str, Any] | None:
        """按 ID 或当前模版解析（问答主链用）；无模版时返回 None（系统默认）。"""
        record = await self._active_record()
        if record is None:
            return None
        items = await self._load_items(record)
        if preset_id is not None:
            for item in items:
                if item["id"] == preset_id:
                    if not item["enabled"]:
                        raise QaInvalidRequestError(f"模版 {preset_id} 已停用")
                    return item
            raise QaNotFoundError("问答模版", preset_id)
        for item in items:
            if item["is_current"]:
                return item
        return None

    async def create_preset(self, payload: PresetCreate) -> dict[str, Any]:
        record = await self._require_active_record()
        items = await self._load_items(record)
        has_current = any(item["is_current"] for item in items)
        new_id = self._next_preset_id(items)
        item = {
            "id": new_id,
            "name": payload.name,
            "description": payload.description,
            "enabled": payload.enabled,
            # 首个模版自动成为当前模版（否则永远没有当前模版可切）
            "is_current": (not has_current),
            "kb_filter": (
                payload.kb_filter.model_dump() if payload.kb_filter and not payload.kb_filter.is_empty() else None
            ),
            "retrieval_config": payload.retrieval_config.model_dump(),
            "context_config": payload.context_config.model_dump(),
            "created_at": _parse_created_at(None),
        }
        items.append(item)
        await self._save_items(record, items)
        return item

    def _find_item(self, items: list[dict[str, Any]], preset_id: int) -> dict[str, Any] | None:
        return next((item for item in items if item["id"] == preset_id), None)

    async def get_preset(self, preset_id: int) -> dict[str, Any]:
        record = await self._require_active_record()
        items = await self._load_items(record)
        item = self._find_item(items, preset_id)
        if item is None:
            raise QaNotFoundError("问答模版", preset_id)
        return item

    async def update_preset(self, preset_id: int, payload: PresetUpdate) -> dict[str, Any]:
        record = await self._require_active_record()
        items = await self._load_items(record)
        item = self._find_item(items, preset_id)
        if item is None:
            raise QaNotFoundError("问答模版", preset_id)
        item.update(
            {
                "name": payload.name,
                "description": payload.description,
                "enabled": payload.enabled if payload.enabled is not None else item["enabled"],
                "kb_filter": (
                    payload.kb_filter.model_dump()
                    if payload.kb_filter and not payload.kb_filter.is_empty()
                    else None
                ),
                "retrieval_config": payload.retrieval_config.model_dump(),
                "context_config": payload.context_config.model_dump(),
            }
        )
        await self._save_items(record, items)
        return item

    async def patch_preset(self, preset_id: int, payload: PresetPatch) -> dict[str, Any]:
        record = await self._require_active_record()
        items = await self._load_items(record)
        item = self._find_item(items, preset_id)
        if item is None:
            raise QaNotFoundError("问答模版", preset_id)
        if payload.name is not None:
            item["name"] = payload.name
        if "description" in payload.model_fields_set:
            item["description"] = payload.description
        if payload.enabled is not None:
            item["enabled"] = payload.enabled
        if payload.retrieval_config is not None:
            item["retrieval_config"] = payload.retrieval_config.model_dump()
        if payload.context_config is not None:
            item["context_config"] = payload.context_config.model_dump()
        if "kb_filter" in payload.model_fields_set:
            item["kb_filter"] = (
                payload.kb_filter.model_dump()
                if payload.kb_filter and not payload.kb_filter.is_empty()
                else None
            )
        if payload.is_current is True:
            # 同一事务内保证全局唯一当前模版：其余行自动回退
            for other in items:
                other["is_current"] = other["id"] == preset_id
        elif payload.is_current is False:
            item["is_current"] = False
        await self._save_items(record, items)
        return item

    async def delete_preset(self, preset_id: int) -> None:
        """删除模版；删除 is_current 行后无当前模版 → 回退系统默认（激活编排行）。"""
        record = await self._require_active_record()
        items = await self._load_items(record)
        item = self._find_item(items, preset_id)
        if item is None:
            raise QaNotFoundError("问答模版", preset_id)
        items = [other for other in items if other["id"] != preset_id]
        await self._save_items(record, items)
