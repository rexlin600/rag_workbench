"""
向量存储策略工厂（延迟导入优化）
"""
from typing import Any, Dict, Type, Optional

from src.services.workflow.store.strategies.base import BaseVectorStoreStrategy


class VectorStoreStrategyFactory:
    """向量存储策略工厂（使用延迟导入避免启动时加载重型依赖）"""

    _strategies: Optional[Dict[str, Type[BaseVectorStoreStrategy]]] = None

    @classmethod
    def _init_strategies(cls) -> None:
        """
        延迟初始化策略注册表

        只在第一次调用 get_strategy 时才导入策略类，
        避免应用启动时加载 pymilvus 等重型依赖。
        """
        if cls._strategies is not None:
            return

        # 延迟导入：只在需要时才加载策略类
        from src.services.workflow.store.strategies.milvus_standalone import MilvusStandaloneVectorStoreStrategy
        from src.services.workflow.store.strategies.dashvector import DashVectorVectorStoreStrategy

        cls._strategies = {
            "Milvus": MilvusStandaloneVectorStoreStrategy,
            "DashVector": DashVectorVectorStoreStrategy,
        }

    @classmethod
    def get_strategy(
        cls,
        vector_db_name: str,
        provider_config: Dict[str, Any]
    ) -> BaseVectorStoreStrategy:
        """
        根据向量数据库名称获取对应的策略实例

        Args:
            vector_db_name: 向量数据库标识名 (如 "Milvus", "Chroma", "DashVector")
            provider_config: 配置参数字典

        Returns:
            向量存储策略实例

        Raises:
            ValueError: 不支持的向量数据库类型
        """
        # 延迟初始化策略注册表
        cls._init_strategies()

        # 支持大小写不敏感的匹配
        strategy_class = None
        for key, value in cls._strategies.items():
            if key.lower() == vector_db_name.lower():
                strategy_class = value
                break

        if not strategy_class:
            supported = ", ".join(cls._strategies.keys())
            raise ValueError(
                f"不支持的向量数据库: {vector_db_name}. 支持的类型: {supported}"
            )

        return strategy_class(provider_config)
