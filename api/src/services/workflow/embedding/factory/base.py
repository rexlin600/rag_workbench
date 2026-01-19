"""
嵌入策略基类 - 定义所有嵌入策略必须实现的接口
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List

from src.core.logging import setup_logger
from src.utils.tokenizer_utils import count_tokens, truncate_by_tokens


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
        """最大输入长度（token 数量）"""
        return self.model_config.get("max_input_length")

    @property
    def tokenizer_path(self) -> str:
        """Tokenizer 路径（用于准确计算 token 数量）"""
        return self.model_config.get("tokenizer_path")

    def count_tokens(self, text: str) -> int:
        """
        计算文本的 token 数量

        Args:
            text: 待计算的文本

        Returns:
            int: token 数量
        """
        return count_tokens(text, self.tokenizer_path)

    def truncate_by_tokens(self, text: str, max_tokens: int) -> str:
        """
        按 token 数量截断文本

        Args:
            text: 待截断的文本
            max_tokens: 最大 token 数量

        Returns:
            str: 截断后的文本
        """
        return truncate_by_tokens(text, max_tokens, self.tokenizer_path)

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
        # 计算原始 token 数量（用于调试）
        original_token_count = self.count_tokens(text)

        # 1. 校验维度
        if dimension not in self.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {self.dimensions} 中"
            )

        # 2. 校验 token 数量（如果有 max_input_length）
        # 注意：如果文本超过最大长度，静默截断（警告已在 service 层处理）
        if self.max_input_length:
            token_count = original_token_count
            if token_count > self.max_input_length:
                text = self.truncate_by_tokens(text, self.max_input_length)

        # 3. 调用子类实现
        embedding = self._embed_impl(text, dimension)

        # 4. 统一归一化处理（智能检测）
        if not self._is_normalized(embedding):
            embedding = self._l2_normalize(embedding)
            self.logger.debug(f"向量已归一化: {self.provider}/{self.model_name}")

        return embedding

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

    def _is_normalized(self, vector: List[float], tolerance: float = 1e-4) -> bool:
        """
        检测向量是否已归一化

        Args:
            vector: 待检测向量
            tolerance: 容差，默认 1e-4

        Returns:
            bool: True 表示已归一化，False 表示需要归一化
        """
        import numpy as np
        norm = np.linalg.norm(vector)
        # 使用 bool() 确保返回 Python 原生的 bool 类型，而不是 numpy.bool_
        return bool(abs(norm - 1.0) < tolerance)

    def _l2_normalize(self, vector: List[float]) -> List[float]:
        """
        L2 归一化

        Args:
            vector: 待归一化向量

        Returns:
            List[float]: 归一化后的向量
        """
        import numpy as np
        norm = np.linalg.norm(vector)

        # 零向量检测
        if norm < 1e-10:
            self.logger.warning(
                f"检测到零向量（范数={norm:.2e}），可能是异常情况，跳过归一化"
            )
            return vector

        return (np.array(vector) / norm).tolist()
