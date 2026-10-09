"""协议层（protocol）：模型接入的协议抽象。

四种能力（chat / embedding / rerank / vllm）当前统一走 OpenAI-compatible
兼容层（多数厂商的 REST 端点都兼容 OpenAI 的 /chat/completions 与
/embeddings 形态）；Anthropic / Gemini / DashScope 等原生协议作为后续
协议适配器的接入点，接入时只需在本层新增一个 ProtocolKind 并在运行时层
注册对应适配器，业务层不感知协议差异。
"""
from __future__ import annotations

from enum import Enum


class Capability(str, Enum):
    """模型能力面。"""

    CHAT = "chat"
    EMBEDDING = "embedding"
    RERANK = "rerank"


class ProtocolKind(str, Enum):
    """接入协议族。"""

    OPENAI_COMPATIBLE = "openai_compatible"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    DASHSCOPE = "dashscope"
    VLLM = "vllm"


# provider → 协议族。当前全部走 openai-compatible；原生协议接入时在此登记。
PROVIDER_PROTOCOLS: dict[str, ProtocolKind] = {
    "anthropic": ProtocolKind.ANTHROPIC,
    "gemini": ProtocolKind.GEMINI,
    "alibaba": ProtocolKind.DASHSCOPE,
}


def protocol_for(provider: str) -> ProtocolKind:
    """返回 provider 的协议族（未登记默认 openai-compatible）。"""
    from .vendors import canonical_provider

    return PROVIDER_PROTOCOLS.get(canonical_provider(provider), ProtocolKind.OPENAI_COMPATIBLE)
