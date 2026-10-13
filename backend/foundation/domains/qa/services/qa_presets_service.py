"""G5 问答模版服务（R2：持久化于独立表 cfg_qa_presets，脱离 cfg_qa_config JSONB）。

存储口径（对齐 WeKnora agent_type_presets）：
- 模版行即全量四节配置（基本信息 / 检索 retrieval_config / 上下文 context_config /
  知识库能力过滤 kb_filter）；预设不钦定具体知识库，只约束可搭配库的能力位。
- ``is_system=true`` 的系统预置模版（迁移种子）不可编辑、不可删除：
  PUT / PATCH / DELETE 一律 409（system_preset_readonly）。
- 全局只允许一个 ``is_current``，切换与删除在同一事务内完成；删除当前模版后
  is_current 回退系统模版「通用问答」。
- 旧 JSONB 兼容：cfg_qa_config.answer_llm_config.presets 里运行时写入的历史
  用户模版在首次访问时幂等迁移到表（按 name 判重），迁移完清空该 JSONB 键。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.models.qa_preset import QaPreset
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
    QaSystemPresetReadonlyError,
)
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)

PRESETS_JSON_KEY = "presets"

# 读旧行时的检索节默认值来源（RetrievalConfig 默认即系统默认口径）
_DEFAULT_RETRIEVAL = RetrievalConfig()

# 系统模版名（迁移种子）；删除当前模版后 is_current 回退到该行
FALLBACK_SYSTEM_PRESET_NAME = "通用问答"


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


def _normalize_legacy_item(raw: Any, fallback_id: int) -> dict[str, Any] | None:
    """旧 JSONB 模版项 → 表行字段（G5 字段缺失时补默认值；非 dict 忽略）。"""
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or f"模版 {fallback_id}")
    retrieval = dict(_default_retrieval_dict())
    retrieval.update(raw.get("retrieval_config") or {})
    context = dict(_default_context_dict())
    context.update(raw.get("context_config") or {})
    return {
        "name": name,
        "description": raw.get("description"),
        "enabled": bool(raw.get("enabled", True)),
        # 旧 is_default → is_current（首个迁移行若无任何当前模版则接管）
        "is_current": bool(raw.get("is_current") or raw.get("is_default")),
        "is_system": False,
        "kb_filter": _normalize_kb_filter(raw.get("kb_filter")),
        "retrieval_config": retrieval,
        "context_config": context,
    }


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class QaPresetsService(BaseService):
    """问答模版 CRUD（独立表驱动 + 系统模版保护 + 唯一当前模版约束）。"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    # ── 旧 JSONB 一次性迁移（幂等） ──────────────────────────────────────────

    async def _active_record(self) -> QAConfigDefaults | None:
        stmt = (
            self.filter_not_deleted(select(QAConfigDefaults), QAConfigDefaults)
            .where(QAConfigDefaults.is_active)
            .order_by(QAConfigDefaults.updated_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def migrate_legacy_jsonb_presets(self) -> None:
        """把激活编排行 answer_llm_config.presets 的历史用户模版迁到表（幂等）。

        判重口径：按 name 表内不存在才插入；迁移完成后清空该 JSONB 键
        （同一事务提交，失败自动回滚不留半态）。
        """
        record = await self._active_record()
        if record is None:
            return
        raw_presets = (record.answer_llm_config or {}).get(PRESETS_JSON_KEY)
        if not isinstance(raw_presets, list) or not raw_presets:
            return

        existing_names = set(
            (await self.session.execute(select(QaPreset.name).where(QaPreset.deleted_flag.is_(False)))).scalars()
        )
        fallback_id = 1
        for raw in raw_presets:
            item = _normalize_legacy_item(raw, fallback_id)
            fallback_id += 1
            if item is None or item["name"] in existing_names:
                continue
            self.session.add(QaPreset(**item))
            existing_names.add(item["name"])

        # 清空 JSONB 键（保留其余 answer_llm_config 键）
        record.answer_llm_config = {
            key: value
            for key, value in (record.answer_llm_config or {}).items()
            if key != PRESETS_JSON_KEY
        }
        await self.session.commit()
        logger.info("[问答模版] 旧 JSONB 模版已迁移到 cfg_qa_presets 表（%d 项候选）", len(raw_presets))

    # ── 表驱动 CRUD ───────────────────────────────────────────────────────────

    async def _ensure_migrated(self) -> None:
        """首次访问把旧 JSONB 用户模版迁到表（幂等，无旧行时零开销）。"""
        await self.migrate_legacy_jsonb_presets()

    async def _list_rows(self) -> list[QaPreset]:
        stmt = (
            self.filter_not_deleted(select(QaPreset), QaPreset)
            .order_by(QaPreset.id.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    @staticmethod
    def _row_view(row: QaPreset) -> dict[str, Any]:
        """表行 → 服务层 item dict（created_at 补默认时区）。"""
        created_at = row.created_at or _utcnow()
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return {
            "id": int(row.id),
            "name": row.name,
            "description": row.description,
            "enabled": bool(row.enabled),
            "is_current": bool(row.is_current),
            "is_system": bool(row.is_system),
            "kb_filter": row.kb_filter,
            "retrieval_config": dict(row.retrieval_config or {}),
            "context_config": dict(row.context_config or {}),
            "created_at": created_at,
        }

    def _validate_sections(self, *, name: str, retrieval: Any, context: Any, kb_filter: Any) -> dict[str, Any] | None:
        """落库前校验：检索节约束（top_k ≤ rerank_top_n ≤ retrieve_n → 422）
        与高级字段必须是 RetrievalConfig 合法键。"""
        legal_keys = set(RetrievalConfig.model_fields)
        raw_retrieval = dict(retrieval or {})
        try:
            PresetRetrievalConfig.model_validate(raw_retrieval)
        except ValidationError as exc:
            raise QaInvalidRequestError(
                f"模版「{name}」检索节配置不合法",
                detail=exc.errors(include_url=False),
            ) from exc
        extras = {key for key in raw_retrieval if key not in PresetRetrievalConfig.model_fields}
        illegal = extras - legal_keys
        if illegal:
            raise QaInvalidRequestError(
                f"模版「{name}」检索节含 RetrievalConfig 不支持的字段: {sorted(illegal)}"
            )
        try:
            PresetContextConfig.model_validate(context or {})
        except ValidationError as exc:
            raise QaInvalidRequestError(
                f"模版「{name}」上下文节配置不合法",
                detail=exc.errors(include_url=False),
            ) from exc
        if kb_filter is not None:
            try:
                PresetKBFilter.model_validate(kb_filter)
            except ValidationError as exc:
                raise QaInvalidRequestError(
                    f"模版「{name}」知识库能力过滤配置不合法",
                    detail=exc.errors(include_url=False),
                ) from exc
        return kb_filter

    async def list_presets(self) -> list[dict[str, Any]]:
        await self._ensure_migrated()
        return [self._row_view(row) for row in await self._list_rows()]

    async def resolve_effective_preset(
        self, preset_id: int | None
    ) -> dict[str, Any] | None:
        """按 ID 或当前模版解析（问答主链用）；无模版时返回 None（系统默认）。"""
        await self._ensure_migrated()
        if preset_id is not None:
            row = await self._find_row(preset_id)
            if row is None:
                raise QaNotFoundError("问答模版", preset_id)
            if not row.enabled:
                raise QaInvalidRequestError(f"模版 {preset_id} 已停用")
            return self._row_view(row)
        stmt = (
            self.filter_not_deleted(select(QaPreset), QaPreset)
            .where(QaPreset.is_current.is_(True))
            .limit(1)
        )
        row = (await self.session.execute(stmt)).scalar_one_or_none()
        return self._row_view(row) if row is not None else None

    async def _find_row(self, preset_id: int) -> QaPreset | None:
        stmt = (
            self.filter_not_deleted(select(QaPreset), QaPreset)
            .where(QaPreset.id == preset_id)
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def _require_row(self, preset_id: int) -> QaPreset:
        row = await self._find_row(preset_id)
        if row is None:
            raise QaNotFoundError("问答模版", preset_id)
        return row

    @staticmethod
    def _assert_not_system(row: QaPreset, action: str) -> None:
        if row.is_system:
            raise QaSystemPresetReadonlyError(row.name, int(row.id))

    async def create_preset(self, payload: PresetCreate) -> dict[str, Any]:
        await self._ensure_migrated()
        kb_filter = self._validate_sections(
            name=payload.name,
            retrieval=payload.retrieval_config.model_dump(),
            context=payload.context_config.model_dump(),
            kb_filter=(
                payload.kb_filter.model_dump() if payload.kb_filter and not payload.kb_filter.is_empty() else None
            ),
        )
        rows = await self._list_rows()
        # 首个模版自动成为当前模版（否则永远没有当前模版可切）
        has_current = any(row.is_current for row in rows)
        row = QaPreset(
            name=payload.name,
            description=payload.description,
            enabled=payload.enabled,
            is_current=not has_current,
            is_system=False,
            kb_filter=kb_filter,
            retrieval_config=payload.retrieval_config.model_dump(),
            context_config=payload.context_config.model_dump(),
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return self._row_view(row)

    async def get_preset(self, preset_id: int) -> dict[str, Any]:
        await self._ensure_migrated()
        return self._row_view(await self._require_row(preset_id))

    async def update_preset(self, preset_id: int, payload: PresetUpdate) -> dict[str, Any]:
        await self._ensure_migrated()
        row = await self._require_row(preset_id)
        self._assert_not_system(row, "编辑")
        kb_filter = self._validate_sections(
            name=payload.name,
            retrieval=payload.retrieval_config.model_dump(),
            context=payload.context_config.model_dump(),
            kb_filter=(
                payload.kb_filter.model_dump() if payload.kb_filter and not payload.kb_filter.is_empty() else None
            ),
        )
        row.name = payload.name
        row.description = payload.description
        if payload.enabled is not None:
            row.enabled = payload.enabled
        row.kb_filter = kb_filter
        row.retrieval_config = payload.retrieval_config.model_dump()
        row.context_config = payload.context_config.model_dump()
        await self.session.commit()
        await self.session.refresh(row)
        return self._row_view(row)

    async def patch_preset(self, preset_id: int, payload: PresetPatch) -> dict[str, Any]:
        await self._ensure_migrated()
        row = await self._require_row(preset_id)
        if payload.is_current is not True:
            # is_current 切换本身允许作用于系统模版（对齐「模版可切换不可编辑」）；
            # 其余字段变更一律 409
            self._assert_not_system(row, "编辑")
        if payload.name is not None:
            row.name = payload.name
        if "description" in payload.model_fields_set:
            row.description = payload.description
        if payload.enabled is not None:
            row.enabled = payload.enabled
        if payload.retrieval_config is not None:
            self._validate_sections(
                name=row.name,
                retrieval=payload.retrieval_config.model_dump(),
                context=None,
                kb_filter=None,
            )
            row.retrieval_config = payload.retrieval_config.model_dump()
        if payload.context_config is not None:
            self._validate_sections(
                name=row.name,
                retrieval=None,
                context=payload.context_config.model_dump(),
                kb_filter=None,
            )
            row.context_config = payload.context_config.model_dump()
        if "kb_filter" in payload.model_fields_set:
            kb_filter = (
                payload.kb_filter.model_dump()
                if payload.kb_filter and not payload.kb_filter.is_empty()
                else None
            )
            if kb_filter is not None:
                self._validate_sections(
                    name=row.name, retrieval=None, context=None, kb_filter=kb_filter
                )
            row.kb_filter = kb_filter
        if payload.is_current is True:
            # 同一事务内保证全局唯一当前模版：其余行自动回退
            others = await self._list_rows()
            for other in others:
                other.is_current = other.id == row.id
            row.is_current = True
        elif payload.is_current is False:
            row.is_current = False
        await self.session.commit()
        await self.session.refresh(row)
        return self._row_view(row)

    async def delete_preset(self, preset_id: int) -> None:
        """删除模版；删除 is_current 行后 is_current 回退到系统模版「通用问答」。"""
        await self._ensure_migrated()
        row = await self._require_row(preset_id)
        self._assert_not_system(row, "删除")
        was_current = bool(row.is_current)
        row.deleted_flag = True
        row.is_current = False
        if was_current:
            stmt = (
                self.filter_not_deleted(select(QaPreset), QaPreset)
                .where(
                    QaPreset.is_system.is_(True),
                    QaPreset.name == FALLBACK_SYSTEM_PRESET_NAME,
                )
                .limit(1)
            )
            fallback = (await self.session.execute(stmt)).scalar_one_or_none()
            if fallback is not None and not fallback.deleted_flag:
                fallback.is_current = True
        await self.session.commit()
