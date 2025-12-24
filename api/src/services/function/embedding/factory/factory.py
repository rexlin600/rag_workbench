"""
嵌入策略工厂 - 根据提供商和模型名称获取对应的策略实现
"""

from typing import Dict, Any, Optional, Type, List
from .base import BaseEmbeddingStrategy

# 延迟导入策略类，避免循环依赖
_strategy_classes: Dict[str, Type[BaseEmbeddingStrategy]] = {}


def _init_strategy_registry():
    """初始化策略注册表（延迟加载）"""
    if _strategy_classes:
        return

    # 导入所有策略类
    try:
        from ..strategies.huggingface_embedding import HuggingFaceEmbeddingStrategy
        from ..strategies.alibaba_cloud_embedding import AlibabaCloudEmbeddingStrategy
        from ..strategies.bge_embedding import BGEEmbeddingStrategy

        # 注册策略：provider -> StrategyClass
        # 注意：这里使用 provider 作为键，同一 provider 可能有多个模型
        # 实际使用时，工厂会根据 provider 选择策略，模型名称在策略实例中处理
        _strategy_classes["huggingface"] = HuggingFaceEmbeddingStrategy
        _strategy_classes["alibaba_cloud"] = AlibabaCloudEmbeddingStrategy
        # 支持别名
        _strategy_classes["alibaba"] = AlibabaCloudEmbeddingStrategy
        # BGE 提供商
        _strategy_classes["bge"] = BGEEmbeddingStrategy
        _strategy_classes["baai"] = BGEEmbeddingStrategy  # BAAI 是 BGE 的发布机构
    except ImportError as e:
        # 如果导入失败，记录错误
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"导入嵌入策略失败: {str(e)}")
        raise


class EmbeddingStrategyFactory:
    """嵌入策略工厂类，负责创建和管理嵌入策略实例"""

    @classmethod
    def create(
        cls, provider: str, model_name: str, model_config: Dict[str, Any]
    ) -> BaseEmbeddingStrategy:
        """
        创建嵌入策略实例

        Args:
            provider: 供应商标识
            model_name: 模型名称
            model_config: 模型配置（包含 dimensions, is_local 等信息）

        Returns:
            BaseEmbeddingStrategy: 嵌入策略实例

        Raises:
            ValueError: 如果提供商不存在或不支持
        """
        # 初始化注册表
        _init_strategy_registry()

        # 根据 provider 查找策略类
        strategy_class = _strategy_classes.get(provider.lower())
        if strategy_class is None:
            raise ValueError(
                f"未找到嵌入策略: {provider}，支持的提供商: {list(_strategy_classes.keys())}"
            )

        return strategy_class(provider, model_name, model_config)

    @classmethod
    def get_strategy_class(
        cls, provider: str
    ) -> Optional[Type[BaseEmbeddingStrategy]]:
        """
        获取策略类（不创建实例）

        Args:
            provider: 供应商标识

        Returns:
            Optional[Type[BaseEmbeddingStrategy]]: 策略类，如果不存在则返回None
        """
        _init_strategy_registry()
        return _strategy_classes.get(provider.lower())

    @classmethod
    def list_providers(cls) -> List[str]:
        """
        列出所有已注册的提供商

        Returns:
            List[str]: 提供商列表
        """
        _init_strategy_registry()
        return list(_strategy_classes.keys())

    @classmethod
    def is_registered(cls, provider: str) -> bool:
        """
        检查提供商是否已注册

        Args:
            provider: 供应商标识

        Returns:
            bool: 是否已注册
        """
        _init_strategy_registry()
        return provider.lower() in _strategy_classes

    @classmethod
    def register(
        cls, provider: str, strategy_class: Type[BaseEmbeddingStrategy]
    ) -> None:
        """
        注册策略类

        Args:
            provider: 供应商标识
            strategy_class: 策略类
        """
        _init_strategy_registry()
        _strategy_classes[provider.lower()] = strategy_class
