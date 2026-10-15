"""ModelGateway gRPC 服务：engine providers 的跨进程转发（档 B 承载）。

职责边界：本服务只做 协议适配 + 治理（预算/审计/熔断/幂等缓存/密钥解析），
模型调用全部转发到 foundation.engine（延迟 import，新旧布局双兼容回退）。
``GATEWAY__MODE=local``（默认）时本服务不部署，进程内 gateway 直接 dispatch。

gRPC 同步服务器与 async engine 的桥接：每个 RPC 在处理器线程内建独立
event loop 驱动 async 调用（流式 Chat 逐步 pump）。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from types import SimpleNamespace
from typing import Any

import grpc

from model_gateway.gen import model_gateway_pb2 as pb2
from model_gateway.gen import model_gateway_pb2_grpc as pb2_grpc
from model_gateway.governance import budget
from model_gateway.governance.audit import AuditRecorder
from model_gateway.governance.cache import IdempotencyCache, cache_key
from model_gateway.governance.circuit import CircuitBreaker
from model_gateway.governance.resolver import KeyResolutionError, resolve_api_key

logger = logging.getLogger(__name__)

SERVICE_VERSION = "1.0.0"


def gateway_settings() -> dict[str, Any]:
    """网关运行参数：Wave2 settings 拆分未就绪时回退环境变量。"""
    try:  # agent B 的 settings.gateway 段（在建）
        from foundation.infra.settings.gateway import GatewaySettings

        settings = GatewaySettings()
        return {
            "mode": settings.mode,
            "budget_limit": settings.budget_limit,
            "circuit_threshold": settings.circuit_threshold,
        }
    except Exception:
        return {
            "mode": os.getenv("GATEWAY__MODE", "local"),
            "budget_limit": float(os.getenv("GATEWAY__BUDGET_LIMIT", "0") or 0),
            "circuit_threshold": int(os.getenv("GATEWAY__CIRCUIT_THRESHOLD", "5")),
        }


# ── engine 转发（模块级函数：测试可 monkeypatch）──────────────────────────────


def _llm_factory():
    for module_path in (
        "foundation.engine.provider.adapters.llm.factory",  # R2 新布局
        "foundation.engine.llm.factory",                     # 旧布局回退
    ):
        try:
            return __import__(module_path, fromlist=["LLMFactory"]).LLMFactory
        except ImportError:
            continue
    raise ImportError("engine LLMFactory 不可用（新旧布局均未找到）")


def _load_config_row(kind: str, config_id: int) -> Any:
    """cfg_*_config 行加载（同步会话；行不存在抛 NotFound）。"""
    from foundation.infra.database import get_sync_db

    if kind == "llm":
        from foundation.domains.ai_config.models.llm_config import LLMConfig
    elif kind == "embedding":
        from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    elif kind == "rerank":
        from foundation.domains.ai_config.models.rerank_config import RerankConfig
    else:
        raise ValueError(f"未知配置类型: {kind}")

    session = get_sync_db()
    try:
        row = session.get(LLMConfig if kind == "llm" else
                          EmbeddingConfig if kind == "embedding" else RerankConfig,
                          int(config_id))
    finally:
        session.close()
    if row is None:
        raise KeyError(f"{kind} 配置不存在: id={config_id}")
    return row


async def engine_chat_stream(config_row: Any, messages: list[dict[str, str]], overrides: dict):
    """引擎流式对话：逐个产出 (kind, text|usage) 二元组。"""
    chat_model = _llm_factory().create(config_row)
    usage: dict | None = None
    async for chunk in chat_model.astream(messages):
        text = getattr(chunk, "content", "")
        if isinstance(text, list):  # 多模态内容块：拼接文本块
            text = "".join(
                block.get("text", "") for block in text if isinstance(block, dict)
            )
        # usage_metadata（langchain v0.3+）：最后一块携带
        meta = getattr(chunk, "usage_metadata", None)
        if isinstance(meta, dict):
            usage = {
                "prompt_tokens": int(meta.get("input_tokens") or 0),
                "completion_tokens": int(meta.get("output_tokens") or 0),
                "total_tokens": int(meta.get("total_tokens") or 0),
            }
        if text:
            yield "token", text, None
    if usage:
        yield "usage", None, usage


def engine_embed(config_row: Any, texts: list[str]) -> list[list[float]]:
    """引擎批量嵌入（同步）。"""
    from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

    dimension = int(getattr(config_row, "dimension", 0) or 0)
    extra = getattr(config_row, "model_config_extra", None) or {}
    if not isinstance(extra, dict):
        extra = {}
    strategy = EmbeddingStrategyFactory.create(
        getattr(config_row, "provider", ""), getattr(config_row, "model_name", ""), extra
    )
    return strategy.embed_batch(texts, dimension)


def engine_rerank(config_row: Any, query: str, documents: list[str], top_n: int) -> list[float]:
    """引擎重排（engine rerank 是 async；docs 包装为 VectorSearchResult 同构对象）。"""
    from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory

    extra = getattr(config_row, "model_config_extra", None) or {}
    if not isinstance(extra, dict):
        extra = {}
    strategy = RerankStrategyFactory.create(
        getattr(config_row, "provider", ""), getattr(config_row, "model_name", ""), extra
    )
    shims = [
        SimpleNamespace(id=f"doc-{i}", content=doc, score=0.0, raw_score=0.0, custom_fields=None)
        for i, doc in enumerate(documents)
    ]
    loop = asyncio.new_event_loop()
    try:
        response = loop.run_until_complete(
            strategy.rerank(query, shims, top_n=top_n or None)
        )
    finally:
        loop.close()
    # response.results 按 rank 排列；回填与请求 documents 等长的分数序列
    scores = [0.0] * len(documents)
    for item in getattr(response, "results", []):
        idx = getattr(item, "index", None)
        if idx is None and isinstance(item, dict):
            idx = item.get("index")
        score = getattr(item, "score", None)
        if score is None and isinstance(item, dict):
            score = item.get("score")
        if idx is not None and 0 <= int(idx) < len(scores):
            scores[int(idx)] = float(score or 0.0)
    return scores


_INVOKE_ENDPOINTS: dict[str, Any] = {}


def register_invoke_endpoint(name: str, handler) -> None:
    """Invoke 透传端点注册（engine 兜底通道；endpoint 名全局唯一）。"""
    _INVOKE_ENDPOINTS[name] = handler


# ── gRPC servicer ────────────────────────────────────────────────────────────


class ModelGatewayService(pb2_grpc.ModelGatewayServicer):
    def __init__(
        self,
        *,
        audit: AuditRecorder | None = None,
        breaker: CircuitBreaker | None = None,
        cache: IdempotencyCache | None = None,
        budget_limit: float | None = None,
    ):
        settings = gateway_settings()
        self.audit = audit or AuditRecorder()
        self.breaker = breaker or CircuitBreaker(threshold=settings["circuit_threshold"])
        self.cache = cache or IdempotencyCache()
        self.budget_limit = budget_limit if budget_limit is not None else settings["budget_limit"]

    # ── 治理前置 ─────────────────────────────────────────────────────────
    def _guard(self, context, key: str, config_kind: str):
        """熔断 + 预算准入；拒绝时 abort 并返回 False。"""
        if not self.breaker.allow(key):
            context.abort(grpc.StatusCode.UNAVAILABLE, f"熔断开启，拒绝调用: {key}")
        if self.budget_limit and self.budget_limit > 0:
            from foundation.infra.database import get_sync_db

            session = get_sync_db()
            try:
                allowed = budget.within_budget(
                    session, budget_limit=self.budget_limit, config_kind=config_kind
                )
            finally:
                session.close()
            if not allowed:
                context.abort(grpc.StatusCode.RESOURCE_EXHAUSTED, "预算已耗尽")

    # ── Chat（server-streaming）──────────────────────────────────────────
    def Chat(self, request, context):
        ref = request.config_ref
        key = f"llm:{ref.config_id}"
        self._guard(context, key, "llm")
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        overrides = (
            json.loads(request.runtime_overrides_json)
            if request.runtime_overrides_json else {}
        )
        ctx = self.audit.begin(
            config_kind="llm",
            config_id=ref.config_id,
            model_key=None,
            purpose=request.purpose or None,
            trace_id=request.trace_id or None,
        )

        loop = asyncio.new_event_loop()
        try:
            config_row = _load_config_row("llm", ref.config_id)
            ctx["model_key"] = (
                f"{getattr(config_row, 'provider', '')}/{getattr(config_row, 'model_name', '')}"
            )
            agen = engine_chat_stream(config_row, messages, overrides)
            usage = None
            while True:
                try:
                    kind, text, usage_payload = loop.run_until_complete(agen.__anext__())
                except StopAsyncIteration:
                    break
                if kind == "usage":
                    usage = usage_payload
                yield pb2.ChatChunk(
                    kind=getattr(pb2, f"CHUNK_KIND_{kind.upper()}"),
                    text=text or "",
                    usage_json=json.dumps(usage_payload) if usage_payload else "",
                )
            self.breaker.record_success(key)
            self.audit.finish_success(
                ctx,
                prompt_tokens=(usage or {}).get("prompt_tokens", 0),
                completion_tokens=(usage or {}).get("completion_tokens", 0),
            )
            yield pb2.ChatChunk(kind=pb2.CHUNK_KIND_DONE, usage_json=json.dumps(usage) if usage else "")
        except grpc.RpcError:
            raise
        except (KeyResolutionError, KeyError) as exc:
            self.breaker.record_failure(key, str(exc))
            self.audit.finish_error(ctx, str(exc))
            context.abort(grpc.StatusCode.NOT_FOUND, str(exc))
        except Exception as exc:  # noqa: BLE001
            self.breaker.record_failure(key, str(exc))
            self.audit.finish_error(ctx, str(exc))
            context.abort(grpc.StatusCode.INTERNAL, f"chat 失败: {exc}")
        finally:
            loop.close()

    # ── Embed（幂等缓存）─────────────────────────────────────────────────
    def Embed(self, request, context):
        ref = request.config_ref
        key = f"embedding:{ref.config_id}"
        self._guard(context, key, "embedding")
        cache_k = cache_key("embed", ref.config_id, tuple(request.texts), request.purpose)
        cached = self.cache.get(cache_k)
        if cached is not None:
            vectors, usage_json = cached
            return pb2.EmbedReply(
                vectors=[pb2.EmbedVector(values=v) for v in vectors],
                usage_json=usage_json,
            )

        ctx = self.audit.begin(
            config_kind="embedding",
            config_id=ref.config_id,
            purpose=request.purpose or None,
            trace_id=request.trace_id or None,
        )
        started = time.monotonic()
        try:
            config_row = _load_config_row("embedding", ref.config_id)
            resolve_api_key(config_row, kind="embedding")  # 调用前先过凭据链
            vectors = engine_embed(config_row, list(request.texts))
        except grpc.RpcError:
            raise
        except (KeyResolutionError, KeyError) as exc:
            self.breaker.record_failure(key, str(exc))
            self.audit.finish_error(ctx, str(exc))
            context.abort(grpc.StatusCode.NOT_FOUND, str(exc))
        except Exception as exc:  # noqa: BLE001
            self.breaker.record_failure(key, str(exc))
            self.audit.finish_error(ctx, str(exc))
            context.abort(grpc.StatusCode.INTERNAL, f"embed 失败: {exc}")
        self.breaker.record_success(key)
        usage_json = json.dumps({
            "texts": len(request.texts),
            "duration_ms": int((time.monotonic() - started) * 1000),
        })
        self.audit.finish_success(ctx, detail={"texts": len(request.texts)})
        self.cache.put(cache_k, (vectors, usage_json))
        return pb2.EmbedReply(
            vectors=[pb2.EmbedVector(values=v) for v in vectors],
            usage_json=usage_json,
        )

    # ── Rerank ───────────────────────────────────────────────────────────
    def Rerank(self, request, context):
        ref = request.config_ref
        key = f"rerank:{ref.config_id}"
        self._guard(context, key, "rerank")
        ctx = self.audit.begin(
            config_kind="rerank",
            config_id=ref.config_id,
            trace_id=request.trace_id or None,
        )
        try:
            config_row = _load_config_row("rerank", ref.config_id)
            resolve_api_key(config_row, kind="rerank")
            scores = engine_rerank(
                config_row, request.query, list(request.documents), request.top_n
            )
        except grpc.RpcError:
            raise
        except (KeyResolutionError, KeyError) as exc:
            self.breaker.record_failure(key, str(exc))
            self.audit.finish_error(ctx, str(exc))
            context.abort(grpc.StatusCode.NOT_FOUND, str(exc))
        except Exception as exc:  # noqa: BLE001
            self.breaker.record_failure(key, str(exc))
            self.audit.finish_error(ctx, str(exc))
            context.abort(grpc.StatusCode.INTERNAL, f"rerank 失败: {exc}")
        self.breaker.record_success(key)
        self.audit.finish_success(ctx, detail={"documents": len(request.documents)})
        return pb2.RerankReply(scores=scores)

    # ── Capabilities ─────────────────────────────────────────────────────
    def Capabilities(self, request, context):
        budget_remaining = -1.0
        if self.budget_limit and self.budget_limit > 0:
            from foundation.infra.database import get_sync_db

            session = get_sync_db()
            try:
                budget_remaining = budget.remaining_budget(
                    session, budget_limit=self.budget_limit
                )
            except Exception:
                budget_remaining = -1.0
            finally:
                session.close()
        return pb2.CapabilitiesReply(
            healthy=True,
            budget_remaining=budget_remaining,
            version=SERVICE_VERSION,
        )

    # ── Invoke（通用透传）────────────────────────────────────────────────
    def Invoke(self, request, context):
        handler = _INVOKE_ENDPOINTS.get(request.endpoint)
        if handler is None:
            context.abort(
                grpc.StatusCode.UNIMPLEMENTED,
                f"未注册的透传端点: {request.endpoint}",
            )
        cache_k = cache_key("invoke", request.endpoint, request.payload_json)
        cached = self.cache.get(cache_k)
        if cached is not None:
            return pb2.InvokeReply(ok=True, result_json=cached)
        try:
            payload = json.loads(request.payload_json) if request.payload_json else {}
            result = handler(payload)
            result_json = json.dumps(result, ensure_ascii=False, default=str)
        except Exception as exc:  # noqa: BLE001
            context.abort(grpc.StatusCode.INTERNAL, f"invoke 失败: {exc}")
        self.cache.put(cache_k, result_json)
        return pb2.InvokeReply(ok=True, result_json=result_json)


def serve(port: int | None = None) -> None:
    """启动 gRPC 服务（python -m model_gateway，:50051）。"""
    from foundation.infra.settings.core import LOG_LEVEL
    from foundation.infra.settings.gateway import GATEWAY_GRPC_PORT

    port = port or GATEWAY_GRPC_PORT
    logging.basicConfig(level=LOG_LEVEL)
    server = grpc.server(
        options=[("grpc.max_receive_message_length", 64 * 1024 * 1024)]
    )
    pb2_grpc.add_ModelGatewayServicer_to_server(ModelGatewayService(), server)
    bound = server.add_insecure_port(f"[::]:{port}")
    if bound == 0:
        raise RuntimeError(f"gRPC 端口绑定失败: {port}")
    server.start()
    logger.info("[model_gateway] gRPC 服务已启动 port=%d", port)
    server.wait_for_termination()
