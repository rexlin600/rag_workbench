"""RAGAS 导入兼容补丁。

ragas 0.3 在顶层 ``ragas.llms.base`` 无条件 ``from langchain_community.chat_models.vertexai
import ChatVertexAI``，而 langchain-community 0.4.x 已移除该模块，导致 import ragas
直接 ModuleNotFoundError。这里用可用的 langchain_google_vertexai（或空壳模块）顶替，
让 ``import ragas`` 在任意环境可用；必须在导入任何 ragas 模块之前调用。
"""

from __future__ import annotations

import sys
from types import ModuleType

_PATCHED = False


def ensure_ragas_importable() -> None:
    """幂等：为 langchain_community 移除的 vertexai 子模块安装顶替对象。"""
    global _PATCHED
    if _PATCHED:
        return
    try:
        import langchain_google_vertexai  # noqa: F401

        sys.modules["langchain_community.chat_models.vertexai"] = langchain_google_vertexai
        sys.modules["langchain_community.embeddings.vertexai"] = langchain_google_vertexai
    except ImportError:
        if "langchain_community.chat_models.vertexai" not in sys.modules:
            m1 = ModuleType("langchain_community.chat_models.vertexai")
            m1.ChatVertexAI = object
            sys.modules["langchain_community.chat_models.vertexai"] = m1
        if "langchain_community.embeddings.vertexai" not in sys.modules:
            m2 = ModuleType("langchain_community.embeddings.vertexai")
            m2.VertexAIEmbeddings = object
            sys.modules["langchain_community.embeddings.vertexai"] = m2
    _PATCHED = True
