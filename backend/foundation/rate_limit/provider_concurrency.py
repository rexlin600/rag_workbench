"""
Provider-Aware 并发限制配置

并发数推算依据（默认付费层，保守取值）：
  并发数 ≈ RPM / 60 × 平均响应秒数 × 0.7（安全系数）

官方文档来源：
  - Alibaba DashScope:  https://help.aliyun.com/zh/model-studio/developer-reference/rate-limits
  - DeepSeek:           https://platform.deepseek.com/api-docs/zh-cn/quick_start/pricing
  - Bytedance ARK:      https://www.volcengine.com/docs/82379/1263482
  - ZhipuAI:            https://open.bigmodel.cn/pricing
  - OpenAI:             https://platform.openai.com/docs/guides/rate-limits
  - Anthropic:          https://docs.anthropic.com/en/api/rate-limits
  - Baidu Qianfan:      https://cloud.baidu.com/doc/WENXINWORKSHOP/s/Wlpn42e84
  - Mistral:            https://docs.mistral.ai/getting-started/models/models_overview/
  - ZhipuAI Embedding:  https://open.bigmodel.cn/dev/api/vector/embedding-3
  - DashScope Embedding:https://help.aliyun.com/zh/model-studio/developer-reference/text-embedding-synchronous-interface

环境变量覆盖格式（优先级最高）：
  LLM_CONCURRENCY_ALIBABA=8
  EMBED_CONCURRENCY_ZHIPUAI=8
  RERANK_CONCURRENCY_ALIBABA=10

call_type 取值：llm | embed | rerank
"""

from __future__ import annotations

import asyncio
import os
import threading
from typing import Dict

# provider_lower → {llm, embed, rerank}
# 0 = 该 provider 不提供此类接口，跳过限流
_DEFAULT_CONCURRENCY: Dict[str, Dict[str, int]] = {
    # Alibaba DashScope（百炼）
    # qwen3.6-plus / qwen3.6-flash：RPM=30,000、TPM=10,000,000（2025 年 DashScope 标准配额）
    # 安全并发推算（取 RPM 和 TPM 两者较小值）：
    #   RPM 维度：30,000 RPM ÷ 60s × 平均响应 3s × 0.7 安全系数 ≈ 1,050（RPM 不是瓶颈）
    #   TPM 维度：10,000,000 TPM ÷ 60s ÷ 2,500 tokens/call × 3s × 0.3 安全系数 ≈ 20
    # → 取 20（同时考虑聊天/检索/评测等多业务共享同一 API Key 的余量）
    # text-embedding-v3：RPM=1,000 ÷ 60 × 0.2s × 0.7 ≈ 2; 保守取 5（批量接口单次多条）
    # rerank：单次较慢（~0.5s），RPM=500 ÷ 60 × 0.5s × 0.7 ≈ 3; 取 5
    # 如需细调，用环境变量覆盖：LLM_CONCURRENCY_ALIBABA=N / EMBED_CONCURRENCY_ALIBABA=N
    "alibaba":   {"llm": 20, "embed": 5, "rerank": 5},
    "aliyun":    {"llm": 20, "embed": 5, "rerank": 5},
    "dashscope": {"llm": 20, "embed": 5, "rerank": 5},
    "qwen":      {"llm": 20, "embed": 5, "rerank": 5},
    "tongyi":    {"llm": 20, "embed": 5, "rerank": 5},

    # DeepSeek
    # deepseek-chat 60 RPM (~2-4s/call) → 3 并发
    # deepseek-reasoner 20 RPM (慢推理 ~5-15s) → 2 并发
    "deepseek": {"llm": 3, "embed": 0, "rerank": 0},

    # Bytedance ARK (豆包)
    # 默认每端点 60 QPM → 5 并发
    "bytedance": {"llm": 5, "embed": 0, "rerank": 0},
    "volc":      {"llm": 5, "embed": 0, "rerank": 0},
    "doubao":    {"llm": 5, "embed": 0, "rerank": 0},
    "ark":       {"llm": 5, "embed": 0, "rerank": 0},

    # ZhipuAI (智谱 BigModel)
    # GLM-4: 60 RPM(免费)/更高(付费)；GLM-4-Flash: 300 RPM
    # embedding-3: 单批 64 条，官方建议并发 ≤ 10
    # rerank: 独立限速接口，保守取 3
    "zhipuai":  {"llm": 5, "embed": 5, "rerank": 3},
    "bigmodel": {"llm": 5, "embed": 5, "rerank": 3},
    "z.ai":     {"llm": 5, "embed": 5, "rerank": 3},
    "zhipu_ai": {"llm": 5, "embed": 5, "rerank": 3},

    # OpenAI
    # Tier1: 500 RPM；text-embedding-3: 3000 RPM → 并发宽松
    "openai": {"llm": 10, "embed": 10, "rerank": 0},

    # Anthropic
    # Tier1: 50 RPM (~3-8s/call) → 5 并发
    "anthropic": {"llm": 5, "embed": 0, "rerank": 0},
    "claude":    {"llm": 5, "embed": 0, "rerank": 0},

    # Baidu Qianfan (百度千帆)
    # ERNIE 系列 60 QPM → 3 并发
    "baidu":   {"llm": 3, "embed": 3, "rerank": 0},
    "qianfan": {"llm": 3, "embed": 3, "rerank": 0},

    # Mistral
    # Free tier 1 RPM; Pay ~100 RPM → 5 并发
    "mistral": {"llm": 5, "embed": 5, "rerank": 0},

    # Cohere
    "cohere": {"llm": 5, "embed": 5, "rerank": 5},

    # 本地 / HuggingFace（无 API 限制，受 CPU/GPU 约束）
    "huggingface": {"llm": 16, "embed": 16, "rerank": 8},
    "local":       {"llm": 16, "embed": 16, "rerank": 8},
}

