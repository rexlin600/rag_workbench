"""同步目录服务：内置目录 → sync_model_catalog / sync_provider_profile。

数据源为仓库内置目录（``foundation/engine/provider/data``；数据依据以
厂商官方文档为核心，见该目录 README「目录维护」），纯本地读取、无网络依赖：

- ``model_key`` 归一化为 ``provider/model``（provider 即目录 JSON 的一级键）；
- 渠道字段同步直映射；``display_name`` 等本地列只写一次，再同步不覆盖；
- 源中消失的条目标 ``deprecated`` 不删；纯通配家族条目（无固定 id）不入库；
- 厂商档案与模型经 ``provider`` 关联，是系统内选择厂商/模型的唯一数据源；
- 不常见厂商（``EXCLUDED_PROVIDERS``）连同其下属模型不参与同步；
- 厂商档案按 provider 名称排序入库，display_name 国内厂商取中文、
  国外厂商保留英文（generic 固定「自定义（OpenAI兼容）」）。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.model_catalog import ModelCatalog
from foundation.domains.ai_config.models.provider_profile import ProviderProfile
from foundation.domains.ai_config.schemas.resp.catalog_resp import (
    CatalogModelItem,
    CatalogProviderItem,
    ProviderOptionItem,
)
from foundation.domains.ai_config.services.credential_connection_probe import (
    describe_provider_test,
)
from foundation.engine.provider.catalog_service import get_model_catalog_service, normalize_model_type

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parents[3] / "engine" / "provider" / "data"
SYNC_SOURCE = "builtin_catalog"

# 内置目录中不常见/不适合作内置选项的厂商：同步时整体排除（含其下属模型）。
# 保留口径：generic + 国内主流厂商 + OpenAI/Anthropic/OpenRouter/Jina +
# 主流基础设施（pgvector/milvus/qdrant/elasticsearch/dashvector/
# tencent_vectordb/neo4j/minio/s3/oss/cos/mineru/cloud_http/tavily/
# serpapi/bing）。二批收紧（2026-10）：模型厂商再砍小米/美团/七牛/
# 腾讯云LKEAP/litellm/huggingface/百度千帆；向量库砍 opensearch/weaviate/
# doris；图库砍 memgraph/falkordb/nebula（仅保 neo4j）；存储砍 kodo；
# 解析砍 opendataloader/paddleocr_vl。存量档案与模型同步时标 deprecated。
EXCLUDED_PROVIDERS: frozenset[str] = frozenset({
    "azure_openai",
    "doris",
    "falkordb",
    "gemini",
    "gpustack",
    "huggingface",
    "kodo",
    "lkeap",
    "litellm",
    "longcat",
    "memgraph",
    "mimo",
    "modelscope",
    "nebula",
    "novita",
    "nvidia",
    "opendataloader",
    "opensearch",
    "paddleocr_vl",
    "qianfan",
    "qiniu",
    "requesty",
    "weaviate",
})

# 厂商展示名是面向 UI 的规范字段，不能直接复用 ``labels.zh-CN``：后者是
# 文案标签，历史上存在「中文品牌 + 英文产品名」的混合写法。这里统一规定：
# 国内厂商使用中文名或品牌英文名，海外厂商仅使用英文名。
PROVIDER_DISPLAY_NAMES: dict[str, str] = {
    "generic": "自定义兼容接口",
    "aliyun": "阿里云百炼",
    "zhipu": "智谱",
    "volcengine": "火山引擎",
    "hunyuan": "腾讯混元",
    "siliconflow": "硅基流动",
    "minimax": "MiniMax",
    "moonshot": "月之暗面",
    "mimo": "小米",
    "modelscope": "魔搭",
    "qianfan": "百度千帆",
    "qiniu": "七牛云",
    "longcat": "LongCat",
    "lkeap": "腾讯云知识引擎",
    "deepseek": "DeepSeek",
    "openai": "OpenAI",
    "azure_openai": "Azure OpenAI",
    "anthropic": "Anthropic",
    "gemini": "Google Gemini",
    "openrouter": "OpenRouter",
    "litellm": "LiteLLM",
    "requesty": "Requesty",
    "jina": "Jina",
    "nvidia": "NVIDIA",
    "novita": "Novita AI",
    "gpustack": "GPUStack",
    "elasticsearch": "Elasticsearch",
    "opensearch": "OpenSearch",
    "qdrant": "Qdrant",
    "weaviate": "Weaviate",
    "tencent_vectordb": "腾讯云向量数据库",
    "doris": "Apache Doris",
    "dashvector": "阿里云向量检索",
    "milvus": "Milvus",
    "pgvector": "PostgreSQL",
    "tavily": "Tavily",
    "serpapi": "SerpAPI",
    "bing": "Bing",
    "neo4j": "Neo4j",
    "memgraph": "Memgraph",
    "falkordb": "FalkorDB",
    "nebula": "NebulaGraph",
    "minio": "MinIO",
    "s3": "Amazon S3",
    "oss": "阿里云对象存储",
    "cos": "腾讯云对象存储",
    "kodo": "七牛云对象存储",
    "mineru": "MinerU",
    "paddleocr_vl": "PaddleOCR-VL",
    "opendataloader": "OpenDataLoader",
    "cloud_http": "云端文档解析服务",
    "huggingface": "Hugging Face",
}
GENERIC_PROVIDER = "generic"
GENERIC_DISPLAY_NAME = PROVIDER_DISPLAY_NAMES[GENERIC_PROVIDER]

# 厂商下拉排序键：generic（自定义兼容接口）固定置底——「自定义」类选项
# 永远排在列表最后，与前端各下拉尾部追加的手动输入项口径一致。
_GENERIC_LAST = case((ProviderProfile.provider == GENERIC_PROVIDER, 1), else_=0)

# capability 筛选参数 → 目录快照布尔列（D5 口径的显式能力位）
CAPABILITY_COLUMNS: dict[str, str] = {
    "vision": "supports_vision",
    "reasoning": "supports_reasoning",
    "audio_input": "supports_audio_input",
}

# 厂商 model_types → 绑定能力（capabilities）的推导映射。
# capabilities 是「配置 ↔ 凭据」绑定兼容性的唯一规则来源：
# 厂商总能力 = model_types 推导（下表）∪ providers.json 条目的 capabilities 显式补充
# （infra 厂商 model_types 为空、能力全靠显式声明）。媒体模型也通过同一
# 注册表绑定凭据，因此 vllm / asr 必须映射成可筛选的场景能力。
MODEL_TYPE_TO_CAPABILITY: dict[str, str] = {
    "chat": "llm",
    "embedding": "embedding",
    "rerank": "rerank",
    "vllm": "vision",
    "asr": "asr",
}
BINDING_CAPABILITIES: tuple[str, ...] = (
    "llm", "embedding", "rerank", "vision", "asr", "vector", "graph",
    "storage", "parsing", "websearch",
)


def provider_capabilities(definition: dict[str, Any]) -> list[str]:
    """厂商定义 → 能力声明（model_types 推导 ∪ 显式补充，稳定排序）。"""
    derived = (
        MODEL_TYPE_TO_CAPABILITY.get(str(mt))
        for mt in definition.get("model_types") or []
    )
    merged = {c for c in derived if c} | set(definition.get("capabilities") or [])
    return sorted(merged)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@lru_cache(maxsize=1)
def _load_builtin_docs() -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    """读取内置厂商定义与模型目录（纯本地 JSON，无网络）。

    进程内缓存：内置数据静态不变，返回值各调用方共享、只读不可改。
    """
    with open(_DATA_DIR / "providers.json", encoding="utf-8") as f:
        providers_doc = json.load(f)
    with open(_DATA_DIR / "models.generated.json", encoding="utf-8") as f:
        models_doc = json.load(f)
    return providers_doc.get("providers", {}), models_doc.get("providers", {})


def _strip_excluded(doc: dict[str, Any]) -> dict[str, Any]:
    """剔除不常见厂商（含其下属模型），口径同 ``EXCLUDED_PROVIDERS``。"""
    return {key: value for key, value in doc.items() if key not in EXCLUDED_PROVIDERS}


def _provider_display_name(provider_id: str, definition: dict[str, Any]) -> str:
    """取 UI 规范展示名；未知厂商回退其英文标签/标识。"""
    return (
        PROVIDER_DISPLAY_NAMES.get(provider_id)
        or str(definition.get("label") or "").strip()
        or provider_id
    )


def _cost_per_1m(pricing_raw: dict[str, Any]) -> dict[str, Any] | None:
    """原始计费快照 → 原币 /1M 出参（用户决策 #5；currency 标注原币）。

    口径判断：v < 0.001 视为 per-token（×1e6），否则已是 /1M 直值；
    currency 缺省 USD，CNY 为厂商刊例原币（元/百万 tokens，不换算）。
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
        "currency": str(cost.get("currency") or "USD").upper(),
    }


