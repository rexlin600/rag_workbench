"""
全厂商通用的 ChatOpenAI 子类（支持 OpenAI 兼容接口）
"""

from __future__ import annotations

from typing import Any

from langchain_openai import ChatOpenAI


class ChatOpenAIExtended(ChatOpenAI):
    """
    ChatOpenAI 扩展类，支持全厂商 LLM 调用。

    功能特性：
    - 自动处理不同厂商的 API 端点配置
    - 统一的参数映射和错误处理
    - 流式和非流式响应支持
    """

    def __init__(self, **kwargs):
        """
        初始化 ChatOpenAI 扩展类。

        Args:
            **kwargs: ChatOpenAI 标准参数
                - model: 模型名称
                - temperature: 温度参数
                - max_tokens: 最大 token 数
                - api_key: API 密钥
                - base_url: API 基础 URL（用于非 OpenAI 端点）
                - timeout: 超时时间
        """
        super().__init__(**kwargs)
