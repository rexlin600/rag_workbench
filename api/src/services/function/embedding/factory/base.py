"""
嵌入策略基类 - 定义所有嵌入策略必须实现的接口
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any
from src.core.logger import setup_logger


class BaseEmbeddingStrategy(ABC):
    """嵌入策略基类，所有嵌入策略实现必须继承此类"""

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        """
        初始化嵌入策略

        Args:
            provider: 供应商标识
            model_name: 模型名称
            model_config: 模型配置（字典，包含 dimensions, is_local 等信息）
        """
        self.provider = provider
        self.model_name = model_name
        self.model_config = model_config
        self.logger = setup_logger(self.__class__.__name__)

    @property
    def dimensions(self) -> List[int]:
        """支持的维度列表"""
        return self.model_config.get("dimensions", [])

    @property
    def is_local(self) -> bool:
        """是否本地模型"""
        return self.model_config.get("is_local", False)

    @property
    def max_input_length(self) -> int:
        """最大输入长度"""
        return self.model_config.get("max_input_length")

    def embed(self, text: str, dimension: int) -> List[float]:
        """
        生成文本的向量嵌入

        此方法封装了参数校验等通用逻辑，子类应实现 _embed_impl 方法

        Args:
            text: 待嵌入的文本
            dimension: 向量维度

        Returns:
            List[float]: 向量嵌入（浮点数列表）
        """
        # 1. 校验维度
        if dimension not in self.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {self.dimensions} 中"
            )

        # 2. 校验文本长度（如果有 max_input_length）
        if self.max_input_length and len(text) > self.max_input_length:
            self.logger.warning(
                f"文本长度 {len(text)} 超过最大输入长度 {self.max_input_length}，将进行截断"
            )
            text = text[: self.max_input_length]

        # 3. 调用子类实现
        return self._embed_impl(text, dimension)

    @abstractmethod
    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        """
        生成向量嵌入的具体实现（子类必须实现）

        Args:
            text: 待嵌入的文本
            dimension: 向量维度

        Returns:
            List[float]: 向量嵌入（浮点数列表）
        """
        pass

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        """
        批量生成向量嵌入（默认实现：逐个调用 embed）

        子类可以重写此方法以提供更高效的批量处理

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        return [self.embed(text, dimension) for text in texts]
