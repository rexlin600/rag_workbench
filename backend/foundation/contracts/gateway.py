"""模型网关契约（ModelGateway：模型调用的唯一入口，双形态承载）。

- local 形态：进程内 dispatch 到 engine providers（凭据经 cfg_credential 解密）
- grpc 形态：model_gateway 服务的客户端（:50051，预算/审计集中）

同一状态机两种承载；gRPC ChatChunk.kind 与 StreamChunk.type 一一对应。
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class StreamChunkType(str, Enum):
    """流式分块类型（SSE 五事件的进程内对应物）。"""

    PROGRESS = "progress"
    TOKEN = "token"
    REASONING = "reasoning"
    USAGE = "usage"
    ERROR = "error"
    DONE = "done"


class StreamChunk(BaseModel):
    """一次流式调用的增量分块。"""

    type: StreamChunkType
    text: str | None = None
    stage: str | None = None
    percent: float | None = None
    usage: dict[str, Any] | None = None
    error: str | None = None
    meta: dict[str, Any] | None = None


class ChatMessageIn(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """一次对话补全调用；config_ref 指向 cfg_llm_config 行（运行时经凭据链解密）。"""

    config_ref: "ConfigRef"
    messages: list[ChatMessageIn]
    runtime_overrides: dict[str, Any] = Field(default_factory=dict)
    stream: bool = False
    purpose: str = "qa"


class ChatResult(BaseModel):
    text: str
    reasoning: str | None = None
    usage: dict[str, Any] | None = None


class EmbedRequest(BaseModel):
    config_ref: "ConfigRef"
    texts: list[str]
    purpose: Literal["index", "query"] = "query"


class EmbedResult(BaseModel):
    vectors: list[list[float]]


class RerankRequest(BaseModel):
    config_ref: "ConfigRef"
    query: str
    documents: list[str]
    top_n: int = 5


class RerankResult(BaseModel):
    scores: list[float]


class Capabilities(BaseModel):
    """网关健康与预算余量（grpc_client 熔断判据；local 形态恒健康）。"""

    healthy: bool = True
    budget_remaining: float | None = None
    version: str = ""


class ConfigRef(BaseModel):
    """模型配置引用（只带 id，不带密钥——密钥解析是网关实现细节）。"""

    kind: Literal["llm", "embedding", "rerank"]
    config_id: int


class ModelGateway(Protocol):
    """模型调用唯一入口（call/direct 双形态同签名）。"""

    async def chat(self, request: ChatRequest) -> ChatResult: ...

    def stream_chat(self, request: ChatRequest) -> Any:  # AsyncIterator[StreamChunk]
        ...

    async def embed(self, request: EmbedRequest) -> EmbedResult: ...

    async def rerank(self, request: RerankRequest) -> RerankResult: ...

    async def capabilities(self) -> Capabilities: ...
