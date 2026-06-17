"""
mem0 适配服务

将应用内的配置行（LLMConfig / EmbeddingConfig / VectorDatabase）映射为 mem0
的 config dict，并封装 mem0 的 add / search / get_all / delete 能力。

mem0 负责长期记忆的抽取（ADD/UPDATE/DELETE）与向量存储，本服务是应用配置 →
mem0 配置的唯一映射点。所有 mem0 操作均为同步重型调用，统一通过 asyncio.to_thread
执行；后台路径（add/refresh）的所有异常均捕获并记录，绝不向调用方抛出。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any, Dict, List, Optional

# 关闭 mem0 posthog 遥测（必须在导入 mem0 之前设置环境变量）
os.environ.setdefault("MEM0_TELEMETRY", "False")

from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.services.configuration.embedding_config_crud_service import (
    EmbeddingConfigCRUDService,
)
from graphrag_app.services.configuration.llm_config_service import LLMConfigService
from graphrag_app.services.configuration.vector_database_crud_service import (
    VectorDatabaseCRUDService,
)
from graphrag_app.utils.parameter_util import parameters_to_dict

logger = logging.getLogger(__name__)

# 模块级 Memory 实例缓存（mem0 实例创建昂贵，按配置 hash 复用）
_MEMORY_CACHE: Dict[str, Any] = {}

# 应用 LLM 供应商 → mem0 LLM provider 映射；默认走 OpenAI 兼容
_LLM_PROVIDER_MAP = {
    "anthropic": "anthropic",
    "openai": "openai",
    "deepseek": "openai",
    "azure_openai": "azure_openai",
    "ollama": "ollama",
}

# mem0 原生支持的向量库
_SUPPORTED_VECTOR_PROVIDERS = {"milvus", "chroma", "qdrant"}

# 本地 Chroma 回退目录（DashVector 等不支持的向量库降级到此）
_RUNTIME_CHROMA_PATH = os.path.join(os.getcwd(), ".runtime", "mem0_chroma")

_DEFAULT_DIM = 1024


def _resolve_api_key(api_key_env: Optional[str]) -> Optional[str]:
    if not api_key_env:
        return None
    key = os.environ.get(api_key_env)
    if not key:
        logger.warning("[mem0] API Key 环境变量 %s 未设置，相关 provider 可能调用失败", api_key_env)
    return key


def _config_hash(config: Dict[str, Any]) -> str:
    try:
        return json.dumps(config, sort_keys=True, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        return repr(config)


class Mem0Service:
    """应用配置 → mem0 的适配器。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ── 配置构建 ────────────────────────────────────────────────────────────

    async def _resolve_embedding(
        self, embedding_config_id: Optional[int], embedding_override: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """返回 mem0 embedder config 与维度。

        优先使用 lt_cfg.embedding_config_id 对应的 EmbeddingConfig；
        否则回退到 embedding_override（来自 QA 请求 / 恢复的 statistics_data）。
        """
        svc = EmbeddingConfigCRUDService(self.session)
        orm = None
        if embedding_config_id:
            orm = await svc.get_by_id(embedding_config_id)
        if orm is None and embedding_override:
            provider = embedding_override.get("provider")
            model = embedding_override.get("model") or embedding_override.get("model_name")
            if provider and model:
                orm = await svc.get_by_provider_and_model(provider, model)

        if orm is not None:
            dims = list(orm.dimensions or [])
            dim = dims[0] if dims else _DEFAULT_DIM
            # override 可指定优先维度（须在支持列表内）
            if embedding_override and embedding_override.get("dimension"):
                ov_dim = embedding_override["dimension"]
                if not dims or ov_dim in dims:
                    dim = ov_dim
            if orm.is_local:
                return {
                    "provider": "huggingface",
                    "config": {"model": orm.model_name},
                    "dim": dim,
                }
            return {
                "provider": "openai",
                "config": {
                    "model": orm.model_name,
                    "openai_base_url": orm.base_url,
                    "api_key": _resolve_api_key(orm.api_key_env),
                    "embedding_dims": dim,
                },
                "dim": dim,
            }

        # 无 DB 行：纯靠 override（无 api_key_env 信息）
        if embedding_override and embedding_override.get("model"):
            dim = embedding_override.get("dimension") or _DEFAULT_DIM
            return {
                "provider": "openai",
                "config": {
                    "model": embedding_override["model"],
                    "openai_base_url": embedding_override.get("base_url"),
                    "api_key": _resolve_api_key(embedding_override.get("api_key_env")),
                    "embedding_dims": dim,
                },
                "dim": dim,
            }

        raise ValueError("无法解析 embedding 配置：lt_cfg.embedding_config_id 与 override 均缺失")

    async def _resolve_llm(
        self, llm_config_id: Optional[int], llm_override: Optional[Any]
    ) -> Dict[str, Any]:
        """返回 mem0 llm config。

        优先 lt_cfg.llm_config_id；否则回退 llm_override（LLMRuntimeConfig 实例）。
        """
        runtime = None
        if llm_config_id:
            try:
                runtime = await LLMConfigService(self.session).get_by_id(llm_config_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning("[mem0] 加载 LLM 配置 id=%s 失败: %s", llm_config_id, exc)
        if runtime is None:
            runtime = llm_override
        if runtime is None:
            raise ValueError("无法解析 LLM 配置：lt_cfg.llm_config_id 与 override 均缺失")

        provider = (getattr(runtime, "provider", "") or "").lower()
        mem0_provider = _LLM_PROVIDER_MAP.get(provider, "openai")
        max_tokens = getattr(runtime, "max_output_tokens", None) or 2000
        cfg: Dict[str, Any] = {
            "model": runtime.model_name,
            "api_key": _resolve_api_key(getattr(runtime, "api_key_env", None)),
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        if mem0_provider == "openai":
            cfg["openai_base_url"] = getattr(runtime, "base_url", None)
        return {"provider": mem0_provider, "config": cfg}

    async def _resolve_vector_store(
        self,
        provider: Optional[str],
        vector_db_name: Optional[str],
        vector_db_override: Optional[Dict[str, Any]],
        dim: int,
    ) -> Dict[str, Any]:
        """返回 mem0 vector_store config。collection_name 含维度避免不同维度冲突。"""
        if not provider or not vector_db_name:
            if vector_db_override:
                provider = provider or vector_db_override.get("provider")
                vector_db_name = vector_db_name or vector_db_override.get("name")

        collection_name = f"graphrag_mem0_{dim}"
        params: Dict[str, Any] = {}
        prov = (provider or "").lower()

        if provider and vector_db_name:
            try:
                db = await VectorDatabaseCRUDService(self.session).get_by_provider_and_name(
                    provider, vector_db_name
                )
                if db:
                    params = parameters_to_dict(db.parameters)
            except Exception as exc:  # noqa: BLE001
                logger.warning("[mem0] 加载向量库配置失败 provider=%s db=%s: %s",
                               provider, vector_db_name, exc)

        if prov == "milvus":
            host = params.get("host") or "localhost"
            port = params.get("port") or 19530
            url = params.get("url") or f"http://{host}:{port}"
            return {
                "provider": "milvus",
                "config": {
                    "url": url,
                    "token": params.get("token") or params.get("api_key") or "",
                    "collection_name": collection_name,
                    "embedding_model_dims": dim,
                    "metric_type": "COSINE",
                    "db_name": params.get("db_name") or params.get("database") or "default",
                },
            }

        if prov == "chroma":
            host = params.get("host")
            port = params.get("port")
            if host and port:
                return {
                    "provider": "chroma",
                    "config": {
                        "collection_name": collection_name,
                        "host": host,
                        "port": port,
                    },
                }
            path = params.get("data_path") or params.get("path") or _RUNTIME_CHROMA_PATH
            return {
                "provider": "chroma",
                "config": {"collection_name": collection_name, "path": path},
            }

        # DashVector 或任何 mem0 不支持的向量库 → 本地 Chroma 回退
        if prov and prov not in _SUPPORTED_VECTOR_PROVIDERS:
            logger.warning(
                "[mem0] 向量库 provider=%s 不被 mem0 支持，长期记忆改用本地 Chroma 存储 path=%s",
                provider, _RUNTIME_CHROMA_PATH,
            )
        else:
            logger.warning("[mem0] 未提供有效向量库，长期记忆改用本地 Chroma 存储 path=%s",
                           _RUNTIME_CHROMA_PATH)
        return {
            "provider": "chroma",
            "config": {"collection_name": collection_name, "path": _RUNTIME_CHROMA_PATH},
        }

    async def _build_config(
        self,
        lt_cfg,
        *,
        embedding_override: Optional[Dict[str, Any]] = None,
        vector_db_override: Optional[Dict[str, Any]] = None,
        llm_override: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """根据 LongTermMemoryConfig + 可选 override 构建 mem0 config dict。"""
        embed = await self._resolve_embedding(
            getattr(lt_cfg, "embedding_config_id", None), embedding_override
        )
        dim = embed.pop("dim")
        llm = await self._resolve_llm(getattr(lt_cfg, "llm_config_id", None), llm_override)
        vector_store = await self._resolve_vector_store(
            getattr(lt_cfg, "vector_db_provider", None),
            getattr(lt_cfg, "vector_db_name", None),
            vector_db_override,
            dim,
        )
        return {
            "version": "v1.1",
            "llm": llm,
            "embedder": embed,
            "vector_store": vector_store,
        }

    @staticmethod
    def _get_memory(config: Dict[str, Any]):
        """按配置 hash 缓存 mem0 Memory 实例。"""
        from mem0 import Memory

        key = _config_hash(config)
        cached = _MEMORY_CACHE.get(key)
        if cached is not None:
            return cached
        instance = Memory.from_config(config)
        _MEMORY_CACHE[key] = instance
        return instance

    # ── 对外能力 ────────────────────────────────────────────────────────────

    async def add(
        self,
        *,
        lt_cfg,
        user_id: int,
        messages: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None,
        embedding_override: Optional[Dict[str, Any]] = None,
        vector_db_override: Optional[Dict[str, Any]] = None,
        llm_override: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """抽取并写入长期记忆（mem0 内部跑 ADD/UPDATE/DELETE）。后台安全：永不抛出。

        返回 mem0 本次产生的记忆变更事件列表（每项含 event=ADD/UPDATE/DELETE/NONE），
        供调用方判断是否真的发生了变化（用于增量刷新画像）。失败或无变化返回 []。
        """
        if not messages:
            return []
        try:
            config = await self._build_config(
                lt_cfg,
                embedding_override=embedding_override,
                vector_db_override=vector_db_override,
                llm_override=llm_override,
            )
            memory = self._get_memory(config)

            def _run():
                return memory.add(
                    messages,
                    user_id=str(user_id),
                    metadata=metadata or {},
                    infer=True,
                )

            resp = await asyncio.to_thread(_run)
            results = (resp or {}).get("results", []) if isinstance(resp, dict) else (resp or [])
            results = results if isinstance(results, list) else []
            changed = sum(1 for r in results if str(r.get("event", "")).upper() in ("ADD", "UPDATE", "DELETE"))
            logger.info("[mem0] 记忆抽取写入完成 user_id=%s 新消息=%d 变更=%d", user_id, len(messages), changed)
            return results
        except Exception as exc:  # noqa: BLE001
            logger.warning("[mem0] add 失败（不影响主流程）user_id=%s 错误=%s", user_id, exc)
            return []

    @staticmethod
    def has_memory_changes(add_events: List[Dict[str, Any]]) -> bool:
        """判断 add 返回的事件中是否存在实际记忆变更（ADD/UPDATE/DELETE）。"""
        return any(
            str(e.get("event", "")).upper() in ("ADD", "UPDATE", "DELETE")
            for e in (add_events or [])
        )

    async def search(
        self,
        *,
        lt_cfg,
        user_id: int,
        query: str,
        top_k: int,
        threshold: float,
        kb_collection: Optional[str] = None,
        embedding_override: Optional[Dict[str, Any]] = None,
        vector_db_override: Optional[Dict[str, Any]] = None,
        llm_override: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """语义召回长期记忆。失败返回 []。"""
        if top_k <= 0 or not query:
            return []
        try:
            config = await self._build_config(
                lt_cfg,
                embedding_override=embedding_override,
                vector_db_override=vector_db_override,
                llm_override=llm_override,
            )
            memory = self._get_memory(config)

            filters: Dict[str, Any] = {"user_id": str(user_id)}
            if kb_collection:
                filters["kb_collection"] = kb_collection

            def _run():
                return memory.search(
                    query, top_k=top_k, threshold=threshold, filters=filters
                )

            resp = await asyncio.to_thread(_run)
            results = (resp or {}).get("results", []) if isinstance(resp, dict) else (resp or [])
            return [
                {
                    "id": r.get("id"),
                    "memory": r.get("memory"),
                    "score": r.get("score"),
                    "metadata": r.get("metadata") or {},
                }
                for r in results
                if r.get("memory")
            ]
        except Exception as exc:  # noqa: BLE001
            logger.warning("[mem0] search 失败 user_id=%s 错误=%s", user_id, exc)
            return []

    async def get_all(
        self,
        *,
        lt_cfg,
        user_id: int,
        top_k: int = 100,
        embedding_override: Optional[Dict[str, Any]] = None,
        vector_db_override: Optional[Dict[str, Any]] = None,
        llm_override: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """列出用户全部长期记忆。失败返回 []。"""
        try:
            config = await self._build_config(
                lt_cfg,
                embedding_override=embedding_override,
                vector_db_override=vector_db_override,
                llm_override=llm_override,
            )
            memory = self._get_memory(config)

            def _run():
                return memory.get_all(filters={"user_id": str(user_id)}, top_k=top_k)

            resp = await asyncio.to_thread(_run)
            results = (resp or {}).get("results", []) if isinstance(resp, dict) else (resp or [])
            return [
                {
                    "id": r.get("id"),
                    "memory": r.get("memory"),
                    "metadata": r.get("metadata") or {},
                    "created_at": r.get("created_at"),
                    "updated_at": r.get("updated_at"),
                }
                for r in results
                if r.get("memory")
            ]
        except Exception as exc:  # noqa: BLE001
            logger.warning("[mem0] get_all 失败 user_id=%s 错误=%s", user_id, exc)
            return []

    async def delete(
        self,
        *,
        lt_cfg,
        memory_id: str,
        embedding_override: Optional[Dict[str, Any]] = None,
        vector_db_override: Optional[Dict[str, Any]] = None,
        llm_override: Optional[Any] = None,
    ) -> bool:
        """删除一条长期记忆。失败返回 False。"""
        try:
            config = await self._build_config(
                lt_cfg,
                embedding_override=embedding_override,
                vector_db_override=vector_db_override,
                llm_override=llm_override,
            )
            memory = self._get_memory(config)

            def _run():
                return memory.delete(memory_id)

            await asyncio.to_thread(_run)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("[mem0] delete 失败 memory_id=%s 错误=%s", memory_id, exc)
            return False