def to_catalog_item(row: ModelCatalog) -> CatalogModelItem:
    """目录快照行 → CatalogModel 出参。"""
    model_name = row.model_key.split("/", 1)[1] if "/" in row.model_key else row.model_key
    pricing_raw = row.pricing_raw or {}
    # dimensions 单源为快照列 output_vector_sizes；旧数据无列表时回退单值默认维度
    dimensions = row.output_vector_sizes
    if dimensions is None and row.output_vector_size is not None:
        dimensions = [row.output_vector_size]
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
        dimensions=dimensions,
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
        providers = _strip_excluded(providers)
        catalog_doc = _strip_excluded(catalog_doc)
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

        for provider, entries in sorted(catalog_doc.items()):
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
        row.output_vector_sizes = entry.get("dimensions") or None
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
        """目录首灌（幂等）：sync_model_catalog 为空时全量导入内置目录。

        存量库（模型已有数据）则增量对齐：厂商档案刷新 display_name/
        排除厂商下线、定向下线被排除厂商的存量模型，并按内置目录定向
        刷新渠道字段（窗口/输出上限/模态/能力位/计费快照/维度列表等
        纯同步列）——内置定义变更无需手动触发同步即生效。
        """
        count = (
            await self.session.execute(
                select(func.count()).select_from(ModelCatalog).where(
                    ModelCatalog.deleted_flag == False
                )
            )
        ).scalar_one()
        if count > 0:
            # 历史版本的渠道同步标记统一归一到现名（幂等；manual 为本地自定义不受影响）
            await self.session.execute(
                update(ModelCatalog)
                .where(ModelCatalog.source.not_in((SYNC_SOURCE, "manual")))
                .values(source=SYNC_SOURCE)
            )
        if count == 0:
            await self.sync_catalog()
            return
        await self.ensure_provider_profiles()
        await self._deprecate_excluded_provider_models()
        await self._refresh_channel_fields()

    async def _refresh_channel_fields(self) -> None:
        """存量行 → 内置目录定向刷新渠道字段（幂等）。

        存量库不重跑全量同步（避免误弃用手工条目），但窗口/输出上限/
        模态/能力位/计费快照（pricing_raw）/维度列表等纯同步列须随
        内置定义刷新才能在启动后生效；本地列（display_name 等）与
        生命周期（status）不在刷新范围。
        """
        _, catalog_doc = _load_builtin_docs()
        catalog_doc = _strip_excluded(catalog_doc)
        entries_by_key: dict[str, dict[str, Any]] = {}
        for provider, entries in catalog_doc.items():
            for entry in entries:
                if entry.get("id") and not entry.get("deprecated"):
                    entries_by_key[f"{provider}/{entry['id'].strip()}"] = entry
        if not entries_by_key:
            return
        rows = (
            (
                await self.session.execute(
                    select(ModelCatalog).where(
                        ModelCatalog.model_key.in_(entries_by_key),
                        ModelCatalog.deleted_flag == False,
                    )
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            self._apply_entry(row, entries_by_key[row.model_key])
        await self.session.flush()

    async def _deprecate_excluded_provider_models(self) -> None:
        """被排除厂商的存量活跃模型 → deprecated（不删行）。"""
        await self.session.execute(
            update(ModelCatalog)
            .where(
                ModelCatalog.provider.in_(EXCLUDED_PROVIDERS),
                ModelCatalog.status == "active",
                ModelCatalog.deleted_flag == False,
            )
            .values(status="deprecated")
        )

    async def ensure_provider_profiles(
        self, providers: dict[str, Any] | None = None
    ) -> None:
        """sync_provider_profile 增量对齐内置厂商定义（幂等，非仅首灌）。

        - 按 provider 名称排序入库；
        - display_name 国内厂商取中文、国外厂商保留英文，generic 固定
          「自定义（OpenAI兼容）」；其余字段随内置定义刷新（纯同步表）；
        - 内置定义中消失（含被排除）的活跃档案 → 标 deprecated 不删行。
        """
        if providers is None:
            providers, _ = _load_builtin_docs()
            providers = _strip_excluded(providers)
        existing: dict[str, ProviderProfile] = {
            row.provider: row
            for row in (
                await self.session.execute(
                    select(ProviderProfile).where(
                        ProviderProfile.deleted_flag == False
                    )
                )
            )
            .scalars()
            .all()
        }
        now = _utcnow()
        for provider_id, definition in sorted(providers.items()):
            row = existing.get(provider_id)
            if row is None:
                row = ProviderProfile(provider=provider_id)
                self.session.add(row)
            self._apply_profile(row, definition)
            row.synced_at = now
        # 内置定义中消失的活跃档案 → deprecated（不删行）
        for provider_id, row in existing.items():
            if provider_id not in providers and row.status == "active":
                row.status = "deprecated"
        await self.session.flush()

    @staticmethod
    def _apply_profile(row: ProviderProfile, definition: dict[str, Any]) -> None:
        """内置厂商定义 → 档案字段（同步数据，随定义刷新）。"""
        row.display_name = _provider_display_name(row.provider, definition)
        row.api_base = next(
            (url for url in definition.get("default_base_urls", {}).values() if url),
            None,
        )
        row.docs_url = definition.get("website") or None
        row.env_keys = (
            [definition["api_key_env_default"]]
            if definition.get("api_key_env_default")
            else None
        )
        row.capabilities = provider_capabilities(definition)
        row.icon = f"{get_model_catalog_service().provider_icon_name(row.provider) or row.provider}.svg"
        row.provider_profile = {
            "labels": definition.get("labels", {}),
            "description": definition.get("description", ""),
            "model_types": definition.get("model_types", []),
            "default_base_urls": definition.get("default_base_urls", {}),
            "requires_auth": definition.get("requires_auth", True),
            "auth": definition.get("auth", "bearer"),
            "api_key_env_default": definition.get("api_key_env_default", ""),
            "extra_fields": definition.get("extra_fields", []),
            "order": definition.get("order", 99),
        }
        row.status = "active"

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
        就不出现在「新建嵌入模型」的厂商下拉里）。排序：provider 名称
        字母序，generic（自定义兼容接口）固定置底——自定义项永远在
        下拉最下面，与前端追加的「手动输入」尾部项口径一致。
        """
        profiles = (
            (
                await self.session.execute(
                    select(ProviderProfile)
                    .where(
                        ProviderProfile.deleted_flag == False,
                        ProviderProfile.status == "active",
                    )
                    .order_by(_GENERIC_LAST, ProviderProfile.provider)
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

    async def list_provider_options(
        self, capability: str | None = None
    ) -> list[ProviderOptionItem]:
        """厂商选项（轻量，无模型清单）：凭据建档 / 配置绑定凭据下拉的数据源。

        capability 给定时只返回该能力下可用的厂商（如 websearch →
        tavily/serpapi/bing/zhipu/aliyun）。requires_auth / auth 取自
        providers.json 原始定义（存于 provider_profile JSONB）。排序同
        ``list_providers``：名称字母序、generic（自定义）置底。
        """
        await self.ensure_provider_profiles()
        rows = (
            (
                await self.session.execute(
                    select(ProviderProfile)
                    .where(
                        ProviderProfile.deleted_flag == False,  # noqa: E712
                        ProviderProfile.status == "active",
                    )
                    .order_by(_GENERIC_LAST, ProviderProfile.provider)
                )
            )
            .scalars()
            .all()
        )
        items: list[ProviderOptionItem] = []
        for row in rows:
            capabilities = row.capabilities or []
            if capability and capability not in capabilities:
                continue
            extra = row.provider_profile or {}
            # 认证方式(auth: bearer/api_key) → 凭据形态(credential_type) 的口径映射
            auth = str(extra.get("auth") or "bearer")
            test_support = describe_provider_test(row.provider)
            items.append(
                ProviderOptionItem(
                    value=row.provider,
                    label=row.display_name or row.provider,
                    capabilities=capabilities,
                    requires_auth=bool(extra.get("requires_auth", True)),
                    default_credential_type="api_key" if auth in ("bearer", "api_key") else auth,
                    icon_url=f"/api/v1/models/providers/{row.provider}/icon",
                    credential_test_supported=test_support.supported,
                    credential_test_requires_endpoint=test_support.requires_endpoint,
                    credential_test_note=test_support.note,
                )
            )
        return items
