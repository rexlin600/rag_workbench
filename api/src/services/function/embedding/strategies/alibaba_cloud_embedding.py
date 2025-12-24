"""
Alibaba Cloud 嵌入策略实现
支持 text-embedding-v2 模型
"""

from typing import List
import os
from ..factory.base import BaseEmbeddingStrategy


class AlibabaCloudEmbeddingStrategy(BaseEmbeddingStrategy):
    """Alibaba Cloud 嵌入模型策略实现"""

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.client = None
        
        # 尝试导入 dashscope 库（阿里云通义千问 SDK）
        try:
            import dashscope
            self.dashscope = dashscope
            # 从环境变量获取 API Key
            api_key = os.getenv("DASHSCOPE_API_KEY") or os.getenv("ALIBABA_CLOUD_API_KEY")
            if api_key:
                dashscope.api_key = api_key
                self.client = dashscope
            else:
                self.logger.warning("未设置 DASHSCOPE_API_KEY 或 ALIBABA_CLOUD_API_KEY 环境变量")
        except ImportError:
            self.logger.error("未安装 dashscope 库，无法使用 Alibaba Cloud 嵌入策略")
            raise RuntimeError("请安装 dashscope 库: pip install dashscope")

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        """
        使用 Alibaba Cloud API 生成向量嵌入

        Args:
            text: 待嵌入的文本
            dimension: 向量维度

        Returns:
            List[float]: 向量嵌入
        """
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置 DASHSCOPE_API_KEY 或 ALIBABA_CLOUD_API_KEY 环境变量"
            )

        try:
            from dashscope import TextEmbedding
            
            # 调用 Alibaba Cloud Text Embedding API
            # text-embedding-v2 模型
            response = TextEmbedding.call(
                model=self.model_name,  # 例如: text-embedding-v2
                input=text,
                text_type="document",  # 文档类型
            )

            if response.status_code == 200:
                # 获取嵌入向量
                embedding = response.output["embeddings"][0]["embedding"]
                
                # 校验维度
                actual_dimension = len(embedding)
                if dimension != actual_dimension:
                    self.logger.warning(
                        f"请求的维度 {dimension} 与模型实际维度 {actual_dimension} 不匹配，"
                        f"返回实际维度 {actual_dimension}"
                    )
                
                return embedding
            else:
                error_msg = f"Alibaba Cloud API 调用失败: {response.message}"
                self.logger.error(error_msg)
                raise RuntimeError(error_msg)
        except Exception as e:
            self.logger.error(f"Alibaba Cloud 嵌入失败: {str(e)}")
            raise

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        """
        批量生成向量嵌入（重写以提供更高效的批量处理）

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置 DASHSCOPE_API_KEY 或 ALIBABA_CLOUD_API_KEY 环境变量"
            )

        try:
            from dashscope import TextEmbedding
            
            # 批量调用 API（Alibaba Cloud 支持批量输入）
            response = TextEmbedding.call(
                model=self.model_name,
                input=texts,  # 批量输入
                text_type="document",
            )

            if response.status_code == 200:
                # 获取所有嵌入向量
                embeddings = [item["embedding"] for item in response.output["embeddings"]]
                
                # 校验维度
                for i, embedding in enumerate(embeddings):
                    actual_dimension = len(embedding)
                    if dimension != actual_dimension:
                        self.logger.warning(
                            f"文本 {i+1} 的维度 {actual_dimension} 与请求维度 {dimension} 不匹配"
                        )
                
                return embeddings
            else:
                error_msg = f"Alibaba Cloud API 批量调用失败: {response.message}"
                self.logger.error(error_msg)
                raise RuntimeError(error_msg)
        except Exception as e:
            self.logger.error(f"Alibaba Cloud 批量嵌入失败: {str(e)}")
            raise