# 未知 provider 的兜底保守值
_FALLBACK_CONCURRENCY: Dict[str, int] = {"llm": 5, "embed": 5, "rerank": 3}

_PROVIDER_ALIASES = {
    "aliyun": "alibaba",
    "dashscope": "alibaba",
    "qwen": "alibaba",
    "tongyi": "alibaba",
    "bigmodel": "zhipuai",
    "z.ai": "zhipuai",
    "zhipu_ai": "zhipuai",
    "claude": "anthropic",
    "qianfan": "baidu",
}


def _canonical_provider(provider: str) -> str:
    normalized = (provider or "unknown").strip().lower()
    return _PROVIDER_ALIASES.get(normalized, normalized)


def get_concurrency_limit(provider: str, call_type: str) -> int:
    """查询指定 provider + 调用类型的并发上限。

    优先级：环境变量 > 内置默认表 > 全局兜底值

    Args:
        provider:  LLM/Embed/Rerank 厂商名（大小写不敏感）
        call_type: "llm" | "embed" | "rerank"

    Returns:
        允许的最大并发协程数（最小为 1）
    """
    # 1. 环境变量覆盖（最高优先级）
    normalized = (provider or "unknown").strip().lower()
    canonical = _canonical_provider(normalized)
    for env_provider in dict.fromkeys((normalized, canonical)):
        env_key = (
            f"{call_type.upper()}_CONCURRENCY_"
            f"{env_provider.upper().replace('.', '_').replace('-', '_')}"
        )
        env_val = os.getenv(env_key)
        if env_val:
            try:
                return max(1, int(env_val))
            except ValueError:
                pass

    # 2. 内置默认表
    defaults = _DEFAULT_CONCURRENCY.get(canonical, {})
    limit = defaults.get(call_type)
    if limit is not None:
        return max(1, limit) if limit > 0 else 1  # 0 表示"不适用"，仍返回 1 作为安全下限

    # 3. 全局兜底
    return _FALLBACK_CONCURRENCY.get(call_type, 5)


