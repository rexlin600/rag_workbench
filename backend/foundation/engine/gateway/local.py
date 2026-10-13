"""进程内模型网关（gateway.local）：contracts.gateway.ModelGateway 的 local 形态。

进程内分发到 provider 层现有适配器：
- chat / stream_chat → ``adapters.llm.LLMRunnable``（ainvoke / astream_chunks 包装）
- embed → ``adapters.embed`` 策略 + 隔离查询线程池（run_query_embedding）
- rerank → ``adapters.rerank`` 策略（字符串文档经 shim 包装成检索结果对象）

配置解析：ConfigRef 只带 ``cfg_*_config`` 行 id；本模块经 SQLAlchemy ``text``
轻量 SQL 读行（**不 import foundation.domains**），组装各适配器的 duck-type
配置。密钥解析仍走 ``_resolve_api_key`` 现状（环境变量；凭据链解密由
Wave2-H 替换，本层不感知密钥明文）。
"""
from __future__ import annotations

import logging
import threading
from types import SimpleNamespace
from typing import Any

from sqlalchemy import text

from foundation.contracts.gateway import (
    Capabilities,
    ChatRequest,
    ChatResult,
    EmbedRequest,
    EmbedResult,
    RerankRequest,
    RerankResult,
    StreamChunk,
    StreamChunkType,
)
from foundation.engine.provider.errors import ProviderError

logger = logging.getLogger(__name__)

_DEFAULT_EMBED_DIMENSION = 1024

_LLM_SELECT = text(
    """
    SELECT id, provider, model_name, base_url, api_key_env,
           credential_id, api_key_cipher,
           default_parameters, provider_extra, extra_headers,
           supports_streaming, supports_reasoning
    FROM cfg_llm_config
    WHERE id = :config_id AND deleted_flag = false AND is_enabled = true
    """
)
_EMBED_SELECT = text(
    """
    SELECT id, provider, model_name, is_local, dimensions, max_input_length,
           tokenizer_path, base_url, api_key_env, credential_id, api_key_cipher,
           model_config_extra
    FROM cfg_embedding_config
    WHERE id = :config_id AND deleted_flag = false AND is_enabled = true
    """
)
_RERANK_SELECT = text(
    """
    SELECT id, provider, model_name, base_url, tokenizer_path,
           parameters, score_min, score_max, credential_id, api_key_cipher
    FROM cfg_rerank_config
    WHERE id = :config_id AND deleted_flag = false AND is_enabled = true
    """
)


class ConfigNotFoundError(ProviderError):
    """ConfigRef 指向的模型配置行不存在 / 已禁用。"""


# --------------------------------------------------------------------- 配置装配
def _llm_row_to_view(row: Any) -> SimpleNamespace:
    """cfg_llm_config 行 → LLMFactory/LLMRunnable 的 duck-type 配置。"""
    return SimpleNamespace(
        id=row.id,
        provider=row.provider,
        model_name=row.model_name,
        base_url=row.base_url,
        api_key_env=row.api_key_env,
        credential_id=getattr(row, "credential_id", None),
        api_key_cipher=getattr(row, "api_key_cipher", None),
        default_parameters=dict(row.default_parameters or {}),
        provider_extra=dict(row.provider_extra or {}),
        extra_headers=dict(row.extra_headers) if row.extra_headers else None,
        supports_streaming=bool(row.supports_streaming),
        supports_reasoning=bool(row.supports_reasoning),
    )


def _embed_row_to_config(row: Any) -> SimpleNamespace:
    """cfg_embedding_config 行 → (配置视图, 策略 model_config dict)。

    dict 形状与 qa ``_embed_config_from_record`` 一致：显式列覆盖 model_config_extra。
    """
    extra = row.model_config_extra or {}
    if not isinstance(extra, dict):
        extra = {}
    model_config = {
        **extra,
        "dimensions": list(row.dimensions or []),
        "max_input_length": row.max_input_length,
        "is_local": bool(row.is_local),
        "tokenizer_path": row.tokenizer_path,
        "base_url": row.base_url,
        "api_key_env": row.api_key_env,
        "credential_id": getattr(row, "credential_id", None),
        "api_key_cipher": getattr(row, "api_key_cipher", None),
    }
    view = SimpleNamespace(id=row.id, provider=row.provider, model_name=row.model_name)
    return view, model_config


