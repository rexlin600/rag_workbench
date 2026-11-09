"""
Alibaba Cloud 嵌入策略实现
支持 text-embedding-v1 / v2 / v3 / v4 模型
"""

import os
import queue
import random
import ssl
import threading
import time
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

import requests
from requests.exceptions import (
    ConnectionError,
    RequestException,
    SSLError,
    Timeout,
)
from urllib3.exceptions import SSLError as URLLib3SSLError

from foundation.engine.provider.adapters.embed.base import BaseEmbeddingStrategy


class AlibabaCloudEmbeddingStrategy(BaseEmbeddingStrategy):
    """Alibaba Cloud 嵌入模型策略实现"""

    def __init__(self, provider: str, model_name: str, model_config: dict):
        super().__init__(provider, model_name, model_config)
        self.client = None

        try:
            import dashscope
            self.dashscope = dashscope
            # 凭据库唯一合法密钥源（credential_id → ai_credentials 实时解密）
            from foundation.engine.provider.credentials import resolve_runtime_api_key

            api_key = resolve_runtime_api_key({"provider": "alibaba", **(model_config or {})})
            if api_key:
                dashscope.api_key = api_key
                self.client = dashscope
            else:
                self.logger.warning(
                    "[嵌入适配] 未能解析 API Key：请在凭据库创建凭据并绑定到本配置（唯一合法密钥源）"
                )
        except ImportError:
            self.logger.error("[嵌入适配] 未安装 dashscope 库，无法使用 Alibaba Cloud 嵌入策略")
            raise RuntimeError("请安装 dashscope 库: pip install dashscope") from None

        self.max_retries = self._read_non_negative_int(
            "max_retries", "EMBED_MAX_RETRIES_ALIBABA", default=4
        )
        self.request_timeout = self._read_positive_float(
            "request_timeout", "EMBED_REQUEST_TIMEOUT_ALIBABA", default=30.0
        )
        # 在线查询设为短连接，避免长跑 worker 复用被中间网络设备静默丢弃的
        # keep-alive；离线建库默认继续复用 SDK 连接池以保留吞吐。
        self.short_connection = self._read_bool("short_connection", default=False)
        self.retry_delay = 1
        self.retry_backoff = 2
        # TPM 超限（窗口 60s）与 RPS 超限（窗口 1s）分开等待
        # DashScope RPS=30/s，TPM=1,200,000/min（文本向量模型统一额度）
        self.rate_limit_wait_tpm = 60
        self.rate_limit_wait_rps = 2
        self.max_rate_limit_wait = self._read_positive_float(
            "max_rate_limit_wait", "EMBED_MAX_RATE_LIMIT_WAIT_ALIBABA", default=90.0
        )

        # P0: 全局 429 背压信号（set=可继续，clear=全局暂停中）
        self._rl_event = threading.Event()
        self._rl_event.set()
        self._rl_lock = threading.Lock()

        # DashScope 各模型单批上限：v3/v4 为 10 条，v1/v2 为 25 条。
        # 速率与并发是客户端保护值，不代表账户配额；可按实际配额覆盖。
        _name = (model_name or "").lower()
        if "v3" in _name or "v4" in _name:
            self.api_batch_size = 10
        else:
            self.api_batch_size = 25
        self.concurrent_threads = self._read_positive_int_env(
            "EMBED_CONCURRENCY_ALIBABA", default=8
        )
        requests_per_second = self._read_positive_float_env(
            "EMBED_RPS_ALIBABA", default=8.0
        )
        self._req_interval = 1.0 / requests_per_second
        self._last_req_time = 0.0
        self._req_time_lock = threading.Lock()

        # AIMD 自适应限速：429 乘性减半、连续成功加性回升，把"突发→撞墙→停 60s"
        # 的锯齿收敛为可持续速率；请求间隔实时由 _effective_rps 派生（同锁读写）。
        self.aimd_enabled = self._read_bool("aimd_enabled", default=True)
        self._configured_rps = float(requests_per_second)
        self._effective_rps = float(requests_per_second)
        self._min_rps = 0.5
        self._aimd_ok_step = 20  # 连续成功批数回升一档（+0.5 RPS）
        self._consecutive_ok = 0
        # 限流暂停通知：worker 线程 → embed_batch_stream 生成器（队列中转 yield 哨兵）
        self._rl_notice_queue: queue.SimpleQueue = queue.SimpleQueue()
        self._metrics_lock = threading.Lock()
        self._embed_started_at = 0.0
        self._completed_items = 0
        self._retry_count = 0
        self.last_batch_metrics: dict[str, float | int] = {}

    def _read_non_negative_int(self, key: str, env_name: str, default: int) -> int:
        raw = self.model_config.get(key, os.getenv(env_name))
        if raw is None or str(raw).strip() == "":
            return default
        try:
            value = int(raw)
            if value >= 0:
                return value
        except (TypeError, ValueError):
            pass
        self.logger.warning("[嵌入适配] %s=%r 无效，使用默认值 %s", key, raw, default)
        return default

    def _read_positive_float(self, key: str, env_name: str, default: float) -> float:
        raw = self.model_config.get(key, os.getenv(env_name))
        if raw is None or str(raw).strip() == "":
            return default
        try:
            value = float(raw)
            if value > 0:
                return value
        except (TypeError, ValueError):
            pass
        self.logger.warning("[嵌入适配] %s=%r 无效，使用默认值 %s", key, raw, default)
        return default

    def _read_bool(self, key: str, default: bool) -> bool:
        raw = self.model_config.get(key)
        if raw is None:
            return default
        if isinstance(raw, bool):
            return raw
        normalized = str(raw).strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
        self.logger.warning("[嵌入适配] %s=%r 无效，使用默认值 %s", key, raw, default)
        return default

    def _call_text_embedding(self, text_embedding, **kwargs):
        """调用 SDK，并确保 ``request_timeout`` 真正进入 HTTP 层。"""
        call_kwargs = {**kwargs, "request_timeout": self.request_timeout}
        if not self.short_connection:
            return text_embedding.call(**call_kwargs)
        with requests.Session() as session:
            return text_embedding.call(**call_kwargs, session=session)

    def _reset_shared_session_after_transport_error(self) -> None:
        if self.short_connection:
            return
        try:
            from dashscope.api_entities.http_request import close_shared_sync_session

            close_shared_sync_session()
            self.logger.warning("[嵌入适配] 检测到嵌入传输异常，已重置 DashScope 同步连接池")
        except Exception as exc:  # pragma: no cover - 兼容旧版 SDK
            self.logger.debug("[嵌入适配] 重置 DashScope 同步连接池失败: %s", exc)

    def _read_positive_int_env(self, name: str, default: int) -> int:
        raw = os.getenv(name)
        if raw is None or not raw.strip():
            return default
        try:
            value = int(raw)
            if value > 0:
                return value
        except ValueError:
            pass
        self.logger.warning("[嵌入适配] %s=%r 无效，使用默认值 %s", name, raw, default)
        return default

    def _read_positive_float_env(self, name: str, default: float) -> float:
        raw = os.getenv(name)
        if raw is None or not raw.strip():
            return default
        try:
            value = float(raw)
            if value > 0:
                return value
        except ValueError:
            pass
        self.logger.warning("[嵌入适配] %s=%r 无效，使用默认值 %s", name, raw, default)
        return default

    def _wait_for_request_slot(self) -> None:
        """以最小启动间隔平滑请求；睡眠不占用锁。间隔由 AIMD 有效 RPS 实时派生。"""
        while True:
            with self._req_time_lock:
                wait_seconds = (1.0 / self._effective_rps) - (time.monotonic() - self._last_req_time)
                if wait_seconds <= 0:
                    self._last_req_time = time.monotonic()
                    return
            time.sleep(wait_seconds)

    def _decrease_rps(self) -> None:
        """AIMD 乘性减少：429 后有效 RPS 减半（下限 _min_rps），成功连击清零。"""
        if not self.aimd_enabled:
            return
        with self._req_time_lock:
            self._effective_rps = max(self._min_rps, self._effective_rps / 2.0)
            self._consecutive_ok = 0
            rps = self._effective_rps
        self.logger.info("[嵌入适配] AIMD 降速 有效RPS=%.1f", rps)

    def _note_batch_success(self) -> None:
        """AIMD 加性增加：连续成功 _aimd_ok_step 批回升 0.5 RPS（上限为配置值）。"""
        if not self.aimd_enabled:
            return
        with self._req_time_lock:
            self._consecutive_ok += 1
            if self._consecutive_ok < self._aimd_ok_step:
                return
            self._consecutive_ok = 0
            if self._effective_rps < self._configured_rps:
                self._effective_rps = min(self._configured_rps, self._effective_rps + 0.5)

    def _reset_metrics(self) -> None:
        with self._metrics_lock:
            self._embed_started_at = time.monotonic()
            self._completed_items = 0
            self._retry_count = 0
            self.last_batch_metrics = {}

    def _record_retry(self) -> None:
        with self._metrics_lock:
            self._retry_count += 1

    def _record_completed_batch(self, batch_size: int, batch_latency_ms: float, total: int) -> None:
        with self._metrics_lock:
            self._completed_items += batch_size
            elapsed_ms = max((time.monotonic() - self._embed_started_at) * 1000, 1.0)
            throughput = self._completed_items / (elapsed_ms / 1000)
            remaining = max(total - self._completed_items, 0)
            self.last_batch_metrics = {
                "batch_latency_ms": round(batch_latency_ms, 1),
                "elapsed_ms": round(elapsed_ms, 1),
                "throughput_per_second": round(throughput, 2),
                "eta_seconds": round(remaining / throughput, 1) if throughput else 0,
                "retry_count": self._retry_count,
                "concurrency": self.concurrent_threads,
            }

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

    def _embed_impl(self, text: str, dimension: int) -> list[float]:
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化：请到「凭据库」创建厂商为 alibaba_cloud 的凭据\n"
                "并绑定到本嵌入配置（凭据库是唯一合法密钥源）"
            )

        from dashscope import TextEmbedding

        last_error = None
        delay = self.retry_delay

        for attempt in range(self.max_retries + 1):
            try:
                result = self._call_text_embedding(
                    TextEmbedding,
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
                            "  1. 凭据库中的阿里云（DashScope）凭据是否正确绑定到本配置\n"
                            "  2. 凭据的 API Key 是否有效（可在阿里云控制台查看）"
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
                    self._reset_shared_session_after_transport_error()
                    self.logger.warning(
                        f"网络错误（{type(e).__name__}），{delay}秒后重试（第 {attempt + 1}/{self.max_retries} 次）: {e!s}"
                    )
                    time.sleep(delay)
                    delay *= self.retry_backoff
                    continue
                else:
                    if attempt < self.max_retries:
                        raise
                    else:
                        self.logger.error("[嵌入适配] 达到最大重试次数，嵌入失败 错误=%s", e)
                        raise ValueError(f"生成向量嵌入失败（已重试 {self.max_retries} 次）: {e!s}") from None

        if last_error:
            raise ValueError(f"生成向量嵌入失败: {last_error!s}")
        else:
            raise ValueError("生成向量嵌入失败：未知错误")

    def _get_retry_after(self, response) -> float | None:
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
        self, batch: list[str], batch_index: int, dimension: int
    ) -> list[list[float]]:
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化：请到「凭据库」创建厂商为 alibaba_cloud 的凭据\n"
                "并绑定到本嵌入配置（凭据库是唯一合法密钥源）"
            )

        from dashscope import TextEmbedding

        batch_num = batch_index + 1
        delay = self.retry_delay

        for attempt in range(self.max_retries + 1):
            # P0: 若全局背压激活则等待恢复
            if not self._rl_event.is_set():
                self.logger.debug("[嵌入适配] 批次 %d 等待全局限流恢复", batch_num)
                if not self._rl_event.wait(timeout=self.max_rate_limit_wait):
                    raise TimeoutError(
                        f"批次 {batch_num} 等待全局限流恢复超过 {self.max_rate_limit_wait:.1f}s"
                    )

            # P1: 全局最小请求间隔，平滑 RPS 防秒级突发。
            self._wait_for_request_slot()

            try:
                response = self._call_text_embedding(
                    TextEmbedding,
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

                    self._note_batch_success()
                    return batch_embeddings
                else:
                    error_msg = f"Alibaba Cloud API 批量调用失败（批次 {batch_num}，状态码 {response.status_code}）: {response.message}"
                    if response.status_code == 401:
                        self.logger.error(error_msg)
                        raise ValueError(error_msg)

                    if response.status_code == 429 and attempt < self.max_retries:
                        self._record_retry()
                        # AIMD：撞 429 即乘性降速，恢复后从更低速率重新爬坡
                        self._decrease_rps()
                        # P2: 优先使用服务端 Retry-After
                        retry_after = self._get_retry_after(response)
                        msg = (getattr(response, "message", "") or "").lower()
                        is_tpm = "quota" in msg or "tpm" in msg or "allocated" in msg
                        if retry_after:
                            wait_seconds = min(retry_after, self.max_rate_limit_wait) + random.uniform(0, 2)
                            reason = "retry_after"
                        else:
                            # 按错误信息区分 TPM（60s 窗口）与 RPS（1s 窗口）
                            base_wait = self.rate_limit_wait_tpm if is_tpm else self.rate_limit_wait_rps
                            wait_seconds = base_wait + random.uniform(0, 2)
                            reason = "tpm" if is_tpm else "rps"
                        # P0: 首个触发 429 的 worker 拿锁并负责全局等待
                        acquired = False
                        with self._rl_lock:
                            if self._rl_event.is_set():
                                self._rl_event.clear()
                                acquired = True
                        if acquired:
                            self.logger.warning(
                                "[嵌入适配] 批次 %d 触发限流(429)，全局暂停 %.1f 秒（第 %d/%d 次）",
                                batch_num, wait_seconds, attempt + 1, self.max_retries,
                            )
                            # 通知入队：由 embed_batch_stream 以哨兵元组透传上层
                            self._rl_notice_queue.put({
                                "wait_seconds": round(wait_seconds, 1),
                                "batch": batch_num,
                                "reason": reason,
                            })
                            try:
                                time.sleep(wait_seconds)
                            finally:
                                # 即使线程收到进程关闭等 BaseException，也不能永久
                                # 留下 clear 状态让其余批次无限等待。
                                self._rl_event.set()
                        else:
                            # 其他 worker 已在处理背压，等待恢复即可
                            self.logger.warning("[嵌入适配] 批次 %d 等待其他 worker 完成限流恢复", batch_num)
                            if not self._rl_event.wait(timeout=self.max_rate_limit_wait):
                                raise TimeoutError(
                                    f"批次 {batch_num} 等待其他 worker 限流恢复超时"
                                )
                        continue

                    is_retryable_status = response.status_code >= 500
                    if is_retryable_status and attempt < self.max_retries:
                        self._record_retry()
                        # 5xx：指数退避 + jitter
                        wait_seconds = delay + random.uniform(0, delay * 0.25)
                        self.logger.warning(
                            "[嵌入适配] 批次 %d 服务端异常(状态码=%d)，%.1f秒后重试（第 %d/%d 次）",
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
                    self._reset_shared_session_after_transport_error()
                    self._record_retry()
                    wait_seconds = delay + random.uniform(0, delay * 0.25)
                    self.logger.warning(
                        "[嵌入适配] 批次 %d 网络错误(%s)，%.1f秒后重试（第 %d/%d 次）: %s",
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
                        self.logger.error("[嵌入适配] 批次 %s 达到最大重试次数，批量嵌入失败 错误=%s", batch_num, e)
                        raise ValueError(f"批量生成向量嵌入失败（批次 {batch_num}，已重试 {self.max_retries} 次）: {e!s}") from None

        raise ValueError(f"批次 {batch_num} 处理失败：未知错误")

    def embed_batch(self, texts: list[str], dimension: int) -> list[list[float]]:
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化：请到「凭据库」创建厂商为 alibaba_cloud 的凭据\n"
                "并绑定到本嵌入配置（凭据库是唯一合法密钥源）"
            )

        if not texts:
            return []

        # 使用 embed_batch_stream 实现，减少重复逻辑
        all_embeddings = [None] * len(texts)
        for start, _end, payload in self.embed_batch_stream(texts, dimension):
            if isinstance(payload, dict):
                continue  # 限流通知哨兵，非向量子批
            for i, emb in enumerate(payload):
                all_embeddings[start + i] = emb

        return all_embeddings

    def embed_batch_stream(
        self, texts: list[str], dimension: int
    ) -> Iterator[tuple[int, int, list[list[float]] | dict]]:
        """子批粒度流式嵌入：按 as_completed 乱序到达推进度。

        正常载荷为 ``(start, end, embeddings)``；限流暂停时额外以哨兵元组
        ``(-1, -1, {wait_seconds, batch, reason})`` 透传通知，消费方按 dict
        载荷识别并跳过计数。
        """
        if not self.client:
            raise RuntimeError(
                "Alibaba Cloud 客户端未初始化：请到「凭据库」创建厂商为 alibaba_cloud 的凭据\n"
                "并绑定到本嵌入配置（凭据库是唯一合法密钥源）"
            )

        if not texts:
            return

        self._reset_metrics()
        # 清空上一轮残留的限流通知
        while True:
            try:
                self._rl_notice_queue.get_nowait()
            except queue.Empty:
                break

        def sub_batches() -> Iterator[tuple[int, int, int, list[str]]]:
            for batch_index, start in enumerate(range(0, len(texts), self.api_batch_size)):
                end = min(start + self.api_batch_size, len(texts))
                yield start, end, batch_index, texts[start:end]

        def process_with_latency(batch: list[str], batch_index: int) -> tuple[list[list[float]], float]:
            started_at = time.monotonic()
            embeddings = self._process_single_batch(batch, batch_index, dimension)
            return embeddings, (time.monotonic() - started_at) * 1000

        batch_iter = iter(sub_batches())
        with ThreadPoolExecutor(max_workers=self.concurrent_threads) as executor:
            pending: dict[Future, tuple[int, int]] = {}

            def submit_next() -> bool:
                try:
                    start, end, batch_index, batch = next(batch_iter)
                except StopIteration:
                    return False
                future = executor.submit(process_with_latency, batch, batch_index)
                pending[future] = (start, end)
                return True

            for _ in range(self.concurrent_threads):
                if not submit_next():
                    break

            while pending:
                # 带超时等待：全局限流暂停期间无子批完成，超时醒来排空通知队列
                done, _ = wait(pending, timeout=1.0, return_when=FIRST_COMPLETED)
                while True:
                    try:
                        yield -1, -1, self._rl_notice_queue.get_nowait()
                    except queue.Empty:
                        break
                for future in done:
                    start, end = pending.pop(future)
                    try:
                        embeddings, batch_latency_ms = future.result()
                    except Exception as e:
                        self.logger.error("[嵌入适配] 子批 [%s:%s] 处理失败 错误=%s", start, end, e)
                        raise
                    self._record_completed_batch(end - start, batch_latency_ms, len(texts))
                    submit_next()
                    yield start, end, embeddings
