"""engine 生命周期（core.lifecycle）测试：startup/shutdown 幂等与缓存清理。"""

from foundation.engine.core import lifecycle
from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory
from foundation.engine.provider.adapters.llm.factory import LLMFactory
from foundation.engine.provider.adapters.rerank.factory import RerankStrategyFactory


async def test_startup_and_shutdown_idempotent():
    await lifecycle.startup()
    assert lifecycle.is_started()
    await lifecycle.startup()  # 幂等

    await lifecycle.shutdown()
    assert not lifecycle.is_started()
    await lifecycle.shutdown()  # 幂等


async def test_shutdown_clears_adapter_caches():
    # 工厂缓存为模块级 dict（LLMFactory.clear_cache 静态方法清理同源缓存）
    from foundation.engine.provider.adapters.llm import factory as llm_factory_mod

    llm_factory_mod._cache["k"] = object()
    EmbeddingStrategyFactory._cache["k"] = object()
    RerankStrategyFactory._instances["k"] = object()

    await lifecycle.shutdown()

    assert llm_factory_mod._cache == {}
    assert EmbeddingStrategyFactory._cache == {}
    assert RerankStrategyFactory._instances == {}
