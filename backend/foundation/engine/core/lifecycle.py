"""engine 生命周期（lifecycle）：能力层的初始化 / 关闭钩子。

Wave1-B 的 ``AppContainer``（foundation.infra.container）接管进程装配后，
由容器在 lifespan 中调用 :func:`startup` / :func:`shutdown`；在此之前
server/ingest 等入口也可直接调用。职责边界：

- startup：预热低成本的进程级单例（能力注册表、内置目录），不建立任何
  网络连接（模型适配器仍按需惰性创建）。
- shutdown：清理各适配器工厂的实例缓存（持有底层 SDK 连接池 / httpx 客户端），
  保证进程退出不悬挂连接。查询嵌入隔离线程池由自身 atexit 兜底，不在此重复。
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_started = False


async def startup() -> None:
    """预热 engine 能力层（幂等，可重复调用）。"""
    global _started
    from foundation.engine.core.catalog import get_engine_catalog_reader
    from foundation.engine.core.registry import get_capability_registry

    get_capability_registry()
    # 内置 JSON 目录是纯本地文件读取，预热一次避免首个请求承担 IO
    try:
        get_engine_catalog_reader().invalidate()
    except Exception as exc:  # 目录预热失败不阻断启动（调用期会再降级重试）
        logger.warning("[engine生命周期] 目录预热失败（调用期将重试）：%s", exc)
    _started = True
    logger.info("[engine生命周期] startup 完成（能力注册表/内置目录已预热）")


async def shutdown() -> None:
    """清理适配器工厂缓存（幂等）。"""
    from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory
    from foundation.engine.provider.adapters.llm.factory import LLMFactory
    from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory

    LLMFactory.clear_cache()
    EmbeddingStrategyFactory.clear_cache()
    RerankStrategyFactory._instances.clear()
    global _started
    _started = False
    logger.info("[engine生命周期] shutdown 完成（适配器缓存已清理）")


def is_started() -> bool:
    return _started
