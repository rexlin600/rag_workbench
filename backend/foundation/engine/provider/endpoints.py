"""端点层（endpoint）：provider 接入端点的归一与默认值。

LLM/Embedding/Rerank 的 base_url 允许配置成完整端点（如
``.../chat/completions``）；接入层（openai-sdk transport）期望的是根 URL。
本层负责把遗留写法归一为接入层期望的形态；provider 默认 Base URL 数据
见 ``provider/data/providers.json``（经 ``catalog_service`` 读取）。
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# 遗留配置里出现的完整 chat 端点后缀
LEGACY_CHAT_COMPLETIONS_SUFFIX = "/chat/completions"


def normalize_base_url(base_url: str | None) -> str | None:
    """把旧版 ``.../chat/completions`` 端点剥离为 ``ChatOpenAI`` 期望的根 URL。"""
    if not base_url:
        return base_url
    url = base_url.rstrip("/")
    if url.endswith(LEGACY_CHAT_COMPLETIONS_SUFFIX):
        url = url[: -len(LEGACY_CHAT_COMPLETIONS_SUFFIX)].rstrip("/")
        logger.info(
            "[LLM工厂] base_url 已剥离遗留 chat completions 后缀 origin=%s normalized=%s",
            base_url, url,
        )
    return url or None
