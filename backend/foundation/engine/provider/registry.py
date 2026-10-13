"""统一 provider 注册表：协议 / 厂商 / 目录 / 运行时四层协作的入口。

- 目录层（``catalog_service``）：模型能力元数据（上下文窗口/维度/成本/是否思考等）。
- 厂商层（``vendors``）：provider 身份归一 + API Key 环境变量推断。
- 协议层（``base``）：provider 走哪种接入协议（当前 openai-compatible）。
- 运行时层（``runtime``）：适配器实例化预算（超时/重试）与实例缓存。

业务层不直接依赖任何厂商 SDK，统一经本注册表（或各 engine 工厂）获取适配器。
"""
from __future__ import annotations

from typing import Any

from foundation.engine.provider import base, runtime, vendors


class ModelProviderRegistry:
    """四层统一入口。"""

    # ------------------------------------------------------------- 厂商层
    @staticmethod
    def canonical_provider(provider: str) -> str:
        return vendors.canonical_provider(provider)

    @staticmethod
    def api_key_env(provider: str) -> str | None:
        return vendors.api_key_env(provider)

    # ------------------------------------------------------------- 协议层
    @staticmethod
    def protocol_for(provider: str) -> base.ProtocolKind:
        return base.protocol_for(provider)

    # ------------------------------------------------------------- 运行时层
    @staticmethod
    def request_timeout(config: Any) -> float:
        return runtime.request_timeout(config)

    @staticmethod
    def max_retries(config: Any) -> int:
        return runtime.max_retries(config)

    # ------------------------------------------------------------- 能力适配
    @staticmethod
    def create_chat(config: Any) -> Any:
        """按 LLMConfig（或兼容对象）创建/复用 ChatModel。"""
        from foundation.engine.provider.adapters.llm.factory import LLMFactory

        return LLMFactory.create(config)

    @staticmethod
    def create_embed(provider: str, model_name: str, model_config: dict) -> Any:
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        return EmbeddingStrategyFactory.create(provider, model_name, model_config)

    @staticmethod
    def create_rerank(provider: str, model_name: str, model_config: dict) -> Any:
        from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory

        return RerankStrategyFactory.create(provider, model_name, model_config)
