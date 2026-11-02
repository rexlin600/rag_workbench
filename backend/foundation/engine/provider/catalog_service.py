"""模型目录服务。

数据来源：``data/providers.json``（厂商定义）与 ``data/models.generated.json``
（模型目录），以厂商官方文档为核心依据维护（见 ``data/README.md``）。

服务本身只做只读查询与类型归一，不涉及任何厂商协议行为：
前端据此渲染「服务商 → 模型」级联选择并自动带出 Base URL、
上下文窗口、最大输出 Tokens、视觉/思考能力、向量维度等字段。
"""

import fnmatch
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent / "data"

# 部分渠道用 KnowledgeQA 表示对话模型，统一映射为 chat。
_TYPE_ALIASES: dict[str, str] = {
    "chat": "chat",
    "knowledgeqa": "chat",
    "embedding": "embedding",
    "rerank": "rerank",
    "vllm": "vllm",
    "asr": "asr",
}

_SUPPORTED_TYPES = {"chat", "embedding", "rerank", "vllm", "asr"}

# 未提供官方品牌 SVG 的基础设施厂商按所属场景使用受控类别图标。这样各配置
# 页面不会因资产缺失退回通用代码符号，且新增厂商只需维护 capabilities 即可。
_CAPABILITY_ICON_DEFAULTS: dict[str, str] = {
    "vector": "vector",
    "graph": "graph",
    "storage": "storage",
    "parsing": "parsing",
}


def normalize_model_type(raw: str | None) -> str:
    """把任意写法的模型类型归一到目录类型；无法识别时返回空串。"""
    if not raw:
        return ""
    return _TYPE_ALIASES.get(raw.strip().lower(), "")


