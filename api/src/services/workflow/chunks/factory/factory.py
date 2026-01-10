"""
切块策略工厂 - 根据策略代码获取对应的策略实现
"""

from typing import Any, Dict, Type, Union

from src.services.workflow.chunks.strategies.layered_chunk import LayeredChunk
from src.services.workflow.chunks.strategies.no_chunk import NoChunk
from src.services.workflow.chunks.strategies.semantic_chunk import SemanticChunk
from src.services.workflow.chunks.strategies.simple_chunk import SimpleChunk

from .base import BaseChunkStrategy


class ChunkStrategyFactory:
    """切块策略工厂类，负责创建和管理切块策略实例"""

    # 策略注册表：strategy_code -> StrategyClass
    # 注意：策略代码必须与数据库中的 strategy_code 保持一致
    _strategy_registry: Dict[str, Type[BaseChunkStrategy]] = {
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

        Args:
            strategy_code: 策略代码
            strategy_config: 策略配置（字典，可选）

        Returns:
            BaseChunkStrategy: 策略实例

        Raises:
            ValueError: 如果策略代码不存在
        """
        if strategy_code not in cls._strategy_registry:
            raise ValueError(f"未找到切块策略: {strategy_code}")

        strategy_class = cls._strategy_registry[strategy_code]

        # 如果未提供配置，使用空字典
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
        return strategy_code in cls._strategy_registry