class SemaphorePool:
    """按 (provider, call_type) 键管理 asyncio.Semaphore 的轻量池。

    必须在目标 event loop 中实例化，不可跨 loop 共享。
    主链路（FastAPI）和评测线程各持有独立实例。

    用法示例：
        pool = SemaphorePool()
        async with pool.acquire("alibaba", "llm"):
            await llm_call(...)
    """

    def __init__(self) -> None:
        self._sems: Dict[str, asyncio.Semaphore] = {}

    def _key(self, provider: str, call_type: str) -> str:
        return f"{_canonical_provider(provider)}:{call_type}"

    def get_or_create(self, provider: str, call_type: str) -> asyncio.Semaphore:
        """获取或创建对应的 Semaphore（懒创建，线程不安全但 asyncio 单线程安全）。"""
        key = self._key(provider, call_type)
        if key not in self._sems:
            limit = get_concurrency_limit(_canonical_provider(provider), call_type)
            self._sems[key] = asyncio.Semaphore(limit)
        return self._sems[key]

    def acquire(self, provider: str, call_type: str):
        """返回可用于 async with 的 Semaphore 上下文管理器。

        示例：
            async with pool.acquire("alibaba", "llm"):
                ...
        """
        return self.get_or_create(provider, call_type)


class ProcessSemaphoreLease:
    """可手动释放的进程级并发槽，供不可取消的线程任务持有到真实结束。"""

    def __init__(self, semaphore: threading.BoundedSemaphore) -> None:
        self._semaphore = semaphore
        self._acquired = False

    def mark_acquired(self) -> "ProcessSemaphoreLease":
        self._acquired = True
        return self

    def release(self) -> None:
        if self._acquired:
            self._acquired = False
            self._semaphore.release()


class _ProcessSemaphoreContext:
    """将线程 semaphore 暴露为可取消的异步上下文管理器。"""

    def __init__(self, pool: "ProcessSemaphorePool", provider: str, call_type: str) -> None:
        self._pool = pool
        self._provider = provider
        self._call_type = call_type
        self._lease: ProcessSemaphoreLease | None = None

    async def __aenter__(self):
        self._lease = await self._pool.acquire_lease(self._provider, self._call_type)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._lease is not None:
            self._lease.release()
            self._lease = None


class ProcessSemaphorePool:
    """跨线程、跨 event loop 的进程级 Provider 并发池。

    评测 worker 会在多个线程中分别运行事件循环，普通 ``asyncio.Semaphore``
    只能限制单个 run。该池确保同一进程内所有评测 run、在线问答共享供应商额度。
    """

    def __init__(self) -> None:
        self._sems: Dict[str, threading.BoundedSemaphore] = {}
        self._lock = threading.Lock()

    def _key(self, provider: str, call_type: str) -> str:
        return f"{_canonical_provider(provider)}:{call_type}"

    def get_or_create(
        self, provider: str, call_type: str
    ) -> threading.BoundedSemaphore:
        key = self._key(provider, call_type)
        with self._lock:
            semaphore = self._sems.get(key)
            if semaphore is None:
                semaphore = threading.BoundedSemaphore(
                    get_concurrency_limit(_canonical_provider(provider), call_type)
                )
                self._sems[key] = semaphore
            return semaphore

    async def acquire_lease(
        self, provider: str, call_type: str
    ) -> ProcessSemaphoreLease:
        semaphore = self.get_or_create(provider, call_type)
        # 不占用 asyncio 默认线程池；短轮询使等待方可被及时取消。
        while not semaphore.acquire(blocking=False):
            await asyncio.sleep(0.02)
        return ProcessSemaphoreLease(semaphore).mark_acquired()

    def acquire(self, provider: str, call_type: str) -> _ProcessSemaphoreContext:
        return _ProcessSemaphoreContext(self, provider, call_type)


_PROCESS_SEMAPHORE_POOL = ProcessSemaphorePool()


def get_process_semaphore_pool() -> ProcessSemaphorePool:
    return _PROCESS_SEMAPHORE_POOL
