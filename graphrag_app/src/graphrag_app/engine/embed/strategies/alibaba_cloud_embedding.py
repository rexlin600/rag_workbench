"""
Alibaba Cloud 嵌入策略实现
支持 text-embedding-v2 模型
"""

import os
import random
import ssl
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterator, List, Tuple

from requests.exceptions import (
    ConnectionError,
    RequestException,
    SSLError,
    Timeout,
)
from urllib3.exceptions import SSLError as URLLib3SSLError

from graphrag_app.engine.embed.base import BaseEmbeddingStrategy


class AlibabaCloudEmbeddingStrategy(BaseEmbeddingStrategy):
    """Alibaba Cloud 嵌入模型策略实现"""

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.client = None

        try:
            import dashscope
            self.dashscope = dashscope
            api_key = os.getenv("DASHSCOPE_API_KEY")
            if api_key:
                api_key = api_key.strip()
                if api_key:
                    dashscope.api_key = api_key
                    self.client = dashscope
                else:
                    self.logger.warning("API Key 为空字符串")
            else:
                self.logger.warning(
                    "未设置 API Key 环境变量。请设置环境变量：\n"
                    "  - DASHSCOPE_API_KEY"
                )
        except ImportError:
            self.logger.error("未安装 dashscope 库，无法使用 Alibaba Cloud 嵌入策略")
            raise RuntimeError("请安装 dashscope 库: pip install dashscope")

        self.max_retries = 4
        self.retry_delay = 1
        self.retry_backoff = 2
        # 429 限流时的最小等待秒数（按 DashScope 文档，默认重置窗口约 60s 内）
        self.rate_limit_min_wait = 30

        # text-embedding-v3/v4 单次请求最多 25 条文本
        self.api_batch_size = 25
        # 默认并发降到 3，避免触发 RPM 限流
        self.concurrent_threads = 3

    def _is_retryable_error(self, error: Exception) -> bool:
        error_str = str(error)
        error_type = type(error).__name__

        if isinstance(error, (ssl.SSLError, SSLError, URLLib3SSLError)):
            return True
        if "SSL" in error_type or "SSLError" in error_str:
            return True
        if "EOF occurred in violation of protocol" in error_str:
            return True

        if isinstance(error, ConnectionError):
            return True
        if "Connection" in error_type or "ConnectionError" in error_str:
            return True
        if "HTTPSConnectionPool" in error_str and "Max retries exceeded" in error_str:
            return True

        if isinstance(error, Timeout):
            return True
        if "Timeout" in error_type or "timeout" in error_str.lower():
            return True

        if isinstance(error, RequestException):
            return True

        return False

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置环境变量：\n"
                "  - DASHSCOPE_API_KEY"
            )

        from dashscope import TextEmbedding

        last_error = None
        delay = self.retry_delay

        for attempt in range(self.max_retries + 1):
            try:
                result = TextEmbedding.call(
                    model=self.model_name,
                    input=text,
                    text_type="document",
                    dimension=dimension,
                )

                if result.status_code == 200:
                    embedding = result.output["embeddings"][0]["embedding"]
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
                            "  1. API Key 是否正确设置（环境变量：DASHSCOPE_API_KEY）\n"
                            "  2. API Key 是否有效（可在阿里云控制台查看）"
                        )
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)

                    is_retryable_status = result.status_code >= 500 or result.status_code == 429
                    if is_retryable_status and attempt < self.max_retries:
                        if result.status_code == 429:
                            delay = max(delay, 5)
                        self.logger.warning(
                            f"API 调用失败（状态码 {result.status_code}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）"
                        )
                        time.sleep(delay)
                        delay *= self.retry_backoff
                        continue
                    else:
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)

            except Exception as e:
                last_error = e
                if self._is_retryable_error(e) and attempt < self.max_retries:
                    self.logger.warning(
                        f"网络错误（{type(e).__name__}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）: {str(e)}"
                    )
                    time.sleep(delay)
                    delay *= self.retry_backoff
                    continue
                else:
                    if attempt < self.max_retries:
                        raise
                    else:
                        self.logger.error("达到最大重试次数，嵌入失败 错误=%s", e)
                        raise ValueError(f"生成向量嵌入失败（已重试 {self.max_retries} 次）: {str(e)}")

        if last_error:
            raise ValueError(f"生成向量嵌入失败: {str(last_error)}")
        else:
            raise ValueError("生成向量嵌入失败：未知错误")

    def _process_single_batch(
        self, batch: List[str], batch_index: int, dimension: int
    ) -> List[List[float]]:
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置环境变量：\n"
                "  - DASHSCOPE_API_KEY"
            )

        from dashscope import TextEmbedding

        batch_num = batch_index + 1
        delay = self.retry_delay

        for attempt in range(self.max_retries + 1):
            try:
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

                    if batch_embeddings:
                        actual_dimension = len(batch_embeddings[0])
                        if actual_dimension != dimension:
                            self.logger.warning(
                                f"批次 {batch_num}: 实际维度 {actual_dimension} 与预期 {dimension} 不匹配"
                            )

                    return batch_embeddings
                else:
                    error_msg = f"Alibaba Cloud API 批量调用失败（批次 {batch_num}，状态码 {response.status_code}）: {response.message}"
                    if response.status_code == 401:
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)

                    is_retryable_status = response.status_code >= 500 or response.status_code == 429
                    if is_retryable_status and attempt < self.max_retries:
                        if response.status_code == 429:
                            base = self.rate_limit_min_wait * (2 ** attempt)
                            wait_seconds = base + random.uniform(0, base * 0.25)
                            self.logger.warning(
                                "批次 %d 触发限流(429)，%.1f秒后重试（第 %d/%d 次）",
                                batch_num, wait_seconds, attempt + 1, self.max_retries,
                            )
                        else:
                            wait_seconds = delay + random.uniform(0, delay * 0.25)
                            self.logger.warning(
                                "批次 %d 服务端异常(状态码=%d)，%.1f秒后重试（第 %d/%d 次）",
                                batch_num, response.status_code, wait_seconds,
                                attempt + 1, self.max_retries,
                            )
                            delay *= self.retry_backoff
                        time.sleep(wait_seconds)
                        continue
                    else:
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)

            except Exception as e:
                if self._is_retryable_error(e) and attempt < self.max_retries:
                    wait_seconds = delay + random.uniform(0, delay * 0.25)
                    self.logger.warning(
                        "批次 %d 网络错误(%s)，%.1f秒后重试（第 %d/%d 次）: %s",
                        batch_num, type(e).__name__, wait_seconds,
                        attempt + 1, self.max_retries, str(e),
                    )
                    time.sleep(wait_seconds)
                    delay *= self.retry_backoff
                    continue
                else:
                    if attempt < self.max_retries:
                        raise
                    else:
                        self.logger.error("批次 %s 达到最大重试次数，批量嵌入失败 错误=%s", batch_num, e)
                        raise ValueError(f"批量生成向量嵌入失败（批次 {batch_num}，已重试 {self.max_retries} 次）: {str(e)}")

        raise ValueError(f"批次 {batch_num} 处理失败：未知错误")

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置环境变量：\n"
                "  - DASHSCOPE_API_KEY"
            )

        if not texts:
            return []

        batches = []
        for i in range(0, len(texts), self.api_batch_size):
            batch = texts[i: i + self.api_batch_size]
            batches.append((batch, i // self.api_batch_size))

        all_embeddings = [None] * len(batches)

        with ThreadPoolExecutor(max_workers=self.concurrent_threads) as executor:
            future_to_batch = {
                executor.submit(self._process_single_batch, batch, batch_idx, dimension): batch_idx
                for batch, batch_idx in batches
            }

            for future in as_completed(future_to_batch):
                batch_idx = future_to_batch[future]
                try:
                    batch_embeddings = future.result()
                    all_embeddings[batch_idx] = batch_embeddings
                except Exception as e:
                    self.logger.error("批次 %s 处理失败 错误=%s", batch_idx + 1, e)
                    raise

        result = []
        for batch_embeddings in all_embeddings:
            if batch_embeddings:
                result.extend(batch_embeddings)

        return result

    def embed_batch_stream(
        self, texts: List[str], dimension: int
    ) -> Iterator[Tuple[int, int, List[List[float]]]]:
        """子批粒度流式嵌入：按 as_completed 乱序到达推进度。"""
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置环境变量：\n"
                "  - DASHSCOPE_API_KEY"
            )

        if not texts:
            return

        sub_batches: List[Tuple[int, int, List[str]]] = []
        for start in range(0, len(texts), self.api_batch_size):
            end = min(start + self.api_batch_size, len(texts))
            sub_batches.append((start, end, texts[start:end]))

        with ThreadPoolExecutor(max_workers=self.concurrent_threads) as executor:
            future_to_pos = {
                executor.submit(self._process_single_batch, batch, idx, dimension): (start, end)
                for idx, (start, end, batch) in enumerate(sub_batches)
            }
            for future in as_completed(future_to_pos):
                start, end = future_to_pos[future]
                try:
                    embeddings = future.result()
                except Exception as e:
                    self.logger.error("子批 [%s:%s] 处理失败 错误=%s", start, end, e)
                    raise
                yield start, end, embeddings
