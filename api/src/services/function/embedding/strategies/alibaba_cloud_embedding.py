"""
Alibaba Cloud 嵌入策略实现
支持 text-embedding-v2 模型
"""

from typing import List
import os
import time
import ssl
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib3.exceptions import SSLError as URLLib3SSLError
from requests.exceptions import (
    SSLError,
    ConnectionError,
    Timeout,
    RequestException,
)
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
        
        # 重试配置
        self.max_retries = 3
        self.retry_delay = 1  # 初始延迟（秒）
        self.retry_backoff = 2  # 指数退避倍数
        
        # 批量处理配置
        self.api_batch_size = 10  # DashScope API 限制每批最多 10 个文本
        self.concurrent_threads = 5  # 并发线程数

    def _is_retryable_error(self, error: Exception) -> bool:
        """
        判断错误是否可重试
        
        Args:
            error: 异常对象
            
        Returns:
            bool: 如果错误可重试则返回 True
        """
        error_str = str(error)
        error_type = type(error).__name__
        
        # SSL 相关错误
        if isinstance(error, (ssl.SSLError, SSLError, URLLib3SSLError)):
            return True
        if "SSL" in error_type or "SSLError" in error_str:
            return True
        if "EOF occurred in violation of protocol" in error_str:
            return True
        
        # 连接相关错误
        if isinstance(error, ConnectionError):
            return True
        if "Connection" in error_type or "ConnectionError" in error_str:
            return True
        if "HTTPSConnectionPool" in error_str and "Max retries exceeded" in error_str:
            return True
        
        # 超时错误
        if isinstance(error, Timeout):
            return True
        if "Timeout" in error_type or "timeout" in error_str.lower():
            return True
        
        # 其他网络请求错误（临时性错误）
        if isinstance(error, RequestException):
            # 非 4xx 错误（除了认证错误）可以重试
            return True
        
        return False

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        """
        使用 Alibaba Cloud API 生成向量嵌入（带重试机制）

        Args:
            text: 待嵌入的文本
            dimension: 向量维度（会传递给 API，支持的模型如 text-embedding-v4 会使用该维度）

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

        last_error = None
        delay = self.retry_delay
        
        # 重试循环
        for attempt in range(self.max_retries + 1):
            try:
                # 调用 Alibaba Cloud Text Embedding API
                # 支持通过 dimension 参数指定向量维度（适用于 text-embedding-v4 等模型）
                # 如果模型不支持 dimension 参数，API 会返回默认维度
                result = TextEmbedding.call(
                    model=self.model_name,
                    input=text,
                    text_type="document",
                    dimension=dimension,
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
                    error_msg = f"Alibaba Cloud API 调用失败（状态码 {result.status_code}）: {result.message}"
                    if result.status_code == 401:
                        error_msg += (
                            "\n提示：API Key 可能无效或已过期。请检查：\n"
                            "  1. API Key 是否正确设置（环境变量：DASHSCOPE_API_KEY 或 ALIBABA_CLOUD_API_KEY）\n"
                            "  2. API Key 是否有效（可在阿里云控制台查看）\n"
                            "  3. 是否在正确的环境中运行（检查环境变量是否已加载）"
                        )
                        # 401 认证错误不应该重试
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)
                    
                    # 判断状态码是否可重试（5xx 和部分 4xx 可以重试）
                    is_retryable_status = result.status_code >= 500 or result.status_code == 429
                    if is_retryable_status and attempt < self.max_retries:
                        # 429 限流错误使用更长的退避时间
                        if result.status_code == 429:
                            delay = max(delay, 5)  # 限流时至少等待 5 秒
                        self.logger.warning(
                            f"API 调用失败（状态码 {result.status_code}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）"
                        )
                        time.sleep(delay)
                        delay *= self.retry_backoff
                        continue
                    else:
                        # 不可重试的状态码或已达到最大重试次数
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)
                        
            except Exception as e:
                last_error = e
                # 判断是否可重试
                if self._is_retryable_error(e) and attempt < self.max_retries:
                    self.logger.warning(
                        f"网络错误（{type(e).__name__}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）: {str(e)}"
                    )
                    time.sleep(delay)
                    delay *= self.retry_backoff
                    continue
                else:
                    # 不可重试的错误或已达到最大重试次数
                    if attempt < self.max_retries:
                        # 不可重试的错误直接抛出
                        raise
                    else:
                        # 达到最大重试次数
                        self.logger.error(f"达到最大重试次数，嵌入失败: {str(e)}")
                        raise ValueError(f"生成向量嵌入失败（已重试 {self.max_retries} 次）: {str(e)}")
        
        # 理论上不会到达这里，但为了代码完整性
        if last_error:
            raise ValueError(f"生成向量嵌入失败: {str(last_error)}")
        else:
            raise ValueError("生成向量嵌入失败：未知错误")

    def _process_single_batch(
        self, batch: List[str], batch_index: int, dimension: int
    ) -> List[List[float]]:
        """
        处理单个批次（带重试机制）
        
        Args:
            batch: 单个批次的文本列表
            batch_index: 批次索引（从 0 开始）
            dimension: 向量维度
            
        Returns:
            List[List[float]]: 该批次的向量嵌入列表
        """
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置以下任一环境变量：\n"
                "  - DASHSCOPE_API_KEY（推荐，用于文本嵌入服务）\n"
                "  - ALIBABA_CLOUD_API_KEY"
            )

        from dashscope import TextEmbedding
        
        batch_num = batch_index + 1
        delay = self.retry_delay
        
        # 对每个批次进行重试
        for attempt in range(self.max_retries + 1):
            try:
                batch_start_time = time.time()
                
                # 支持通过 dimension 参数指定向量维度（适用于 text-embedding-v4 等模型）
                # 如果模型不支持 dimension 参数，API 会返回默认维度
                response = TextEmbedding.call(
                    model=self.model_name,
                    input=batch,
                    text_type="document",
                    dimension=dimension,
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
                                f"批次 {batch_num}: 实际维度 {actual_dimension} 与预期 {dimension} 不匹配"
                            )
                    
                    batch_duration = round(time.time() - batch_start_time, 2)
                    self.logger.info(
                        f"批次 {batch_num} 处理完成: 文本数量={len(batch)}, 耗时={batch_duration}秒"
                    )
                    return batch_embeddings
                else:
                    error_msg = f"Alibaba Cloud API 批量调用失败（批次 {batch_num}，状态码 {response.status_code}）: {response.message}"
                    if response.status_code == 401:
                        error_msg += (
                            "\n提示：API Key 可能无效或已过期。请检查：\n"
                            "  1. API Key 是否正确设置（环境变量：DASHSCOPE_API_KEY 或 ALIBABA_CLOUD_API_KEY）\n"
                            "  2. API Key 是否有效（可在阿里云控制台查看）\n"
                            "  3. 是否在正确的环境中运行（检查环境变量是否已加载）"
                        )
                        # 401 认证错误不应该重试
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)
                    
                    # 判断状态码是否可重试（5xx 和部分 4xx 可以重试）
                    is_retryable_status = response.status_code >= 500 or response.status_code == 429
                    if is_retryable_status and attempt < self.max_retries:
                        # 429 限流错误使用更长的退避时间
                        if response.status_code == 429:
                            delay = max(delay, 5)  # 限流时至少等待 5 秒
                            # 429 错误时，指数退避使用更大的倍数
                            if attempt > 0:
                                delay *= 3  # 限流时使用更大的退避倍数
                        self.logger.warning(
                            f"批次 {batch_num} API 调用失败（状态码 {response.status_code}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）"
                        )
                        time.sleep(delay)
                        delay *= self.retry_backoff
                        continue
                    else:
                        # 不可重试的状态码或已达到最大重试次数
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)
                            
            except Exception as e:
                # 判断是否可重试
                if self._is_retryable_error(e) and attempt < self.max_retries:
                    self.logger.warning(
                        f"批次 {batch_num} 网络错误（{type(e).__name__}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）: {str(e)}"
                    )
                    time.sleep(delay)
                    delay *= self.retry_backoff
                    continue
                else:
                    # 不可重试的错误或已达到最大重试次数
                    if attempt < self.max_retries:
                        # 不可重试的错误直接抛出
                        raise
                    else:
                        # 达到最大重试次数
                        self.logger.error(f"批次 {batch_num} 达到最大重试次数，批量嵌入失败: {str(e)}")
                        raise ValueError(f"批量生成向量嵌入失败（批次 {batch_num}，已重试 {self.max_retries} 次）: {str(e)}")
        
        # 理论上不会到达这里
        raise ValueError(f"批次 {batch_num} 处理失败：未知错误")

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        """
        批量生成向量嵌入（多线程并发 + 重试机制）

        DashScope API 限制每批最多 10 个文本，使用多线程并发处理多个批次

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度（会传递给 API，支持的模型如 text-embedding-v4 会使用该维度）

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置以下任一环境变量：\n"
                "  - DASHSCOPE_API_KEY（推荐，用于文本嵌入服务）\n"
                "  - ALIBABA_CLOUD_API_KEY"
            )
        
        if not texts:
            return []
        
        total_batches = (len(texts) + self.api_batch_size - 1) // self.api_batch_size
        self.logger.info(
            f"开始批量嵌入: 文本总数={len(texts)}, 批次大小={self.api_batch_size}, "
            f"总批次数={total_batches}, 并发线程数={self.concurrent_threads}"
        )
        
        # 分批
        batches = []
        for i in range(0, len(texts), self.api_batch_size):
            batch = texts[i : i + self.api_batch_size]
            batches.append((batch, i // self.api_batch_size))
        
        # 使用线程池并发处理
        all_embeddings = [None] * len(batches)  # 预分配列表，保持顺序
        
        with ThreadPoolExecutor(max_workers=self.concurrent_threads) as executor:
            # 提交所有任务
            future_to_batch = {
                executor.submit(self._process_single_batch, batch, batch_idx, dimension): batch_idx
                for batch, batch_idx in batches
            }
            
            # 收集结果（按完成顺序）
            for future in as_completed(future_to_batch):
                batch_idx = future_to_batch[future]
                try:
                    batch_embeddings = future.result()
                    all_embeddings[batch_idx] = batch_embeddings
                except Exception as e:
                    self.logger.error(f"批次 {batch_idx + 1} 处理失败: {str(e)}")
                    raise
        
        # 展平所有批次的嵌入结果
        result = []
        for batch_embeddings in all_embeddings:
            if batch_embeddings:
                result.extend(batch_embeddings)
        
        self.logger.info(f"批量嵌入完成: 总文本数={len(texts)}, 成功嵌入数={len(result)}")
        return result
