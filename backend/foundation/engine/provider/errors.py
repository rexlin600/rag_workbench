"""provider 错误层：引擎能力侧的统一错误类型。

适配器与网关共享的错误分类；厂商私有报错的中文翻译仍在各适配器
（如 ``adapters.llm.runnable`` 的 _translate_api_error）完成，本层只定义
跨适配器/网关的错误契约。
"""
from __future__ import annotations


class ProviderError(RuntimeError):
    """provider 调用失败（携带 provider/model 上下文）。"""

    def __init__(self, message: str, *, provider: str = "", model: str = "") -> None:
        self.provider = provider
        self.model = model
        super().__init__(message)


class ProviderNotSupportedError(ProviderError):
    """请求的能力/协议/承载形态当前不可用（如 grpc 桩、未登记的协议族）。"""
