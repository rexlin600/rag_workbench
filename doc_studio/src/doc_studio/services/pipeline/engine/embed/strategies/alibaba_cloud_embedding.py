"""
Alibaba Cloud 嵌入策略实现
支持 text-embedding-v1 / v2 / v3 / v4 模型
"""

import os
import random
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterator, List, Optional, Tuple

from requests.exceptions import (
    ConnectionError,
    RequestException,
    SSLError,
    Timeout,
)
from urllib3.exceptions import SSLError as URLLib3SSLError

from services.pipeline.engine.embed.base import BaseEmbeddingStrategy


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
            raise RuntimeError("请安装 dashscope 库: pip install dashscope") from None

        self.max_retries = 4
        self.retry_delay = 1
        self.retry_backoff = 2
        # TPM 超限（窗口 60s）与 RPS 超限（窗口 1s）分开等待
        # DashScope RPS=30/s，TPM=1,200,000/min（文本向量模型统一额度）
        self.rate_limit_wait_tpm = 60
        self.rate_limit_wait_rps = 2

        # P0: 全局 429 背压信号（set=可继续，clear=全局暂停中）
        self._rl_event = threading.Event()
        self._rl_event.set()
        self._rl_lock = threading.Lock()

        # DashScope 各模型单批上限及对应 TPM 安全间隔：
        #   v3/v4：10 条/批，安全到 ~600 tokens/chunk → 0.3s（200 req/min）
        #   v1/v2：25 条/批，安全到 ~512 tokens/chunk → 0.65s（92 req/min）
        _name = (model_name or "").lower()
        if "v3" in _name or "v4" in _name:
            self.api_batch_size = 10
            self._req_interval = 0.3
        else:
            self.api_batch_size = 25
            self._req_interval = 0.65
        self._last_req_time = 0.0
        self._req_time_lock = threading.Lock()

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
                        raise ValueError(f"生成向量嵌入失败（已重试 {self.max_retries} 次）: {str(e)}") from None

        if last_error:
            raise ValueError(f"生成向量嵌入失败: {str(last_error)}")
        else:
            raise ValueError("生成向量嵌入失败：未知错误")

    def _get_retry_after(self, response) -> Optional[float]:
        """P2: 从响应头读取服务端建议的等待秒数，无则返回 None"""
        headers = getattr(response, 'headers', None) or {}
        for key in ('Retry-After', 'retry-after', 'x-dashscope-reset-requests'):
            val = headers.get(key)
            if val:
                try:
                    return float(val)
                except (ValueError, TypeError):
                    pass
        return None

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
            # P0: 若全局背压激活则等待恢复
            if not self._rl_event.is_set():
                self.logger.debug("批次 %d 等待全局限流恢复", batch_num)
                self._rl_event.wait()

            # P1: 全局最小请求间隔，平滑 RPS 防秒级突发
            with self._req_time_lock:
                now = time.time()
                gap = now - self._last_req_time
                if gap < self._req_interval:
                    time.sleep(self._req_interval - gap)
                self._last_req_time = time.time()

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

                    if response.status_code == 429 and attempt < self.max_retries:
                        # P2: 优先使用服务端 Retry-After
                        retry_after = self._get_retry_after(response)
                        if retry_after:
                            wait_seconds = retry_after + random.uniform(0, 2)
                        else:
                            # 按错误信息区分 TPM（60s 窗口）与 RPS（1s 窗口）
                            msg = (response.message or "").lower()
                            is_tpm = "quota" in msg or "tpm" in msg or "allocated" in msg
                            base_wait = self.rate_limit_wait_tpm if is_tpm else self.rate_limit_wait_rps
                            wait_seconds = base_wait + random.uniform(0, 2)
                        # P0: 首个触发 429 的 worker 拿锁并负责全局等待
                        acquired = False
                        with self._rl_lock:
                            if self._rl_event.is_set():
                                self._rl_event.clear()
                                acquired = True
                        if acquired:
                            self.logger.warning(
                                "批次 %d 触发限流(429)，全局暂停 %.1f 秒（第 %d/%d 次）",
                                batch_num, wait_seconds, attempt + 1, self.max_retries,
                            )
                            time.sleep(wait_seconds)
                            self._rl_event.set()
                        else:
                            # 其他 worker 已在处理背压，等待恢复即可
                            self.logger.warning("批次 %d 等待其他 worker 完成限流恢复", batch_num)
                            self._rl_event.wait()
                        continue

                    is_retryable_status = response.status_code >= 500
                    if is_retryable_status and attempt < self.max_retries:
                        # 5xx：指数退避 + jitter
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
                        raise ValueError(f"批量生成向量嵌入失败（批次 {batch_num}，已重试 {self.max_retries} 次）: {str(e)}") from None

        raise ValueError(f"批次 {batch_num} 处理失败：未知错误")

    def embed_batch(self, texts: List[str], dimension: int) -> List[List[float]]:
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化，请设置环境变量：\n"
                "  - DASHSCOPE_API_KEY"
            )

        if not texts:
            return []

        # 使用 embed_batch_stream 实现，减少重复逻辑
        all_embeddings = [None] * len(texts)
        for start, _end, batch_embeddings in self.embed_batch_stream(texts, dimension):
            for i, emb in enumerate(batch_embeddings):
                all_embeddings[start + i] = emb

        return all_embeddings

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

        # 切子批，保留每个子批在 texts 中的起止位置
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

