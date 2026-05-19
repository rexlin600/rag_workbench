"""
切块策略工厂 - 根据策略代码获取对应的策略实现
"""

from typing import Any, Dict, Type, Union

from src.services.pipeline.engine.chunks.strategies.layered_chunk import LayeredChunk
from src.services.pipeline.engine.chunks.strategies.no_chunk import NoChunk
from src.services.pipeline.engine.chunks.strategies.semantic_chunk import SemanticChunk
from src.services.pipeline.engine.chunks.strategies.simple_chunk import SimpleChunk

from .base import BaseChunkStrategy


class ChunkStrategyFactory:
    """切块策略工厂类，负责创建 and 管理切块策略实例"""

    # 策略注册表：strategy_code -> StrategyClass
    _strategy_registry: Dict[str, Type[BaseChunkStrategy]] = None

    @classmethod
    def _ensure_registry(cls):
        """延迟初始化注册表，避免重型依赖在不必要时加载"""
        if cls._strategy_registry is not None:
            return

        from src.services.pipeline.engine.chunks.strategies.layered_chunk import LayeredChunk
        from src.services.pipeline.engine.chunks.strategies.no_chunk import NoChunk
        from src.services.pipeline.engine.chunks.strategies.semantic_chunk import SemanticChunk
        from src.services.pipeline.engine.chunks.strategies.simple_chunk import SimpleChunk

        cls._strategy_registry = {
            "simple": SimpleChunk,
            "layered": LayeredChunk,
            "no_chunk": NoChunk,
            "semantic": SemanticChunk,
        }

    @classmethod
    def create(
        cls,
        strategy_code: str,
        strategy_config: Union[Dict[str, Any], None] = None,
    ) -> BaseChunkStrategy:
        """
        创建策略实例
        """
        cls._ensure_registry()
        if strategy_code not in cls._strategy_registry:
            raise ValueError(f"未找到切块策略: {strategy_code}")

        strategy_class = cls._strategy_registry[strategy_code]
        # ... (rest of the method unchanged)
        # 如果未提供配置，使用空字典
        if strategy_config is None:
            strategy_config = {}

        return strategy_class(strategy_code, strategy_config)

    @classmethod
    def is_registered(cls, strategy_code: str) -> bool:
        """
        检查策略是否已注册
        """
        cls._ensure_registry()
        return strategy_code in cls._strategy_registry
