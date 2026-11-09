"""厂商管理服务：ai_providers 的 CRUD、一次性种子与厂商选项查询。

设计口径（厂商数据重构）：厂商是**用户手工维护**的简单档案（中文名 /
英文名 / 展示名 / 图标 / BaseURL / 官网），系统内所有「选择厂商」的下拉
唯一数据源；选中厂商只自动带出展示名与 BaseURL，模型参数、能力特性等
一律由用户手动填写。

- 种子：内置 ``providers.json``（engine/provider/data）仅在表空时一次性
  灌入，给用户一个可修正的起点；此后完全由用户维护，**不再自动同步**；
  存量种子行缺场景标签时按内置定义定向补齐（仅补 NULL，不覆盖用户改动）；
- ``generic``（自定义兼容接口）在下拉中固定置底，与前端「手动输入」尾项
  口径一致；
- ``categories`` 是**用户可维护的场景标签**（可多选），仅用于「选择厂商」
  下拉的场景筛选与归类展示；配置与凭据的绑定兼容性仍为「厂商同源（别名组
  等价）」——标签不构成硬性绑定规则，鉴权口径（requires_auth）不再维护。
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.provider import Provider
from foundation.domains.ai_config.repository.provider import ProviderRepository
from foundation.domains.ai_config.services.credential_connection_probe import (
    describe_provider_test,
)

logger = logging.getLogger(__name__)

# 内置厂商定义与受控图标所在目录（种子数据源 + 图标静态资产）
PROVIDER_DATA_DIR = Path(__file__).resolve().parents[3] / "engine" / "provider" / "data"

# 种子时排除的内置厂商（口径沿用原目录同步：不常见/不适合作内置选项，
# 用户可在厂商管理页自行补建任何厂商）。
EXCLUDED_PROVIDERS: frozenset[str] = frozenset(
    {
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
    }
)

# 种子展示名规范：国内厂商取中文、国外厂商保留英文，generic 固定
# 「自定义兼容接口」。仅影响种子初值，用户可随时在厂商管理页修改。
SEED_DISPLAY_NAMES: dict[str, str] = {
    "generic": "自定义兼容接口",
    "aliyun": "阿里云百炼",
    "zhipu": "智谱",
    "volcengine": "火山引擎",
    "hunyuan": "腾讯混元",
    "siliconflow": "硅基流动",
    "minimax": "MiniMax",
    "moonshot": "月之暗面",
    "deepseek": "DeepSeek",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "openrouter": "OpenRouter",
    "jina": "Jina",
    "elasticsearch": "Elasticsearch",
    "qdrant": "Qdrant",
    "tencent_vectordb": "腾讯云向量数据库",
    "dashvector": "阿里云向量检索",
    "milvus": "Milvus",
    "pgvector": "PostgreSQL",
    "tavily": "Tavily",
    "serpapi": "SerpAPI",
    "bing": "Bing",
    "neo4j": "Neo4j",
    "minio": "MinIO",
    "s3": "Amazon S3",
    "oss": "阿里云对象存储",
    "cos": "腾讯云对象存储",
    "mineru": "MinerU",
    "cloud_http": "云端文档解析服务",
}

# 厂商标识合法形态（与图标端点同口径，防路径穿越）
PROVIDER_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")

GENERIC_PROVIDER = "generic"

# 无专属品牌 SVG 的基础设施厂商按所属场景使用受控类别图标
_CAPABILITY_ICON_DEFAULTS: dict[str, str] = {
    "vector": "vector",
    "graph": "graph",
    "storage": "storage",
    "parsing": "parsing",
}

# 内置定义 model_types → 场景标签推导（种子初值；口径沿用原目录同步）。
# 场景标签 = model_types 推导 ∪ providers.json capabilities 显式补充。
MODEL_TYPE_TO_CATEGORY: dict[str, str] = {
    "chat": "llm",
    "embedding": "embedding",
    "rerank": "rerank",
    "vllm": "vision",
    "asr": "asr",
}

# 场景标签合法集合（与前端场景注册表同词汇；未知标签保留原样供前向兼容展示）
VALID_CATEGORIES: frozenset[str] = frozenset(
    {
        "llm",
        "embedding",
        "rerank",
        "vision",
        "asr",
        "vector",
        "graph",
        "storage",
        "parsing",
        "websearch",
    }
)


def builtin_categories(definition: dict[str, Any]) -> list[str]:
    """内置厂商定义 → 场景标签（model_types 推导 ∪ capabilities 显式，稳定排序）。"""
    derived = (
        MODEL_TYPE_TO_CATEGORY.get(str(mt))
        for mt in definition.get("model_types") or []
    )
    merged = {c for c in derived if c} | {
        str(c) for c in definition.get("capabilities") or []
    }
    return sorted(merged)


def normalize_categories(raw: Any) -> list[str]:
    """请求/种子值 → 规范场景标签列表（去重、小写、保序；空值归一为 None）。"""
    if not raw:
        return []
    seen: dict[str, None] = {}
    for item in raw if isinstance(raw, (list, tuple)) else [raw]:
        key = str(item).strip().lower()
        if key:
            seen.setdefault(key, None)
    return list(seen)


class ProviderSlugError(ValueError):
    """厂商标识不合法（格式 / 保留字）。"""


class ProviderExistsError(ValueError):
    """厂商标识已存在。"""


@lru_cache(maxsize=1)
def load_builtin_provider_definitions() -> dict[str, dict[str, Any]]:
    """读取内置厂商定义（纯本地 JSON，无网络）。进程内缓存、只读共享。"""
    with open(PROVIDER_DATA_DIR / "providers.json", encoding="utf-8") as f:
        doc = json.load(f)
    return doc.get("providers", {})


def _seed_icon_name(provider_id: str, definition: dict[str, Any]) -> str | None:
    """内置定义 → 受控图标资产名（不含扩展名；无资产返回 None）。

    优先显式 ``icon``，其次 slug 自身资产，最后按 capabilities 映射类别图标。
    """
    explicit = str(definition.get("icon") or "").strip()
    if explicit:
        return explicit
    if (PROVIDER_DATA_DIR / "icons" / f"{provider_id}.svg").is_file():
        return provider_id
    for capability in definition.get("capabilities") or []:
        if icon := _CAPABILITY_ICON_DEFAULTS.get(str(capability)):
            return icon
    return None


def build_seed_rows() -> list[dict[str, Any]]:
    """内置厂商定义 → ai_providers 种子行列表（排序后返回；不落库）。"""
    definitions = load_builtin_provider_definitions()
    rows: list[dict[str, Any]] = []
    for provider_id, definition in sorted(definitions.items()):
        if provider_id in EXCLUDED_PROVIDERS:
            continue
        labels = definition.get("labels") or {}
        name_en = str(definition.get("label") or "").strip() or provider_id
        base_urls = definition.get("default_base_urls") or {}
        rows.append(
            {
                "provider": provider_id,
                "name_zh": (
                    str(labels.get("zh-CN")).strip() if labels.get("zh-CN") else None
                ),
                "name_en": name_en,
                "display_name": SEED_DISPLAY_NAMES.get(provider_id) or name_en,
                "base_url": next((url for url in base_urls.values() if url), None),
                "website": str(definition.get("website") or "").strip() or None,
                "icon": _seed_icon_name(provider_id, definition),
                "categories": builtin_categories(definition) or None,
            }
        )
    return rows


class ProviderRegistryService:
    """ai_providers 的查询 / CRUD / 种子入口。"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = ProviderRepository(session)

    # ----------------------------------------------------------------- query
    async def ensure_seeded(self) -> None:
        """首灌（幂等）：表空时一次性导入内置厂商定义。

        只看行数：种子后该表完全归用户维护，任何后续启动都不再回写内置值
        （用户修正过的数据绝不被覆盖）。存量种子行（本字段上线前灌入）缺
        场景标签时按内置定义**仅补 NULL**——用户显式清空（存为空数组）或
        自建的厂商不被触碰。
        """
        if await self.repo.count_active() > 0:
            await self._backfill_categories()
            return
        rows = build_seed_rows()
        if not rows:
            return
        for data in rows:
            self.session.add(Provider(**data))
        await self.session.flush()
        logger.info("[厂商管理] 首灌内置厂商 %d 个（此后由用户维护）", len(rows))

    async def _backfill_categories(self) -> None:
        """存量行 categories IS NULL → 按内置定义补场景标签（幂等，仅 NULL 行）。"""
        definitions = load_builtin_provider_definitions()
        rows = [
            row
            for row in await self.list_vendors()
            if row.categories is None and row.provider in definitions
        ]
        if not rows:
            return
        for row in rows:
            row.categories = builtin_categories(definitions[row.provider]) or None
        await self.session.flush()
        logger.info("[厂商管理] 补齐存量厂商场景标签 %d 个", len(rows))

    async def get_vendor(self, provider: str) -> Provider | None:
        return await self.repo.get_by_provider(provider)

    async def list_vendors(
        self,
        *,
        q: str | None = None,
        category: str | None = None,
    ) -> list[Provider]:
        """厂商档案列表（厂商管理页数据源；量级小，过滤在应用层做保证可移植）。

        - ``q``：标识 / 中文名 / 英文名 / 展示名 / BaseURL / 官网 模糊匹配；
        - ``category``：场景标签命中（categories 含该标签才返回）。
        """
        rows = await self.repo.list_all()
        keyword = (q or "").strip().lower()
        if keyword:
            rows = [
                row
                for row in rows
                if keyword
                in " ".join(
                    (
                        row.provider,
                        row.display_name,
                        row.name_zh or "",
                        row.name_en or "",
                        row.base_url or "",
                        row.website or "",
                    )
                ).lower()
            ]
        cat = (category or "").strip().lower()
        if cat:
            rows = [row for row in rows if cat in (row.categories or [])]
        return rows

    async def list_provider_options(self) -> list[dict[str, Any]]:
        """厂商选项（凭据建档 / 配置绑定 / 各配置页厂商下拉的数据源）。

        附带凭据连通性测试支持位（凭据库「测试」按钮启用/悬浮提示）。
        """
        await self.ensure_seeded()
        items: list[dict[str, Any]] = []
        for row in await self.list_vendors():
            label = row.display_name or row.name_zh or row.name_en or row.provider
            test_support = await describe_provider_test(self.session, row.provider)
            items.append(
                {
                    "value": row.provider,
                    "label": label,
                    "name_zh": row.name_zh,
                    "name_en": row.name_en,
                    "categories": row.categories or [],
                    "base_url": row.base_url or "",
                    "website": row.website or "",
                    "icon_url": f"/api/v1/models/providers/{row.provider}/icon",
                    "credential_test_supported": test_support.supported,
                    "credential_test_requires_endpoint": test_support.requires_endpoint,
                    "credential_test_note": test_support.note,
                }
            )
        return items

    # ------------------------------------------------------------------ crud
    @staticmethod
    def validate_slug(provider: str) -> str:
        """厂商标识规范化与校验（小写 slug；generic 为内置保留标识）。"""
        slug = (provider or "").strip().lower()
        if not slug:
            raise ProviderSlugError("厂商标识不能为空")
        if not PROVIDER_SLUG_PATTERN.fullmatch(slug):
            raise ProviderSlugError(
                "厂商标识只能包含小写字母、数字与 _ . -，且以字母或数字开头"
            )
        return slug

    async def create(self, data: dict[str, Any]) -> Provider:
        # 先首灌再查重：内置种子厂商（可能尚未被任何查询触发）也占用标识
        await self.ensure_seeded()
        slug = self.validate_slug(str(data.get("provider") or ""))
        if await self.repo.get_by_provider(slug) is not None:
            raise ProviderExistsError(f"厂商标识「{slug}」已存在")
        row = Provider(
            provider=slug,
            name_zh=(data.get("name_zh") or None),
            name_en=(data.get("name_en") or None),
            display_name=str(data.get("display_name") or "").strip() or slug,
            icon=(data.get("icon") or None),
            base_url=(data.get("base_url") or None),
            website=(data.get("website") or None),
            categories=(normalize_categories(data.get("categories")) or None),
        )
        return await self.repo.add(row)

    async def update(self, provider: str, data: dict[str, Any]) -> Provider | None:
        row = await self.repo.get_by_provider(provider)
        if row is None:
            return None
        if "name_zh" in data:
            row.name_zh = data.get("name_zh") or None
        if "name_en" in data:
            row.name_en = data.get("name_en") or None
        if "display_name" in data:
            row.display_name = (
                str(data.get("display_name") or "").strip() or row.display_name
            )
        if "icon" in data:
            row.icon = data.get("icon") or None
        if "base_url" in data:
            row.base_url = data.get("base_url") or None
        if "website" in data:
            row.website = data.get("website") or None
        if "categories" in data:
            # 显式提交空数组 = 用户清空场景标签（存 [] 而非 NULL，避免被回填逻辑重置）
            row.categories = normalize_categories(data.get("categories")) or []
        return await self.repo.save(row)

    async def soft_delete(self, provider: str) -> bool:
        row = await self.repo.get_by_provider(provider)
        if row is None:
            return False
        await self.repo.soft_delete(row)
        return True