class ModelCatalogService:
    """内置模型目录的只读查询入口（进程内单例，见 get_model_catalog_service）。"""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = Path(data_dir) if data_dir else _DATA_DIR
        self._providers: dict[str, dict[str, Any]] = {}
        self._models: dict[str, list[dict[str, Any]]] = {}
        self._load()

    @property
    def data_dir(self) -> Path:
        """目录数据所在路径（图标等静态资源也在此下）。"""
        return self._data_dir

    # ------------------------------------------------------------------ load
    def _load(self) -> None:
        providers_path = self._data_dir / "providers.json"
        models_path = self._data_dir / "models.generated.json"
        with open(providers_path, encoding="utf-8") as f:
            providers_doc = json.load(f)
        with open(models_path, encoding="utf-8") as f:
            models_doc = json.load(f)
        self._providers = providers_doc.get("providers", {})
        self._models = models_doc.get("providers", {})
        logger.info(
            "[引擎提供者] 模型目录已加载：%d 个厂商，%d 条模型目录",
            len(self._providers),
            sum(len(v) for v in self._models.values()),
        )

    # ------------------------------------------------------------- providers
    def get_provider(self, provider_id: str) -> dict[str, Any] | None:
        provider = self._providers.get((provider_id or "").strip().lower())
        return self._provider_dto(provider, include_models=False) if provider else None

    def provider_icon_name(self, provider_id: str | None) -> str | None:
        """返回受控图标资产名（不含扩展名）。

        优先厂商在 providers.json 显式指定的 ``icon``，其次使用厂商自身 slug；
        没有专属资产的基础设施厂商按 capability 映射至类别图标。
        """
        definition = self._providers.get((provider_id or "").strip().lower())
        if not definition:
            return None
        explicit = str(definition.get("icon") or "").strip()
        if explicit:
            return explicit
        provider = str(definition.get("id") or provider_id or "").strip().lower()
        if (self._data_dir / "icons" / f"{provider}.svg").is_file():
            return provider
        for capability in definition.get("capabilities") or []:
            if icon := _CAPABILITY_ICON_DEFAULTS.get(str(capability)):
                return icon
        return provider or None

    def list_providers(self, model_type: str | None = None) -> list[dict[str, Any]]:
        """列出厂商（含内置模型目录），按 order 升序；model_type 过滤支持的类型。"""
        wanted = normalize_model_type(model_type)
        if model_type and not wanted:
            raise ValueError(f"未知模型类型: {model_type}")
        out: list[dict[str, Any]] = []
        for pid in sorted(
            self._providers, key=lambda k: (self._providers[k].get("order", 99), k)
        ):
            provider = self._providers[pid]
            if wanted and wanted not in provider.get("model_types", []):
                continue
            out.append(self._provider_dto(provider, include_models=True, model_type=wanted))
        return out

    def _provider_dto(
        self,
        provider: dict[str, Any],
        include_models: bool,
        model_type: str = "",
    ) -> dict[str, Any]:
        pid = provider["id"]
        dto: dict[str, Any] = {
            "value": pid,
            "label": provider.get("label", pid),
            "labels": provider.get("labels", {}),
            "description": provider.get("description", ""),
            "website": provider.get("website", ""),
            # 下方自动带出该服务商的官方平台地址，模型级文档见目录条目的 source。
            "icon_url": f"/api/v1/models/providers/{pid}/icon",
            "default_urls": provider.get("default_base_urls", {}),
            "model_types": provider.get("model_types", []),
            "requires_auth": provider.get("requires_auth", True),
            "auth": provider.get("auth", "bearer"),
            "api_key_env_default": provider.get("api_key_env_default", ""),
            "extra_fields": provider.get("extra_fields", []),
            "order": provider.get("order", 99),
        }
        if not include_models:
            return dto
        wanted_types = [model_type] if model_type else provider.get("model_types", [])
        models: list[dict[str, Any]] = []
        seen = set()
        for mt in wanted_types:
            for entry in self.list_models(pid, mt, include_pattern=True):
                key = (entry["id"], entry.get("match", ""))
                if key in seen:
                    continue
                seen.add(key)
                models.append(entry)
        dto["models"] = models
        return dto

    # ---------------------------------------------------------------- models
    def list_models(
        self,
        provider_id: str,
        model_type: str | None = None,
        include_pattern: bool = False,
    ) -> list[dict[str, Any]]:
        """列出厂商的目录模型（默认跳过 deprecated 与纯通配条目，供下拉选择）。

        ``include_pattern=True`` 时附带通配家族条目（``pattern_only=True``），
        前端用于对未枚举的同族模型名做能力推断，但不渲染进下拉。
        """
        provider_id = (provider_id or "").strip().lower()
        wanted = normalize_model_type(model_type)
        out: list[dict[str, Any]] = []
        for entry in self._models.get(provider_id, []):
            normalized = self._model_dto(entry, include_pattern=include_pattern)
            if normalized is None:
                continue
            if wanted and normalized["type"] != wanted:
                continue
            out.append(normalized)
        return out

    def find_model(
        self, provider_id: str, model_name: str, model_type: str | None = None
    ) -> dict[str, Any] | None:
        """按名称查找目录条目：精确 id → 别名 → 通配 match（最长字面前缀优先）。

        通配条目（如 ``qwen3*``，无固定 id）不进入下拉列表，但参与匹配：
        命中后返回其能力字段，``id`` 为查询的模型名本身。
        """
        provider_id = (provider_id or "").strip().lower()
        needle = (model_name or "").strip().lower()
        if not provider_id or not needle:
            return None
        wanted = normalize_model_type(model_type)
        candidates: list[tuple] = []
        for entry in self._models.get(provider_id, []):
            normalized = self._model_dto(entry)
            if wanted:
                entry_type = normalize_model_type(entry.get("type") or "chat") or "chat"
                if entry_type != wanted:
                    continue
            candidates.append((entry, normalized))
        for _, normalized in candidates:
            if normalized and normalized["id"].lower() == needle:
                return normalized
        for _, normalized in candidates:
            if not normalized:
                continue
            for alias in normalized.get("aliases", []):
                if alias.lower() == needle:
                    return normalized
        best: dict[str, Any] | None = None
        best_score = -1
        for entry, normalized in candidates:
            match = (entry.get("match") or "").lower()
            if not match:
                continue
            if fnmatch.fnmatchcase(needle, match):
                score = len(match.split("*", 1)[0].rstrip("*"))
                if score > best_score:
                    resolved = dict(normalized) if normalized else self._model_dto({**entry, "id": model_name}) or {}
                    best = {
                        **resolved,
                        "id": model_name,
                        "cataloged": bool(normalized),
                        "pattern_only": not normalized,
                    }
                    best_score = score
        return best

    def _model_dto(self, entry: dict[str, Any], include_pattern: bool = False) -> dict[str, Any] | None:
        """目录条目 → 对外 DTO；deprecated 不进入结果。

        纯通配条目（无 id）仅在 include_pattern=True 时返回，
        以 ``pattern_only=True`` 标记，``id`` 即匹配模式。
        """
        mid = (entry.get("id") or "").strip()
        if entry.get("deprecated"):
            return None
        if not mid:
            if not include_pattern or not entry.get("match"):
                return None
            return {
                "id": entry["match"],
                "name": entry.get("name", entry["match"]),
                "type": normalize_model_type(entry.get("type") or "chat") or "chat",
                "match": entry["match"],
                "aliases": [],
                "reasoning": bool(entry.get("reasoning")),
                "input": entry.get("input", ["text"]),
                "context_window": entry.get("context_window"),
                "max_output_tokens": entry.get("max_output_tokens"),
                "dimension": entry.get("dimension"),
                "cost": entry.get("cost"),
                "source": entry.get("source", ""),
                "pattern_only": True,
            }
        return {
            "id": mid,
            "name": entry.get("name", mid),
            "type": normalize_model_type(entry.get("type") or "chat") or "chat",
            "match": entry.get("match", ""),
            "aliases": entry.get("aliases", []),
            "reasoning": bool(entry.get("reasoning")),
            "input": entry.get("input", ["text"]),
            "context_window": entry.get("context_window"),
            "max_output_tokens": entry.get("max_output_tokens"),
            "dimension": entry.get("dimension"),
            "cost": entry.get("cost"),
            # source 为该模型参数的官方文档出处，前端「查看文档」直达。
            "source": entry.get("source", ""),
        }


_SERVICE: ModelCatalogService | None = None


def get_model_catalog_service() -> ModelCatalogService:
    """返回进程级单例；数据文件只读，加载一次即可。"""
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = ModelCatalogService()
    return _SERVICE
