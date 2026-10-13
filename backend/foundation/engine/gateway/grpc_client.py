"""gRPC 网关客户端（档 B 承载，当前为桩）。

GATEWAY__MODE=grpc 时经本模块访问独立 model_gateway 服务（:50051，
预算/审计/熔断集中）。gRPC 服务端与 proto 封装由 Wave1-C（服务拓扑）补全；
在此之前 grpc 形态统一抛出 :class:`ProviderNotSupportedError`，调用方按
「能力不可用」处理，不影响 local 形态（默认）的任何链路。
"""
from __future__ import annotations

from typing import Any

from foundation.contracts.gateway import (
    Capabilities,
    ChatRequest,
    ChatResult,
    EmbedRequest,
    EmbedResult,
    RerankRequest,
    RerankResult,
)
from foundation.engine.provider.errors import ProviderNotSupportedError

_NOT_SUPPORTED = (
    "GATEWAY__MODE=grpc 需要 model_gateway gRPC 服务（Wave1-C 补全）；"
    "当前请使用 GATEWAY__MODE=local（默认，进程内分发）"
)


class GrpcModelGateway:
    """ModelGateway 的 gRPC 客户端占位实现（全部操作 not_supported）。"""

    async def chat(self, request: ChatRequest) -> ChatResult:
        raise ProviderNotSupportedError(_NOT_SUPPORTED)

    def stream_chat(self, request: ChatRequest) -> Any:
        raise ProviderNotSupportedError(_NOT_SUPPORTED)

    async def embed(self, request: EmbedRequest) -> EmbedResult:
        raise ProviderNotSupportedError(_NOT_SUPPORTED)

    async def rerank(self, request: RerankRequest) -> RerankResult:
        raise ProviderNotSupportedError(_NOT_SUPPORTED)

    async def capabilities(self) -> Capabilities:
        raise ProviderNotSupportedError(_NOT_SUPPORTED)