def _rerank_row_to_config(row: Any) -> tuple[SimpleNamespace, dict[str, Any]]:
    """cfg_rerank_config 行 → (配置视图, 策略 model_config dict)。

    只携带非空键：rerank 策略经 _get_config_value 读取，显式 None 会覆盖
    策略内置默认端点。parameters（JSON 数组 [{name,value,default}]）原样透传。
    """
    model_config: dict[str, Any] = {}
    if row.base_url:
        model_config["base_url"] = row.base_url
    if row.tokenizer_path:
        model_config["tokenizer_path"] = row.tokenizer_path
    if getattr(row, "credential_id", None):
        model_config["credential_id"] = row.credential_id
    if getattr(row, "api_key_cipher", None):
        model_config["api_key_cipher"] = row.api_key_cipher
    if row.parameters:
        model_config["parameters"] = row.parameters
    if row.score_min is not None:
        model_config["score_min"] = row.score_min
    if row.score_max is not None:
        model_config["score_max"] = row.score_max
    view = SimpleNamespace(id=row.id, provider=row.provider, model_name=row.model_name)
    return view, model_config


_ROW_ASSEMBLERS = {
    "llm": (_LLM_SELECT, _llm_row_to_view),
    "embedding": (_EMBED_SELECT, _embed_row_to_config),
    "rerank": (_RERANK_SELECT, _rerank_row_to_config),
}


