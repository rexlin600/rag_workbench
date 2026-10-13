"""
智谱 AI 嵌入策略实现
支持 embedding-3、embedding-2 模型
使用官方 zai-sdk: https://github.com/bigmodel-dev/sdk
"""

import os
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed

from requests.exceptions import (
    ConnectionError,
    RequestException,
    SSLError,
    Timeout,
)
from urllib3.exceptions import SSLError as URLLib3SSLError

from foundation.engine.provider.adapters.embed.base import BaseEmbeddingStrategy
from foundation.utils.tokenizer_util import count_tokens


class ZhipuAIEmbeddingStrategy(BaseEmbeddingStrategy):
    """智谱 AI 嵌入模型策略实现"""

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.client = None

        # 尝试导入 zai 库（官方 SDK）
        try:
            from zai import ZhipuAiClient
            self.ZhipuAiClient = ZhipuAiClient
            # R2 决策 #12：凭据优先链（credential_id → api_key_cipher →
            # api_key_env → provider 默认 ZHIPUAI_API_KEY），不再直接 os.getenv
            from foundation.engine.provider.credentials import resolve_runtime_api_key

            api_key = resolve_runtime_api_key({"provider": "zhipu", **(model_config or {})})
            if api_key:
                api_key = api_key.strip()
                if api_key:
                    request_timeout = float(
                        model_config.get(
                            "request_timeout",
                            os.getenv("EMBED_REQUEST_TIMEOUT_ZHIPUAI", "30"),
                        )
                    )
                    # 重试由本策略统一处理，禁用 SDK 内层重试，避免 4×4 的
                    # 乘法放大和调用方不可见的超长占槽。
                    self.client = ZhipuAiClient(
                        api_key=api_key,
                        timeout=request_timeout,
                        max_retries=0,
                    )
                else:
                    self.logger.warning("API Key 为空字符串")
            else:
                self.logger.warning(
                    "未能解析 API Key（凭据链未命中且环境变量 ZHIPUAI_API_KEY 未设置）"
                )
        except ImportError:
            self.logger.error("未安装 zai-sdk 库，无法使用智谱 AI 嵌入策略")
            raise RuntimeError("请安装 zai-sdk 库: pip install zai-sdk") from None

        # 重试配置
        self.max_retries = int(
            model_config.get(
                "max_retries",
                os.getenv("EMBED_MAX_RETRIES_ZHIPUAI", "3"),
            )
        )
        self.retry_delay = 1  # 初始延迟（秒）
        self.retry_backoff = 2  # 指数退避倍数

        # 批量处理配置
        # embedding-3: 数组最大不得超过 64 条
        # embedding-2: 数组总长度不得超过 8K tokens（不限制条数）
        if model_name == "embedding-3":
            self.api_batch_size = 64
            self.max_tokens_per_batch = 8192  # 8K token limit
        else:
            self.api_batch_size = 100  # embedding-2 可以设置更大的条数
            self.max_tokens_per_batch = 8192  # 8K token limit for embedding-2 batch
        self.concurrent_threads = 5  # 并发线程数

        # 模型维度映射
        self.model_dimensions = {
            "embedding-3": [1024, 768, 512],
            "embedding-2": [1024],
        }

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
        if isinstance(error, (SSLError, URLLib3SSLError)):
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
            return True

        return False

    def _create_token_aware_batches(self, texts: list[str]) -> list[list[str]]:
        """
        创建 token 感知的批次，确保每个批次不超过 token 限制

        Args:
            texts: 待分批的文本列表

        Returns:
            List[List[str]]: 分批后的文本列表
        """
        batches = []
        current_batch = []
        current_tokens = 0

        for text in texts:
            text_stripped = text.strip() if text else ""
            if not text_stripped:
                # 空文本仍需占位（返回零向量）
                current_batch.append(text_stripped)
                continue

            # 计算文本的 token 数量
            text_tokens = count_tokens(text_stripped, self.tokenizer_path)

            # 检查是否需要开始新批次
            should_start_new_batch = False

            # 1. 检查条数限制
            if len(current_batch) >= self.api_batch_size or current_tokens + text_tokens > self.max_tokens_per_batch:
                should_start_new_batch = True

            # 3. 如果单个文本就超过 token 限制，单独成批
            elif text_tokens > self.max_tokens_per_batch:
                if current_batch:
                    batches.append(current_batch)
                batches.append([text_stripped])
                current_batch = []
                current_tokens = 0
                continue

            if should_start_new_batch and current_batch:
                batches.append(current_batch)
                current_batch = []
                current_tokens = 0

            current_batch.append(text_stripped)
            current_tokens += text_tokens

        # 添加最后一个批次
        if current_batch:
            batches.append(current_batch)

        return batches

    def _embed_impl(self, text: str, dimension: int) -> list[float]:
        """
        使用智谱 AI API 生成向量嵌入（带重试机制）

        Args:
            text: 待嵌入的文本
            dimension: 向量维度

        Returns:
            List[float]: 向量嵌入
        """
        if not self.client:
            raise RuntimeError(
                "智谱 AI 客户端未初始化，请设置环境变量：\n"
                "  - ZHIPUAI_API_KEY"
            )

        last_error = None
        delay = self.retry_delay

        # 重试循环
        for attempt in range(self.max_retries + 1):
            try:
                # 调用智谱 AI Embedding API
                # embedding-2 和 embedding-3 都支持 dimensions 参数指定维度
                kwargs = {
                    "model": self.model_name,
                    "input": text,
                    "dimensions": dimension,
                }

                result = self.client.embeddings.create(**kwargs)

                # 解析响应
                if hasattr(result, 'data') and len(result.data) > 0:
                    embedding = result.data[0].embedding
                    # 验证实际维度
                    actual_dimension = len(embedding)
                    if actual_dimension != dimension:
                        self.logger.warning(
                            f"实际返回的向量维度 {actual_dimension} 与预期 {dimension} 不匹配"
                        )
                    return embedding
                else:
                    error_msg = "智谱 AI API 返回空响应"
                    self.logger.error(error_msg)
                    raise ValueError(error_msg)

            except Exception as e:
                last_error = e
                error_str = str(e)
                self.logger.error(
                    f"[ZhipuAIEmbeddingStrategy] API 请求失败 "
                    f"(尝试 {attempt + 1}/{self.max_retries + 1}): "
                    f"error={type(e).__name__}, message={error_str}"
                )
                # 判断是否可重试
                if self._is_retryable_error(e) and attempt < self.max_retries:
                    self.logger.warning(
                        f"网络错误（{type(e).__name__}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）: {e!s}"
                    )
                    time.sleep(delay)
                    delay *= self.retry_backoff
                    continue
                else:
                    # 不可重试的错误或已达到最大重试次数
                    if attempt < self.max_retries:
                        raise
                    else:
                        self.logger.error("达到最大重试次数，嵌入失败 错误=%s", e)
                        raise ValueError(f"生成向量嵌入失败（已重试 {self.max_retries} 次）: {e!s}") from None

        if last_error:
            raise ValueError(f"生成向量嵌入失败: {last_error!s}")
        else:
            raise ValueError("生成向量嵌入失败：未知错误")

    def _process_single_batch(
        self, batch: list[str], batch_index: int, dimension: int
    ) -> list[list[float]]:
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
                "智谱 AI 客户端未初始化，请设置环境变量：\n"
                "  - ZHIPUAI_API_KEY"
            )

        batch_num = batch_index + 1
        delay = self.retry_delay

        # 过滤空字符串和无效文本
        valid_batch = []
        for text in batch:
            text_stripped = text.strip() if text else ""
            if text_stripped:
                valid_batch.append(text_stripped)

        if not valid_batch:
            self.logger.error("批次 %s 所有文本都为空，无法处理", batch_num)
            raise ValueError(f"批次 {batch_num} 中没有有效文本")

        # 对每个批次进行重试
        for attempt in range(self.max_retries + 1):
            try:
                # 构建请求参数
                kwargs = {
                    "model": self.model_name,
                    "input": valid_batch,
                    "dimensions": dimension,
                }

                response = self.client.embeddings.create(**kwargs)

                if hasattr(response, 'data') and len(response.data) > 0:
                    # 将 API 返回的嵌入结果映射回原始批次索引
                    result_embeddings = []
                    valid_idx = 0
                    for text in batch:
                        text_stripped = text.strip() if text else ""
                        if text_stripped:
                            # 有效文本，使用 API 返回的嵌入
                            if valid_idx < len(response.data):
                                result_embeddings.append(response.data[valid_idx].embedding)
                                valid_idx += 1
                        else:
                            # 空文本，使用零向量填充
                            result_embeddings.append([0.0] * dimension)

                    # 验证实际维度
                    if result_embeddings:
                        actual_dimension = len(result_embeddings[0])
                        if actual_dimension != dimension:
                            self.logger.warning(
                                f"批次 {batch_num}: 实际维度 {actual_dimension} 与预期 {dimension} 不匹配"
                            )

                    return result_embeddings
                else:
                    error_msg = f"智谱 AI API 批量调用失败（批次 {batch_num}）：返回空响应"
                    self.logger.error(error_msg)
                    raise ValueError(error_msg)

            except Exception as e:
                # 判断是否可重试
                if self._is_retryable_error(e) and attempt < self.max_retries:
                    self.logger.warning(
                        f"批次 {batch_num} 网络错误（{type(e).__name__}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）: {e!s}"
                    )
                    time.sleep(delay)
                    delay *= self.retry_backoff
                    continue
                else:
                    if attempt < self.max_retries:
                        raise
                    else:
                        self.logger.error("批次 %s 达到最大重试次数，批量嵌入失败 错误=%s", batch_num, e)
                        raise ValueError(f"批量生成向量嵌入失败（批次 {batch_num}，已重试 {self.max_retries} 次）: {e!s}") from None

        raise ValueError(f"批次 {batch_num} 处理失败：未知错误")

    def embed_batch(self, texts: list[str], dimension: int) -> list[list[float]]:
        """
        批量生成向量嵌入（多线程并发 + 重试机制）

        智谱 AI API 支持批量调用，使用多线程并发处理多个批次

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not self.client:
            raise RuntimeError(
                "智谱 AI 客户端未初始化，请设置环境变量：\n"
                "  - ZHIPUAI_API_KEY"
            )

        if not texts:
            return []

        # 使用 token 感知的分批逻辑
        text_batches = self._create_token_aware_batches(texts)
        total_batches = len(text_batches)

        # 为批次添加索引
        batches_with_idx = [(batch, idx) for idx, batch in enumerate(text_batches)]

        # 使用线程池并发处理
        all_embeddings = [None] * total_batches

        with ThreadPoolExecutor(max_workers=self.concurrent_threads) as executor:
            future_to_batch = {
                executor.submit(self._process_single_batch, batch, batch_idx, dimension): batch_idx
                for batch, batch_idx in batches_with_idx
            }

            for future in as_completed(future_to_batch):
                batch_idx = future_to_batch[future]
                try:
                    batch_embeddings = future.result()
                    all_embeddings[batch_idx] = batch_embeddings
                except Exception as e:
                    self.logger.error("批次 %s 处理失败 错误=%s", batch_idx + 1, e)
                    raise

        # 展平所有批次的嵌入结果
        result = []
        for batch_embeddings in all_embeddings:
            if batch_embeddings:
                result.extend(batch_embeddings)

        return result

    def embed_batch_stream(
        self, texts: list[str], dimension: int
    ) -> Iterator[tuple[int, int, list[list[float]]]]:
        """子批粒度流式嵌入：token-aware 切分 + 并发 + 乱序到达推进度。"""
        if not self.client:
            raise RuntimeError(
                "智谱 AI 客户端未初始化，请设置环境变量：\n"
                "  - ZHIPUAI_API_KEY"
            )

        if not texts:
            return

        text_batches = self._create_token_aware_batches(texts)

        # 重算每个子批在原 texts 中的起止位置（token-aware 切分长度不固定）
        sub_batches: list[tuple[int, int, list[str]]] = []
        cursor = 0
        for batch in text_batches:
            end = cursor + len(batch)
            sub_batches.append((cursor, end, batch))
            cursor = end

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
