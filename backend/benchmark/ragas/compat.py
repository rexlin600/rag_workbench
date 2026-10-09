"""RAGAS 导入兼容补丁。

ragas 0.3 在顶层 ``ragas.llms.base`` 无条件 ``from langchain_community.chat_models.vertexai
import ChatVertexAI``，而 langchain-community 0.4.x 已移除该模块，导致 import ragas
直接 ModuleNotFoundError。这里用可用的 langchain_google_vertexai（或空壳模块）顶替，
让 ``import ragas`` 在任意环境可用；必须在导入任何 ragas 模块之前调用。
"""

from __future__ import annotations

import os
import sys
from types import ModuleType

_PATCHED = False


def ensure_ragas_importable() -> None:
    """幂等安装 RAGAS 的导入兼容与安全运行时默认值。

    RAGAS 0.3 会在每次 LLM 判分后同步发送匿名遥测。评分沙箱可被独立
    启动，不能假定它已经加载应用的 ``.env``；未显式选择时关闭该网络副作用。
    显式设置为 ``false`` 的部署配置仍会被保留。
    """
    global _PATCHED
    # 必须在 import 任意 ragas 模块前设置；ragas._analytics 会缓存此开关。
    os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")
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
