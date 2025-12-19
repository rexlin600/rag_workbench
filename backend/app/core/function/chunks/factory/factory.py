"""
切块策略工厂 - 根据策略代码获取对应的策略实现
"""

from typing import Dict, Any, Optional, Type, List, Union
from .base import BaseChunkStrategy
from app.core.function.chunks.strategies.smart_chunk import SmartChunk
from app.core.function.chunks.strategies.simple_chunk import SimpleChunk
from app.core.function.chunks.strategies.by_page_chunk import ByPageChunk
from app.core.function.chunks.strategies.by_hierarchy_chunk import ByHierarchyChunk
from app.core.function.chunks.strategies.no_chunk import NoChunk
from app.core.function.chunks.strategies.token_chunk import TokenChunk
from app.core.function.chunks.strategies.semantic_chunk import SemanticChunk


class ChunkStrategyFactory:
    """切块策略工厂类，负责创建和管理切块策略实例"""

    # 策略注册表：strategy_code -> StrategyClass
    # 注意：策略代码必须与数据库中的 strategy_code 保持一致
    _strategy_registry: Dict[str, Type[BaseChunkStrategy]] = {
        "smart": SmartChunk,
        "simple": SimpleChunk,
        "by_page": ByPageChunk,
        "by_hierarchy": ByHierarchyChunk,
        "no_chunk": NoChunk,
        "token": TokenChunk,
        "semantic": SemanticChunk,
    }

    @classmethod
    def register(
        cls, strategy_code: str, strategy_class: Type[BaseChunkStrategy]
    ) -> None:
        """
        注册策略类

        Args:
            strategy_code: 策略代码
            strategy_class: 策略类
        """
        cls._strategy_registry[strategy_code] = strategy_class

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
    def get_strategy_class(
        cls, strategy_code: str
    ) -> Optional[Type[BaseChunkStrategy]]:
        """
        获取策略类（不创建实例）

        Args:
            strategy_code: 策略代码

        Returns:
            Optional[Type[BaseChunkStrategy]]: 策略类，如果不存在则返回None
        """
        return cls._strategy_registry.get(strategy_code)

    @classmethod
    def list_strategies(cls) -> List[str]:
        """
        列出所有已注册的策略代码

        Returns:
            List[str]: 策略代码列表
        """
        return list(cls._strategy_registry.keys())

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
