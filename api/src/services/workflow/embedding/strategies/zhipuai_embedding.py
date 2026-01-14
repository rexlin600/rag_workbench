"""
智谱 AI 嵌入策略实现
支持 embedding-3、embedding-2 模型
使用官方 zai-sdk: https://github.com/bigmodel-dev/sdk
"""

import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List

from requests.exceptions import (
    ConnectionError,
    RequestException,
    SSLError,
    Timeout,
)
from urllib3.exceptions import SSLError as URLLib3SSLError

import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).resolve().parents[5]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.utils.tokenizer_utils import count_tokens
from ..factory.base import BaseEmbeddingStrategy


class ZhipuAIEmbeddingStrategy(BaseEmbeddingStrategy):
    """智谱 AI 嵌入模型策略实现"""

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.client = None

        # 尝试导入 zai 库（官方 SDK）
        try:
            from zai import ZhipuAiClient
            self.ZhipuAiClient = ZhipuAiClient
            # 从环境变量获取 API Key
            api_key = os.getenv("ZAI_API_KEY")
            if not api_key:
                # 尝试其他可能的环境变量名称
                api_key = (
                    os.getenv("BIGMODEL_API_KEY")
                    or os.getenv("ZHIPUAI_API_KEY")
                )
            if api_key:
                api_key = api_key.strip()
                if api_key:
                    self.client = ZhipuAiClient(api_key=api_key)
                else:
                    self.logger.warning("API Key 为空字符串")
            else:
                self.logger.warning(
                    "未设置 API Key 环境变量。请设置以下任一环境变量：\n"
                    "  - ZAI_API_KEY（推荐）\n"
                    "  - BIGMODEL_API_KEY\n"
                    "  - ZHIPUAI_API_KEY"
                )
        except ImportError:
            self.logger.error("未安装 zai-sdk 库，无法使用智谱 AI 嵌入策略")
            raise RuntimeError("请安装 zai-sdk 库: pip install zai-sdk")

        # 重试配置
        self.max_retries = 3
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

    def _create_token_aware_batches(self, texts: List[str]) -> List[List[str]]:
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
            if len(current_batch) >= self.api_batch_size:
                should_start_new_batch = True

            # 2. 检查 token 限制
            elif current_tokens + text_tokens > self.max_tokens_per_batch:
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

    def _embed_impl(self, text: str, dimension: int) -> List[float]:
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
                "智谱 AI 客户端未初始化，请设置以下任一环境变量：\n"
                "  - ZAI_API_KEY（推荐）\n"
                "  - BIGMODEL_API_KEY\n"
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
                    error_msg = f"智谱 AI API 返回空响应"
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
                "智谱 AI 客户端未初始化，请设置以下任一环境变量：\n"
                "  - ZAI_API_KEY（推荐）\n"
                "  - BIGMODEL_API_KEY\n"
                "  - ZHIPUAI_API_KEY"
            )

        batch_num = batch_index + 1
        delay = self.retry_delay

        # 过滤空字符串和无效文本
        valid_batch = []
        for i, text in enumerate(batch):
            text_stripped = text.strip() if text else ""
            if text_stripped:
                valid_batch.append(text_stripped)

        if not valid_batch:
            self.logger.error(f"批次 {batch_num}: 所有文本都为空，无法处理")
            raise ValueError(f"批次 {batch_num} 中没有有效文本")

        # 对每个批次进行重试
        for attempt in range(self.max_retries + 1):
            try:
                batch_start_time = time.time()

                # 构建请求参数
                # embedding-2 和 embedding-3 都支持 dimensions 参数指定维度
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
                    for i, text in enumerate(batch):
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

        智谱 AI API 支持批量调用，使用多线程并发处理多个批次

        Args:
            texts: 待嵌入的文本列表
            dimension: 向量维度

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not self.client:
            raise RuntimeError(
                "智谱 AI 客户端未初始化，请设置以下任一环境变量：\n"
                "  - ZAI_API_KEY（推荐）\n"
                "  - BIGMODEL_API_KEY\n"
                "  - ZHIPUAI_API_KEY"
            )

        if not texts:
            return []

        # 使用 token 感知的分批逻辑
        text_batches = self._create_token_aware_batches(texts)
        total_batches = len(text_batches)

        # 计算总 token 数用于日志
        total_tokens = sum(count_tokens(text, self.tokenizer_path) for text in texts if text and text.strip())

        self.logger.info(
            f"开始批量嵌入: 文本总数={len(texts)}, 总tokens≈{total_tokens}, "
            f"token限制={self.max_tokens_per_batch}/批, "
            f"实际批次数={total_batches}, 并发线程数={self.concurrent_threads}"
        )

        # 为批次添加索引
        batches_with_idx = [(batch, idx) for idx, batch in enumerate(text_batches)]

        # 使用线程池并发处理
        all_embeddings = [None] * total_batches  # 预分配列表，保持顺序

        with ThreadPoolExecutor(max_workers=self.concurrent_threads) as executor:
            # 提交所有任务
            future_to_batch = {
                executor.submit(self._process_single_batch, batch, batch_idx, dimension): batch_idx
                for batch, batch_idx in batches_with_idx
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
