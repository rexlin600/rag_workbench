"""同步目录服务：内置目录 → sync_model_catalog / sync_provider_profile。

数据源为仓库内置目录（``foundation/engine/provider/data``，WeKnora
对齐的 LiteLLM 风格模型清单），纯本地读取、无网络依赖：

- ``model_key`` 归一化为 ``provider/model``（provider 即目录 JSON 的一级键）；
- 渠道字段同步直映射；``display_name`` 等本地列只写一次，再同步不覆盖；
- 源中消失的条目标 ``deprecated`` 不删；纯通配家族条目（无固定 id）不入库；
- 厂商档案与模型经 ``provider`` 关联，是系统内选择厂商/模型的唯一数据源。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.model_catalog import ModelCatalog
from foundation.domains.ai_config.models.provider_profile import ProviderProfile
from foundation.domains.ai_config.schemas.resp.catalog_resp import (
    CatalogModelItem,
    CatalogProviderItem,
)
from foundation.engine.provider.catalog_service import normalize_model_type

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parents[3] / "engine" / "provider" / "data"
SYNC_SOURCE = "litellm_json"

# capability 筛选参数 → 目录快照布尔列（D5 口径的显式能力位）
CAPABILITY_COLUMNS: dict[str, str] = {
    "vision": "supports_vision",
    "reasoning": "supports_reasoning",
    "audio_input": "supports_audio_input",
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


def _cost_per_1m(pricing_raw: dict[str, Any]) -> dict[str, Any] | None:
    """原始计费快照 → $/1M 单源出参（用户决策 #5）。

    口径判断：v < 0.001 视为 per-token（×1e6），否则已是 $/1M 直值。
    """
    cost = pricing_raw.get("cost")
    if not isinstance(cost, dict):
        return None
    raw_input = cost.get("input")
    raw_output = cost.get("output")
    if raw_input is None or raw_output is None:
        return None
    try:
        unit_input, unit_output = float(raw_input), float(raw_output)
    except (TypeError, ValueError):
        return None
    per_token = max(abs(unit_input), abs(unit_output)) < 0.001
    factor = 1_000_000 if per_token else 1.0

    def _conv(key: str) -> float | None:
        v = cost.get(key)
        if v is None:
            return None
        try:
            return float(v) * factor
        except (TypeError, ValueError):
            return None

    converted = _conv("input")
    converted_out = _conv("output")
    if converted is None or converted_out is None:
        return None
    return {
        "input_per_1m": converted,
        "output_per_1m": converted_out,
        "cache_read_per_1m": _conv("cache_read"),
    }


def to_catalog_item(row: ModelCatalog) -> CatalogModelItem:
    """目录快照行 → CatalogModel 出参。"""
    model_name = row.model_key.split("/", 1)[1] if "/" in row.model_key else row.model_key
    pricing_raw = row.pricing_raw or {}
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
        cost=_cost_per_1m(pricing_raw),
        # 目录 `source` 出参为参数文档出处；快照表的 provenance 作为兜底
        source=str(pricing_raw.get("source") or row.source or ""),
        capabilities={
            "vision": row.supports_vision,
            "audio_input": row.supports_audio_input,
            "reasoning": row.supports_reasoning,
        },
        supports_vision=row.supports_vision,
        supports_reasoning=row.supports_reasoning,
    )


class CatalogSyncService:
    """sync_model_catalog / sync_provider_profile 的同步与查询入口。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ sync
    async def sync_catalog(self) -> dict[str, int]:
        """执行一次目录同步（本地内置目录），返回统计。"""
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

        for provider, entries in catalog_doc.items():
            for entry in entries:
                if entry.get("deprecated"):
                    continue
                model_id = (entry.get("id") or "").strip()
                if not model_id:
                    # 纯通配家族条目（如 qwen3*）：无固定 id 不入库
                    pattern_skipped += 1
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

        # 厂商档案（本地表，仅在为空时首灌；不从渠道同步）
        await self.ensure_provider_profiles(providers)

        stats = {
            "created": created,
            "updated": updated,
            "deprecated": deprecated,
            "pattern_skipped": pattern_skipped,
            "model_count": len(source_keys),
        }
        await self.session.flush()
        logger.info(
            "[目录同步] 完成 新增=%d 更新=%d 弃用=%d 通配跳过=%d",
            created,
            updated,
            deprecated,
            pattern_skipped,
        )
        return stats

    @staticmethod
    def _apply_entry(row: ModelCatalog, entry: dict[str, Any]) -> None:
        """渠道字段直映射；display_name 等本地列不覆盖。"""
        mode = normalize_model_type(entry.get("type") or "chat") or "chat"
        row.mode = mode
        row.context_window = entry.get("context_window")
        row.max_output_tokens = entry.get("max_output_tokens")
        row.output_vector_size = entry.get("dimension")
        row.input_modalities = entry.get("input") or ["text"]
        input_modalities = row.input_modalities
        row.supports_reasoning = bool(entry.get("reasoning"))
        row.supports_vision = "image" in input_modalities
        row.supports_audio_input = "audio" in input_modalities
        row.pricing_raw = entry  # 整包快照（含 cost / source 文档出处 / compat）
        if not row.display_name:  # 本地列：仅缺省时补
            row.display_name = entry.get("name") or (row.model_key.split("/", 1)[-1])

    # ----------------------------------------------------------------- seed
    async def ensure_seeded(self) -> None:
        """目录首灌：sync_model_catalog 为空时从内置目录导入（幂等）。"""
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
        """sync_provider_profile 首灌（为空时从内置厂商定义写入）。"""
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

    async def get_provider_profile(self, provider: str) -> ProviderProfile | None:
        """按厂商标识精确查询档案（选厂商后带出 api_base 等参数）。"""
        row = (
            await self.session.execute(
                select(ProviderProfile).where(
                    ProviderProfile.provider == provider,
                    ProviderProfile.deleted_flag == False,
                )
            )
        ).scalar_one_or_none()
        return row

    async def list_providers(self, mode: str | None = None) -> list[CatalogProviderItem]:
        """厂商级联：读 sync_provider_profile + 目录模型聚合。

        mode 给定时只返回该类型下确有目录模型的厂商（A 厂商无嵌入模型
        就不出现在「新建嵌入模型」的厂商下拉里）。
        """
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
        catalog_stmt = select(ModelCatalog).where(
            ModelCatalog.deleted_flag == False,
            ModelCatalog.status == "active",
        )
        if mode:
            catalog_stmt = catalog_stmt.where(ModelCatalog.mode == mode)
        catalog_rows = (
            (
                await self.session.execute(catalog_stmt.order_by(ModelCatalog.model_key))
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
            if mode and not rows:
                continue  # 该类型下无可选模型 → 不出现
            model_types = extra.get("model_types") or sorted(
                {row.mode for row in rows if row.mode}
            )
            items.append(
                CatalogProviderItem(
                    value=profile.provider,
                    label=profile.display_name or profile.provider,
                    description=extra.get("description", ""),
                    website=profile.docs_url or "",
                    api_base=profile.api_base or "",
                    icon_url=f"/api/v1/models/providers/{profile.provider}/icon",
                    model_types=model_types,
                    models=[to_catalog_item(row) for row in rows],
                )
            )
        return items
