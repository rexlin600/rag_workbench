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
            # 从环境变量获取 API Key（按优先级顺序）
            api_key = (
                os.getenv("DASHSCOPE_API_KEY") 
                or os.getenv("ALIBABA_CLOUD_API_KEY")
            )
            if api_key:
                # 去除首尾空格
                api_key = api_key.strip()
                if api_key:
                    dashscope.api_key = api_key
                    self.client = dashscope
                    self.logger.info(
                        f"已设置 Alibaba Cloud API Key（长度: {len(api_key)}，前4位: {api_key[:4]}...）"
                    )
                else:
                    self.logger.warning("API Key 为空字符串")
            else:
                self.logger.warning(
                    "未设置 API Key 环境变量。请设置以下任一环境变量：\n"
                    "  - DASHSCOPE_API_KEY（推荐，用于文本嵌入服务）\n"
                    "  - ALIBABA_CLOUD_API_KEY"
                )
        except ImportError:
            self.logger.error("未安装 dashscope 库，无法使用 Alibaba Cloud 嵌入策略")
            raise RuntimeError("请安装 dashscope 库: pip install dashscope")

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        """
        使用 Alibaba Cloud API 生成向量嵌入

        Args:
            text: 待嵌入的文本
            dimension: 向量维度（text-embedding-v2 会根据模型配置自动返回对应维度）

        Returns:
            List[float]: 向量嵌入
        """
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置以下任一环境变量：\n"
                "  - DASHSCOPE_API_KEY（推荐，用于文本嵌入服务）\n"
                "  - ALIBABA_CLOUD_API_KEY"
            )

        from dashscope import TextEmbedding

        # 调用 Alibaba Cloud Text Embedding API
        # text-embedding-v2 模型不需要指定 dimension 参数，API 会自动返回对应维度
        result = TextEmbedding.call(
            model=self.model_name,
            input=text,
            text_type="document",
        )

        if result.status_code == 200:
            embedding = result.output["embeddings"][0]["embedding"]
            # 验证实际维度
            actual_dimension = len(embedding)
            if actual_dimension != dimension:
                self.logger.warning(
                    f"实际返回的向量维度 {actual_dimension} 与预期 {dimension} 不匹配"
                )
            return embedding
        else:
            error_msg = f"Alibaba Cloud API 调用失败: {result.message}"
            if result.status_code == 401:
                error_msg += (
                    "\n提示：API Key 可能无效或已过期。请检查：\n"
                    "  1. API Key 是否正确设置（环境变量：DASHSCOPE_API_KEY 或 ALIBABA_CLOUD_API_KEY）\n"
                    "  2. API Key 是否有效（可在阿里云控制台查看）\n"
                    "  3. 是否在正确的环境中运行（检查环境变量是否已加载）"
                )
            self.logger.error(error_msg)
            raise ValueError(error_msg)

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        """
        批量生成向量嵌入

        DashScope API 限制每批最多 10 个文本，需要分批处理

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度（text-embedding-v2 会根据模型配置自动返回对应维度）

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置以下任一环境变量：\n"
                "  - DASHSCOPE_API_KEY（推荐，用于文本嵌入服务）\n"
                "  - ALIBABA_CLOUD_API_KEY"
            )

        from dashscope import TextEmbedding
        
        batch_size = 10  # DashScope API 限制每批最多 10 个文本
        all_embeddings = []
        
        # 分批处理
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            
            # text-embedding-v2 不需要指定 dimension 参数，会根据模型配置自动返回
            response = TextEmbedding.call(
                model=self.model_name,
                input=batch,
                text_type="document",
            )

            if response.status_code == 200:
                batch_embeddings = [
                    item["embedding"] for item in response.output["embeddings"]
                ]
                
                # 验证实际维度
                if batch_embeddings:
                    actual_dimension = len(batch_embeddings[0])
                    if actual_dimension != dimension:
                        self.logger.warning(
                            f"批次 {i // batch_size + 1}: 实际维度 {actual_dimension} 与预期 {dimension} 不匹配"
                        )
                
                all_embeddings.extend(batch_embeddings)
            else:
                error_msg = f"Alibaba Cloud API 批量调用失败（批次 {i // batch_size + 1}）: {response.message}"
                if response.status_code == 401:
                    error_msg += (
                        "\n提示：API Key 可能无效或已过期。请检查：\n"
                        "  1. API Key 是否正确设置（环境变量：DASHSCOPE_API_KEY 或 ALIBABA_CLOUD_API_KEY）\n"
                        "  2. API Key 是否有效（可在阿里云控制台查看）\n"
                        "  3. 是否在正确的环境中运行（检查环境变量是否已加载）"
                    )
                self.logger.error(error_msg)
                raise ValueError(error_msg)
        
        return all_embeddings