class LocalModelGateway:
    """ModelGateway 的进程内实现（GATEWAY__MODE=local，默认形态）。

    ``session_factory`` 语义同 ``core.catalog.EngineCatalogReader``（测试注入假工厂）。
    """

    def __init__(self, session_factory: Any = None) -> None:
        self._session_factory = session_factory

    # ------------------------------------------------------------- 配置解析
    async def _load_config(self, kind: str, config_id: int) -> Any:
        if kind not in _ROW_ASSEMBLERS:
            raise ConfigNotFoundError(f"未知配置类型: {kind!r}")
        stmt, assembler = _ROW_ASSEMBLERS[kind]
        from foundation.engine.core.catalog import default_session_factory

        factory = self._session_factory or default_session_factory
        async with factory() as session:
            result = await session.execute(stmt, {"config_id": int(config_id)})
            row = result.mappings().first()
        if row is None:
            raise ConfigNotFoundError(
                f"模型配置不存在或已禁用: kind={kind} config_id={config_id}"
            )
        return assembler(row)

    # ----------------------------------------------------------------- chat
    async def chat(self, request: ChatRequest) -> ChatResult:
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable

        cfg = await self._load_config(request.config_ref.kind, request.config_ref.config_id)
        if request.config_ref.kind != "llm":
            raise ConfigNotFoundError(
                f"chat 需要 llm 配置，收到 kind={request.config_ref.kind!r}"
            )
        runnable = LLMRunnable(cfg, runtime_params=request.runtime_overrides)
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        resp = await runnable.ainvoke(messages)
        return ChatResult(
            text=resp.content,
            reasoning=resp.reasoning_content,
            usage={
                "input_tokens": resp.input_tokens,
                "output_tokens": resp.output_tokens,
                "total_tokens": resp.total_tokens,
                "model": resp.model,
            },
        )

    def stream_chat(self, request: ChatRequest) -> Any:
        """流式对话：包装 LLMRunnable.astream_chunks → contracts StreamChunk。

        末尾补一个 DONE 分块；不支持流式的模型（o-系列）由 runnable 自动
        降级为单次调用后一次性产出。
        """
        return self._stream_chat(request)

    async def _stream_chat(self, request: ChatRequest) -> Any:
        from foundation.engine.provider.adapters.llm.types import StreamChunkType as LLMChunkType
        from foundation.engine.provider.adapters.llm.runnable import LLMRunnable

        cfg = await self._load_config(request.config_ref.kind, request.config_ref.config_id)
        if request.config_ref.kind != "llm":
            raise ConfigNotFoundError(
                f"chat 需要 llm 配置，收到 kind={request.config_ref.kind!r}"
            )
        runnable = LLMRunnable(cfg, runtime_params=request.runtime_overrides)
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        async for chunk in runnable.astream_chunks(messages):
            if chunk.type == LLMChunkType.TOKEN:
                yield StreamChunk(type=StreamChunkType.TOKEN, text=chunk.content)
            elif chunk.type == LLMChunkType.REASONING:
                yield StreamChunk(type=StreamChunkType.REASONING, text=chunk.content)
            elif chunk.type == LLMChunkType.USAGE:
                yield StreamChunk(
                    type=StreamChunkType.USAGE,
                    usage={
                        "input_tokens": chunk.input_tokens,
                        "output_tokens": chunk.output_tokens,
                    },
                )
            elif chunk.type == LLMChunkType.ERROR:
                yield StreamChunk(type=StreamChunkType.ERROR, error=chunk.error)
        yield StreamChunk(type=StreamChunkType.DONE)

    # ---------------------------------------------------------------- embed
    async def embed(self, request: EmbedRequest) -> EmbedResult:
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory
        from foundation.engine.provider.adapters.embed.query_executor import run_query_embedding

        cfg, model_config = await self._load_config(
            request.config_ref.kind, request.config_ref.config_id
        )
        if request.config_ref.kind != "embedding":
            raise ConfigNotFoundError(
                f"embed 需要 embedding 配置，收到 kind={request.config_ref.kind!r}"
            )
        dimensions = model_config.get("dimensions") or []
        dimension = int(dimensions[0]) if dimensions else _DEFAULT_EMBED_DIMENSION
        strategy = EmbeddingStrategyFactory.create(
            provider=cfg.provider,
            model_name=cfg.model_name,
            model_config=model_config,
        )
        vectors: list[list[float]] = []
        # embed() 单文本签名（含维度白名单校验/截断/L2 归一），批量逐条经
        # 隔离线程池执行，与在线查询链路共享 Provider 并发闸门
        for text_item in request.texts:
            vector = await run_query_embedding(
                strategy.embed,
                text_item,
                dimension,
                provider=cfg.provider,
            )
            vectors.append(list(vector))
        return EmbedResult(vectors=vectors)

    # --------------------------------------------------------------- rerank
    async def rerank(self, request: RerankRequest) -> RerankResult:
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory

        cfg, model_config = await self._load_config(
            request.config_ref.kind, request.config_ref.config_id
        )
        if request.config_ref.kind != "rerank":
            raise ConfigNotFoundError(
                f"rerank 需要 rerank 配置，收到 kind={request.config_ref.kind!r}"
            )
        strategy = RerankStrategyFactory.create(
            provider=cfg.provider,
            model_name=cfg.model_name,
            model_config=model_config,
        )
        # 策略的 rerank() 面向检索结果对象（id/score/content/...）；
        # 网关契约是纯文本 documents，经 shim 补齐属性访问面
        docs = [
            _RerankDocument(index=i, content=content)
            for i, content in enumerate(request.documents)
        ]
        response = await strategy.rerank(
            query=request.query,
            search_results=docs,
            top_n=request.top_n,
        )
        scores = [0.0] * len(request.documents)
        for result in response.results:
            scores[result.original_rank - 1] = float(result.rerank_score)
        return RerankResult(scores=scores)

    # ---------------------------------------------------------- capabilities
    async def capabilities(self) -> Capabilities:
        """local 形态恒健康（无独立进程/预算可查）。"""
        return Capabilities(healthy=True, version="local")


class _RerankDocument(SimpleNamespace):
    """纯文本文档 → rerank 策略的结果对象 shim（id/score/content/...）。"""

    def __init__(self, index: int, content: str) -> None:
        super().__init__(
            id=f"doc-{index}",
            score=0.0,
            raw_score=None,
            content=content,
            custom_fields={},
            metadata={},
        )


_GATEWAY: LocalModelGateway | None = None
_GATEWAY_LOCK = threading.Lock()


def get_local_model_gateway() -> LocalModelGateway:
    """返回进程级单例（local 形态）。"""
    global _GATEWAY
    if _GATEWAY is None:
        with _GATEWAY_LOCK:
            if _GATEWAY is None:
                _GATEWAY = LocalModelGateway()
    return _GATEWAY
