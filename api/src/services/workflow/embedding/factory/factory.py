"""
嵌入策略工厂 - 根据提供商和模型名称获取对应的策略实现（延迟导入优化）
"""

from typing import Any, Dict, Type, Optional

from .base import BaseEmbeddingStrategy


class EmbeddingStrategyFactory:
    """嵌入策略工厂类，负责创建和管理嵌入策略实例（使用延迟导入避免启动时加载重型依赖）"""

    _strategy_classes: Optional[Dict[str, Type[BaseEmbeddingStrategy]]] = None

    @classmethod
    def _init_strategy_registry(cls) -> None:
        """
        延迟初始化策略注册表

        只在第一次调用 create 时才导入策略类，
        避免应用启动时加载 torch、transformers 等重型依赖。
        """
        if cls._strategy_classes is not None:
            return

        # 延迟导入：只在需要时才加载策略类
        try:
            from ..strategies.alibaba_cloud_embedding import AlibabaCloudEmbeddingStrategy
            from ..strategies.huggingface_embedding import HuggingFaceEmbeddingStrategy
            from ..strategies.zhipuai_embedding import ZhipuAIEmbeddingStrategy

            # 注册策略：provider -> StrategyClass
            # 注意：这里使用 provider 作为键，同一 provider 可能有多个模型
            # 实际使用时，工厂会根据 provider 选择策略，模型名称在策略实例中处理
            cls._strategy_classes = {
                "huggingface": HuggingFaceEmbeddingStrategy,
                "alibaba_cloud": AlibabaCloudEmbeddingStrategy,
                "zhipuai": ZhipuAIEmbeddingStrategy,
                # 支持别名
                "alibaba": AlibabaCloudEmbeddingStrategy,
                "bigmodel": ZhipuAIEmbeddingStrategy,
                "zhipu_ai": ZhipuAIEmbeddingStrategy,
                "z.ai": ZhipuAIEmbeddingStrategy,
            }
        except ImportError as e:
            # 如果导入失败，记录错误
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"导入嵌入策略失败: {str(e)}")
            raise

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
        # 延迟初始化注册表
        cls._init_strategy_registry()

        # 根据 provider 查找策略类
        strategy_class = cls._strategy_classes.get(provider.lower())
        if strategy_class is None:
            raise ValueError(
                f"未找到嵌入策略: {provider}，支持的提供商: {list(cls._strategy_classes.keys())}"
            )

        return strategy_class(provider, model_name, model_config)

    @classmethod
    def is_registered(cls, provider: str) -> bool:
        """
        检查提供商是否已注册

        Args:
            provider: 供应商标识

        Returns:
            bool: 是否已注册
        """
        cls._init_strategy_registry()
        return provider.lower() in cls._strategy_classes
