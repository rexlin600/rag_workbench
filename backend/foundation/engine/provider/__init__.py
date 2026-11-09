"""provider 层：厂商身份 / 协议 / 运行时 / 传输 / 能力适配器的统一入口。

与相邻包的边界：
- ``foundation.engine.core`` = 能力注册表 / 生命周期（engine 顶层编排）
- ``foundation.engine.provider.adapters`` = 各能力（llm / embed / rerank）适配器
- ``foundation.domains.ai_config`` = 厂商管理表（ai_providers，用户手工维护的
  厂商档案）与内置 ``data/providers.json`` 种子
- 本包 = 厂商身份与接入元数据（协议、API Key 默认值、适配器选择），
  覆盖全部模型类型（chat / embedding / rerank / vllm / asr），不限于 LLM。
"""
from . import base, runtime, vendors
from .registry import ModelProviderRegistry

__all__ = [
    "ModelProviderRegistry",
    "base",
    "runtime",
    "vendors",
]
