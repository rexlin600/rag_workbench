"""
lite_platform HTTP Client（占位实现）

当前阶段：lite_graphrag_app 通过 Python workspace import 直接使用 lite_platform 的服务。
未来阶段：通过此 Client 调用 lite_platform HTTP API（lite_platform 颁发 token，
          lite_graphrag_app 使用 token 调用 LLM/Rerank 等能力）。
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

PLATFORM_BASE_URL = os.getenv("PLATFORM_BASE_URL", "http://localhost:8081")


class PlatformClient:
    """
    lite_platform HTTP 客户端（占位）

    TODO: 实现以下接口调用：
      - POST /api/v1/auth/token  — 获取服务间 token
      - GET  /api/v1/llm/{id}   — 查询 LLM 配置
      - POST /api/v1/llm/invoke  — 调用 LLM 生成
      - POST /api/v1/llm/embed   — 调用 Embedding 生成
      - POST /api/v1/llm/rerank  — 调用 Rerank 排序
    """

    def __init__(self, base_url: str = PLATFORM_BASE_URL, token: Optional[str] = None):
        self.base_url = base_url.rstrip("/")
        self._token = token

    async def get_llm_config(self, llm_config_id: int) -> Dict[str, Any]:
        raise NotImplementedError("HTTP 集成尚未实现，当前通过 Python import 直接调用")

    async def invoke_llm(self, llm_config_id: int, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError("HTTP 集成尚未实现，当前通过 Python import 直接调用")

    async def embed(self, embedding_model_id: int, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError("HTTP 集成尚未实现，当前通过 Python import 直接调用")

    async def rerank(
        self, rerank_config_id: int, query: str, documents: list[str]
    ) -> list[Dict[str, Any]]:
        raise NotImplementedError("HTTP 集成尚未实现，当前通过 Python import 直接调用")
