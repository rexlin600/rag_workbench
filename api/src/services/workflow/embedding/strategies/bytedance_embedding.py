"""
ByteDance (字节跳动/豆包) 嵌入策略实现
支持 doubao-embedding-vision 等多模态嵌入模型
使用火山引擎 Ark SDK (volcengine-python-sdk[ark])
"""

import os
import time
from typing import List

from ..factory.base import BaseEmbeddingStrategy


class ByteDanceEmbeddingStrategy(BaseEmbeddingStrategy):
    """ByteDance 豆包嵌入模型策略实现（使用 Ark SDK）"""

    # 火山引擎 ARK API 端点
    ARK_API_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.client = None
        self.ark_sdk = None

        # 从环境变量获取 API Key
        api_key = os.getenv("VOLCENGINE_API_KEY") or os.getenv("BYTEDANCE_API_KEY")

        if not api_key:
            self.logger.warning(
                "未设置火山引擎 API Key 环境变量。请设置环境变量：\n"
                "  - VOLCENGINE_API_KEY（推荐）\n"
                "  - BYTEDANCE_API_KEY（备用）\n"
                "  获取方式：https://console.volcengine.com/ark/api_key"
            )
        else:
            self.api_key = api_key.strip()

        # 验证必要配置
        if not self.api_key:
            raise RuntimeError(
                "ByteDance 嵌入策略需要 API Key。请设置环境变量 VOLCENGINE_API_KEY。"
            )

        # 初始化 Ark SDK 客户端
        self._initialize_client()

        self.logger.info(f"火山引擎配置: model={self.model_name}")

    def _initialize_client(self):
        """初始化火山引擎 Ark SDK 客户端"""
        try:
            from volcenginesdkarkruntime import Ark
        except ImportError as e:
            raise RuntimeError(
                "未安装 volcengine-python-sdk[ark]，无法使用 ByteDance 嵌入策略。\n"
                f"请运行: cd api && uv sync\n"
                f"错误详情: {str(e)}"
            )

        try:
            import httpx
            # 禁用代理
            self.client = Ark(
                api_key=self.api_key,
                http_client=httpx.Client(proxy=None),
                timeout=1800,           # 服务响应超时时间（秒）
                max_retries=2,          # 重试次数
                base_url="https://ark.cn-beijing.volces.com/api/v3",
                region="cn-beijing"
            )
            self.logger.info("火山引擎 Ark SDK 客户端初始化成功")
        except Exception as e:
            self.logger.error(f"初始化火山引擎 Ark SDK 客户端失败: {str(e)}")
            raise RuntimeError(f"初始化火山引擎 Ark SDK 客户端失败: {str(e)}")

    def _supports_dimensions_param(self) -> bool:
        """
        检查当前模型是否支持 dimensions 参数

        根据官方文档：
        - doubao-embedding-vision-250615 及以后版本支持 dimensions 参数
        - 用于指定稠密向量的输出维度

        Returns:
            bool: 是否支持 dimensions 参数
        """
        # 支持 dimensions 参数的模型版本
        supported_models = [
            "doubao-embedding-vision-250615",
            # 未来版本也支持，可以用前缀匹配
        ]

        # 检查是否是支持 dimensions 的模型
        for model in supported_models:
            if self.model_name == model or self.model_name.startswith(model.split("-250615")[0] + "-"):
                return True

        # 检查模型名称是否包含更新版本的标识
        # 例如：doubao-embedding-vision-250615, doubao-embedding-vision-250xxx (更高版本)
        if "vision-2506" in self.model_name or "vision-25" in self.model_name:
            return True

        return False

    def _call_embedding_api(self, texts: List[str], dimension: int) -> List[List[float]]:
        """
        使用 Ark SDK 调用火山引擎多模态嵌入 API

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度（用于校验，部分模型支持在请求中传递）

        Returns:
            向量嵌入列表
        """
        try:
            # 火山引擎多模态嵌入 API 使用 multimodal_embeddings 接口
            # 输入格式需要指定 type 和具体内容
            input_data = [{"type": "text", "text": text} for text in texts]

            # 构建请求参数
            request_params = {
                "model": self.model_name,
                "encoding_format": "float",
                "input": input_data,
                "sparse_embedding": {"type": "disabled"}  # 稀疏向量，默认值为 "disabled"
            }

            # 根据官方文档，doubao-embedding-vision-250615 及以后版本支持 dimensions 参数
            # 用于指定稠密向量的输出维度
            if self._supports_dimensions_param():
                request_params["dimensions"] = dimension
                self.logger.info(f"使用 dimensions 参数: {dimension}")

            response = self.client.multimodal_embeddings.create(**request_params)

            # 解析响应
            # 注意：火山引擎 multimodal_embeddings API 只支持单个文本处理
            # 即使传递多个文本，也只会返回一个嵌入结果
            if not hasattr(response, 'data') or not response.data:
                raise RuntimeError(f"API 响应格式错误: {response}")

            data = response.data

            # 检查 data 的类型并提取 embedding
            if hasattr(data, 'embedding'):
                # 单个 MultimodalEmbedding 对象
                embedding = data.embedding
                if hasattr(embedding, '__iter__'):
                    embedding = list(embedding)
                return [embedding]
            else:
                raise RuntimeError(f"响应数据格式错误: {data}")

        except Exception as e:
            self.logger.error(f"火山引擎 Ark SDK 调用失败: {str(e)}")
            raise RuntimeError(f"火山引擎 Ark SDK 调用失败: {str(e)}")

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        """
        使用 ByteDance 模型生成向量嵌入（单个文本）

        Args:
            text: 待嵌入的文本
            dimension: 向量维度

        Returns:
            List[float]: 向量嵌入
        """
        try:
            embeddings = self._call_embedding_api([text], dimension)
            if not embeddings:
                raise RuntimeError("API 返回空嵌入结果")

            embedding = embeddings[0]

            # 校验维度
            actual_dimension = len(embedding)
            if dimension != actual_dimension:
                self.logger.warning(
                    f"请求的维度 {dimension} 与模型实际维度 {actual_dimension} 不匹配，"
                    f"返回实际维度 {actual_dimension}"
                )

            return embedding

        except Exception as e:
            self.logger.error(f"ByteDance 嵌入失败: {str(e)}")
            raise

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        """
        批量生成向量嵌入

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not texts:
            return []

        try:
            self.logger.info(
                f"开始批量嵌入: 文本总数={len(texts)}, 模型={self.model_name}, "
                f"维度={dimension}"
            )

            # 火山引擎 multimodal_embeddings API 只支持单个文本处理
            # 需要逐个调用 API
            all_embeddings = []

            for i, text in enumerate(texts):
                try:
                    start_time = time.time()
                    embedding = self._embed_impl(text, dimension)
                    all_embeddings.append(embedding)
                    duration = round(time.time() - start_time, 2)

                    # 每 10 个或最后一个打印日志
                    if (i + 1) % 10 == 0 or i == len(texts) - 1:
                        self.logger.info(
                            f"进度: {i + 1}/{len(texts)}, 耗时={duration}秒"
                        )
                except Exception as e:
                    self.logger.error(f"嵌入第 {i+1} 个文本失败: {str(e)}")
                    raise

            self.logger.info(
                f"批量嵌入完成: 总文本数={len(texts)}, 成功嵌入数={len(all_embeddings)}"
            )

            return all_embeddings

        except Exception as e:
            self.logger.error(f"ByteDance 批量嵌入失败: {str(e)}")
            raise
