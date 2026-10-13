"""模型目录快照服务：内置目录 → cfg_model_catalog 三表（首灌 / 同步 / 查询）。

数据源为仓库内置目录（``foundation/engine/providers/catalog/data``，WeKnora
对齐的 LiteLLM 风格模型清单），纯本地读取、无网络依赖：

- ``model_key`` 归一化为 ``provider/model``（provider 即目录 JSON 的一级键）；
- 渠道字段同步直映射；``display_name`` 等本地列只写一次，再同步不覆盖；
- 源中消失的条目标 ``deprecated`` 不删；纯通配家族条目（无固定 id）不入库，
  落 ``cfg_catalog_alerts``（protocol_gap）作为能力缺口预警；
- 同步统计全程记 ``cfg_model_catalog_sync_log``。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.catalog_sync import (
    CatalogAlert,
    ModelCatalogSyncLog,
)
from foundation.domains.ai_config.models.model_catalog import ModelCatalog
from foundation.domains.ai_config.models.provider_profile import ProviderProfile
from foundation.domains.ai_config.schemas.resp.catalog_resp import (
    CatalogModelItem,
    CatalogProviderItem,
    CatalogSyncItem,
)
from foundation.engine.providers.catalog.catalog_service import normalize_model_type

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parents[3] / "engine" / "providers" / "catalog" / "data"
SYNC_SOURCE = "litellm_json"

# capability 筛选参数 → 目录快照布尔列（D5 口径的显式能力位）
CAPABILITY_COLUMNS: dict[str, str] = {
    "vision": "supports_vision",
    "reasoning": "supports_reasoning",
    "json_output": "supports_response_schema",
    "function": "supports_function_calling",
    "function_calling": "supports_function_calling",
    "parallel_function_calling": "supports_parallel_function_calling",
    "audio_input": "supports_audio_input",
    "audio_output": "supports_audio_output",
    "prompt_caching": "supports_prompt_caching",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _load_builtin_docs() -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    """读取内置厂商定义与模型目录（纯本地 JSON，无网络）。"""
    with open(_DATA_DIR / "providers.json", encoding="utf-8") as f:
        providers_doc = json.load(f)
    with open(_DATA_DIR / "models.generated.json", encoding="utf-8") as f:
        models_doc = json.load(f)
    return providers_doc.get("providers", {}), models_doc.get("providers", {})


def to_catalog_item(row: ModelCatalog) -> CatalogModelItem:
    """目录快照行 → CatalogModel 出参。"""
    model_name = row.model_key.split("/", 1)[1] if "/" in row.model_key else row.model_key
    pricing_raw = row.pricing_raw or {}
    capabilities = {
        "function_calling": row.supports_function_calling,
        "parallel_function_calling": row.supports_parallel_function_calling,
        "vision": row.supports_vision,
        "audio_input": row.supports_audio_input,
        "audio_output": row.supports_audio_output,
        "reasoning": row.supports_reasoning,
        "prompt_caching": row.supports_prompt_caching,
        "json_output": row.supports_response_schema,
    }
    return CatalogModelItem(
        model_key=row.model_key,
        provider=row.provider,
        id=model_name,
        name=row.display_name or model_name,
        type=row.mode or "chat",
        aliases=[],
        reasoning=row.supports_reasoning,
        input=row.input_modalities or ["text"],
        context_window=row.context_window,
        max_output_tokens=row.max_output_tokens,
        dimension=row.output_vector_size,
        cost=pricing_raw.get("cost"),
        # 目录 `source` 出参为参数文档出处；快照表的 provenance 作为兜底
        source=str(pricing_raw.get("source") or row.source or ""),
        capabilities=capabilities,
        supports_vision=row.supports_vision,
        supports_reasoning=row.supports_reasoning,
        supports_json_output=row.supports_response_schema,
        supports_function=row.supports_function_calling,
    )


def to_sync_item(log: ModelCatalogSyncLog, model_count: int = 0) -> CatalogSyncItem:
    """同步台账行 → CatalogSync 出参（running/success/failed → 契约状态）。"""
    status = {"running": "running", "success": "done", "failed": "error"}.get(log.status, "error")
    warnings: list[str] = []
    detail = log.detail or {}
    if detail.get("pattern_skipped"):
        warnings.append(
            f"{detail['pattern_skipped']} 条通配家族条目未入库（无固定 id，仅作能力推断）"
        )
    if log.error:
        warnings.append(log.error)
    return CatalogSyncItem(
        id=str(log.id),
        status=status,
        started_at=log.started_at,
        finished_at=log.finished_at,
        model_count=model_count if status != "error" else detail.get("model_count", 0),
        warnings=warnings,
    )


class CatalogSyncService:
    """cfg_model_catalog 三表的同步与查询入口。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ sync
    async def sync_catalog(self) -> ModelCatalogSyncLog:
        """执行一次目录同步（本地内置目录，同步完成后写台账）。"""
        log = ModelCatalogSyncLog(
            source=SYNC_SOURCE, status="running", started_at=_utcnow()
        )
        self.session.add(log)
        await self.session.flush()
        try:
            providers, catalog_doc = _load_builtin_docs()
            now = _utcnow()
            existing_rows = (
                (await self.session.execute(select(ModelCatalog))).scalars().all()
            )
            existing: dict[str, ModelCatalog] = {
                row.model_key: row for row in existing_rows
            }

            source_keys: set[str] = set()
            created = updated = deprecated = 0
            pattern_skipped = 0
            gap_keys: list[str] = []

            for provider, entries in catalog_doc.items():
                for entry in entries:
                    if entry.get("deprecated"):
                        continue
                    model_id = (entry.get("id") or "").strip()
                    if not model_id:
                        # 纯通配家族条目（如 qwen3*）：无固定 id 不入库 → 能力缺口预警
                        pattern_skipped += 1
                        gap_keys.append(f"{provider}/{entry.get('match') or ''}")
                        continue
                    model_key = f"{provider}/{model_id}"
                    source_keys.add(model_key)
                    row = existing.get(model_key)
                    if row is None:
                        row = ModelCatalog(
                            model_key=model_key,
                            provider=provider,
                            display_name=entry.get("name") or model_id,
                            source=SYNC_SOURCE,
                            status="active",
                        )
                        self.session.add(row)
                        created += 1
                    else:
                        updated += 1
                    self._apply_entry(row, entry)
                    row.synced_at = now

            # 源中消失的活跃条目 → 标记 deprecated（不删行）
            for model_key, row in existing.items():
                if model_key not in source_keys and row.status == "active":
                    row.status = "deprecated"
                    deprecated += 1

            # 同步厂商档案（本地表，仅在为空时首灌；不从渠道同步）
            await self.ensure_provider_profiles(providers)

            # 能力缺口预警（未解决的同 kind+model_key 去重）
            alert_rows = (
                (
                    await self.session.execute(
                        select(CatalogAlert).where(CatalogAlert.resolved == False)
                    )
                )
                .scalars()
                .all()
            )
            known_gaps = {(a.kind, a.model_key) for a in alert_rows}
            new_alerts = 0
            for model_key in gap_keys:
                if ("protocol_gap", model_key) in known_gaps:
                    continue
                self.session.add(
                    CatalogAlert(
                        kind="protocol_gap",
                        model_key=model_key,
                        severity="warning",
                        message=f"通配家族条目未入目录快照：{model_key}（能力按家族推断）",
                    )
                )
                new_alerts += 1

            total = sum(
                1
                for entries in catalog_doc.values()
                for entry in entries
                if (entry.get("id") or "").strip()
            )
            log.status = "success"
            log.finished_at = _utcnow()
            log.created_count = created
            log.updated_count = updated
            log.deprecated_count = deprecated
            log.total_count = total
            log.detail = {
                "pattern_skipped": pattern_skipped,
                "new_alerts": new_alerts,
                "model_count": len(source_keys),
            }
            await self.session.flush()
            logger.info(
                "[目录同步] 完成 新增=%d 更新=%d 弃用=%d 预警=%d",
                created,
                updated,
                deprecated,
                new_alerts,
            )
        except Exception as exc:
            log.status = "failed"
            log.finished_at = _utcnow()
            log.error = str(exc)
            await self.session.flush()
            raise
        return log

    @staticmethod
    def _apply_entry(row: ModelCatalog, entry: dict[str, Any]) -> None:
        """渠道字段直映射；display_name 等本地列不覆盖。"""
        mode = normalize_model_type(entry.get("type") or "chat") or "chat"
        row.mode = mode
        row.endpoints = None  # endpoint 由本地按 mode 推导，快照不落值
        row.context_window = entry.get("context_window")
        row.max_output_tokens = entry.get("max_output_tokens")
        row.output_vector_size = entry.get("dimension")
        row.input_modalities = entry.get("input") or ["text"]
        input_modalities = row.input_modalities
        row.supports_reasoning = bool(entry.get("reasoning"))
        row.supports_vision = "image" in input_modalities
        row.supports_audio_input = "audio" in input_modalities
        # 其余能力源未明确 → false（D5：缺失不猜测）
        row.supports_audio_output = False
        row.supports_function_calling = False
        row.supports_parallel_function_calling = False
        row.supports_prompt_caching = False
        row.supports_response_schema = False
        row.pricing_raw = entry  # 整包快照（含 cost / source 文档出处 / compat）
        if not row.display_name:  # 本地列：仅缺省时补
            row.display_name = entry.get("name") or (row.model_key.split("/", 1)[-1])

    # ----------------------------------------------------------------- seed
    async def ensure_seeded(self) -> None:
        """目录首灌：cfg_model_catalog 为空时从内置目录导入（幂等）。"""
        count = (
            await self.session.execute(
                select(func.count()).select_from(ModelCatalog).where(
                    ModelCatalog.deleted_flag == False
                )
            )
        ).scalar_one()
        if count == 0:
            await self.sync_catalog()

    async def ensure_provider_profiles(
        self, providers: dict[str, Any] | None = None
    ) -> None:
        """cfg_provider_profile 首灌（为空时从内置厂商定义写入，本地维护不跟随渠道）。"""
        count = (
            await self.session.execute(
                select(func.count()).select_from(ProviderProfile).where(
                    ProviderProfile.deleted_flag == False
                )
            )
        ).scalar_one()
        if count > 0:
            return
        if providers is None:
            providers, _ = _load_builtin_docs()
        for provider_id, definition in providers.items():
            profile = ProviderProfile(
                provider=provider_id,
                display_name=definition.get("label") or provider_id,
                api_base=next(
                    (url for url in definition.get("default_base_urls", {}).values() if url),
                    None,
                ),
                docs_url=definition.get("website") or None,
                env_keys=(
                    [definition["api_key_env_default"]]
                    if definition.get("api_key_env_default")
                    else None
                ),
                icon=f"{provider_id}.svg",
                provider_profile={
                    "labels": definition.get("labels", {}),
                    "description": definition.get("description", ""),
                    "model_types": definition.get("model_types", []),
                    "default_base_urls": definition.get("default_base_urls", {}),
                    "requires_auth": definition.get("requires_auth", True),
                    "auth": definition.get("auth", "bearer"),
                    "api_key_env_default": definition.get("api_key_env_default", ""),
                    "extra_fields": definition.get("extra_fields", []),
                    "order": definition.get("order", 99),
                },
                status="active",
                synced_at=_utcnow(),
            )
            self.session.add(profile)
        await self.session.flush()

    # --------------------------------------------------------------- queries
    async def latest_log(self) -> ModelCatalogSyncLog | None:
        """最新一条同步台账。"""
        row = (
            await self.session.execute(
                select(ModelCatalogSyncLog).order_by(ModelCatalogSyncLog.id.desc()).limit(1)
            )
        ).scalar_one_or_none()
        return row

    async def model_count(self) -> int:
        return (
            await self.session.execute(
                select(func.count()).select_from(ModelCatalog).where(
                    ModelCatalog.deleted_flag == False,
                    ModelCatalog.status == "active",
                )
            )
        ).scalar_one()

    async def get_model(self, model_key: str) -> ModelCatalog | None:
        """按 model_key 精确查询目录条目。"""
        row = (
            await self.session.execute(
                select(ModelCatalog).where(
                    ModelCatalog.model_key == model_key,
                    ModelCatalog.deleted_flag == False,
                )
            )
        ).scalar_one_or_none()
        return row

    async def list_providers(self) -> list[CatalogProviderItem]:
        """厂商级联：读 cfg_provider_profile + 目录模型聚合。"""
        profiles = (
            (
                await self.session.execute(
                    select(ProviderProfile)
                    .where(
                        ProviderProfile.deleted_flag == False,
                        ProviderProfile.status == "active",
                    )
                    .order_by(ProviderProfile.provider)
                )
            )
            .scalars()
            .all()
        )
        catalog_rows = (
            (
                await self.session.execute(
                    select(ModelCatalog)
                    .where(
                        ModelCatalog.deleted_flag == False,
                        ModelCatalog.status == "active",
                    )
                    .order_by(ModelCatalog.model_key)
                )
            )
            .scalars()
            .all()
        )
        by_provider: dict[str, list[ModelCatalog]] = {}
        for row in catalog_rows:
            by_provider.setdefault(row.provider, []).append(row)

        items: list[CatalogProviderItem] = []
        for profile in profiles:
            extra = profile.provider_profile or {}
            rows = by_provider.get(profile.provider, [])
            model_types = extra.get("model_types") or sorted(
                {row.mode for row in rows if row.mode}
            )
            items.append(
                CatalogProviderItem(
                    value=profile.provider,
                    label=profile.display_name or profile.provider,
                    description=extra.get("description", ""),
                    website=profile.docs_url or "",
                    icon_url=f"/api/v1/models/providers/{profile.provider}/icon",
                    model_types=model_types,
                    models=[to_catalog_item(row) for row in rows],
                )
            )
        return items
