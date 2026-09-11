"""
切块策略工厂 - 根据策略代码获取对应的策略实现
"""

from typing import Any, Dict, Optional, Type, Union

from .base import BaseChunkStrategy


class ChunkStrategyFactory:
    """切块策略工厂类，负责创建和管理切块策略实例"""

    _strategy_registry: Optional[Dict[str, Type[BaseChunkStrategy]]] = None

    @classmethod
    def _ensure_registry(cls) -> None:
        """延迟初始化注册表，避免重型依赖在不必要时加载"""
        if cls._strategy_registry is not None:
            return

        from rag_workbench.engine.chunk.strategies.layered_chunk import LayeredChunk
        from rag_workbench.engine.chunk.strategies.no_chunk import NoChunk
        from rag_workbench.engine.chunk.strategies.parent_child_chunk import ParentChildChunk
        from rag_workbench.engine.chunk.strategies.record_chunk import RecordChunk
        from rag_workbench.engine.chunk.strategies.semantic_chunk import SemanticChunk
        from rag_workbench.engine.chunk.strategies.simple_chunk import SimpleChunk

        cls._strategy_registry = {
            "simple": SimpleChunk,
            "layered": LayeredChunk,
            "no_chunk": NoChunk,
            "semantic": SemanticChunk,
            "parent_child": ParentChildChunk,
            "record": RecordChunk,
        }

    @classmethod
    def create(
        cls,
        strategy_code: str,
        strategy_config: Union[Dict[str, Any], None] = None,
    ) -> BaseChunkStrategy:
        """
        创建策略实例

        Args:
            strategy_code: 策略代码
            strategy_config: 策略配置

        Returns:
            BaseChunkStrategy: 策略实例
        """
        cls._ensure_registry()
        if strategy_code not in cls._strategy_registry:
            raise ValueError(f"未找到切块策略: {strategy_code}")

        strategy_class = cls._strategy_registry[strategy_code]
        if strategy_config is None:
            strategy_config = {}

        return strategy_class(strategy_code, strategy_config)

    @classmethod
    def is_registered(cls, strategy_code: str) -> bool:
        """
        检查策略是否已注册

        Args:
            strategy_code: 策略代码

        Returns:
            bool: 是否已注册
        """
        cls._ensure_registry()
        return strategy_code in cls._strategy_registry
