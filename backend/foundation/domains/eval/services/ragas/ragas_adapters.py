"""
RAGAS 适配层

将项目内部 LLM/Embedding 引擎桥接到 RAGAS 0.2.x 所需的
LangchainLLMWrapper / LangchainEmbeddingsWrapper 接口，不修改任何现有引擎代码。
"""

from __future__ import annotations

import os
from types import MethodType
from typing import Any, List

from langchain_core.embeddings import Embeddings

from foundation.domains.eval.services.ragas.compat import ensure_ragas_importable

ensure_ragas_importable()  # 必须先于 ragas 导入（langchain-community vertexai 兼容）

from ragas.embeddings import LangchainEmbeddingsWrapper  # noqa: E402
from ragas.llms import LangchainLLMWrapper  # noqa: E402

from foundation.infra.rate_limit import get_process_semaphore_pool  # noqa: E402
from foundation.engine.embed.base import BaseEmbeddingStrategy  # noqa: E402
from foundation.engine.embed.query_executor import run_query_embedding  # noqa: E402
from foundation.engine.llm.factory import _get_or_build_chat_model  # noqa: E402

# RAGAS 评分任务不需要 thinking 模式，且需要足够的 max_tokens 以完整输出评分结果。
#
# thinking 参数键名（两大厂商格式，需分别显式关闭，而非仅删除——见 _RagasLLMConfig 说明）：
#   Alibaba/Qwen:         enable_thinking, thinking_budget
#   DeepSeek/ZhipuAI/豆包: thinking（对象格式 {"type": "enabled"/"disabled"}）
_THINKING_PARAM_KEYS = frozenset({"enable_thinking", "thinking_budget", "thinking"})
_ALIBABA_THINKING_PROVIDERS = frozenset({"alibaba", "aliyun", "dashscope", "qwen", "tongyi"})
_THINKING_OBJECT_PROVIDERS = frozenset({"deepseek", "zhipuai", "zhipu_ai", "doubao", "bytedance"})

# RAGAS 的输出是 statements / verdict 等结构化 JSON，Faithfulness 会随答案
# statement 数量增长。固定 2048/4096 会截断合法 JSON，并被 RAGAS 转成 NaN，
# 最终表现为「缺少忠实度」。默认不限制输出，墙钟上限由评分沙箱负责；如供应商
# 必须显式给出上限，可通过 RAGAS_MAX_TOKENS 配置，不再做隐藏截断或硬钳制。
#
# Judge 参数唯一入口：问答编排 → 工具配置 → 评测 LLM 分区的 llm_parameters。
# 评分链不做任何隐藏参数改写（无温度收敛、无环境变量覆盖）：
# 未覆盖的参数沿用模型 default_parameters，显式覆盖的参数原样生效。
_ragas_max_tokens_env = os.getenv("RAGAS_MAX_TOKENS")
try:
    _RAGAS_MAX_TOKENS: "int | None" = (
        max(256, int(_ragas_max_tokens_env)) if _ragas_max_tokens_env else None
    )
except ValueError:
    _RAGAS_MAX_TOKENS = None


def _attach_async_provider_limiter(chat_model: Any, provider: str) -> Any:
    """对 LangChain 每个实际异步 HTTP 请求加进程级 Provider 槽位。

    RAGAS 会把 ``n=3`` 展开成三个 prompt，并由 ``BaseChatModel.agenerate``
    内部并发调用 ``_agenerate_with_cache``。在 evaluate 外层限流只能限制题数，
    无法限制这三个真实请求；因此在该请求边界包装，并保持模型原始类型和属性，
    避免 RunnableBinding 与 RAGAS 的属性访问不兼容。
    """
    if getattr(chat_model, "_ragwb_provider_limited", False):
        return chat_model
    original = getattr(chat_model, "_agenerate_with_cache", None)
    if original is None:
        return chat_model
    pool = get_process_semaphore_pool()

    async def _limited(_self, *args, **kwargs):
        async with pool.acquire(provider, "llm"):
            return await original(*args, **kwargs)

    object.__setattr__(
        chat_model,
        "_agenerate_with_cache",
        MethodType(_limited, chat_model),
    )
    object.__setattr__(chat_model, "_ragwb_provider_limited", True)
    return chat_model


class _RagasLLMConfig:
    """RAGAS 专用 LLMConfig 代理，同时处理三个问题：
    1. 显式关闭 thinking 参数（而非仅删除键），防止 DashScope 400 错误
    2. 在 default_parameters 中注入足够大的 max_tokens，防止输出被截断
    3. （配合 build_ragas_llm 的 bypass_n=True）避免 answer_relevancy 等指标
       以 n>1 单请求方式触发 "n must be 1 when enable_thinking is true"

    使用代理模式而非修改原始对象，避免影响主链路 LLM 行为。
    _get_or_build_chat_model 的 _cache_key 包含这两个字段，因此会为 RAGAS
    建立独立的缓存 entry，与主链路 ChatModel 实例完全隔离。

    注意：不使用 chat_model.bind(max_tokens=N)，因为 .bind() 返回
    _ChatModelBinding（RunnableBinding），RAGAS 内部直接访问 .temperature
    等属性时会报 ValueError("_ChatModelBinding" object has no field "temperature")。
    通过代理修改 default_parameters 让工厂直接构建带高 max_tokens 的原始 ChatModel，
    规避该问题。

    关于 thinking 参数为何"显式关闭"而非"直接删除"：
    部分 Qwen3 系列模型在 DashScope 上服务端默认 enable_thinking=true（混合思考模式），
    删除该键并不等于关闭思考，模型仍会按默认值开启思考。而 RAGAS 的
    answer_relevancy 等指标会用 n=self.strictness（默认 3）向底层
    ChatOpenAI 发起单次 n>1 请求（因为 ragas 判定 ChatOpenAI 兼容 "多候选生成"，
    见 ragas.llms.base.is_multiple_completion_supported），DashScope 在
    enable_thinking=true 时不支持 n>1，从而报 400。RAGAS 评分任务本身也不需要
    thinking 模式（不需要推理过程，只需要稳定的判分结果），因此直接强制关闭。
    """

    def __init__(
        self,
        original: Any,
        ragas_max_tokens: "int | None" = _RAGAS_MAX_TOKENS,
        param_overrides: "dict | None" = None,
        request_timeout: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        self._original = original
        # 阿里主问答链为流式体验启用 incremental_output；RAGAS 是非流式、
        # Pydantic 结构化判分，不应携带该流式增量参数。由 LLM 工厂读取此标记，
        # 只影响本代理生成的独立 Judge 客户端。
        self.disable_incremental_output = True
        # ``LangchainLLMWrapper.set_run_config`` 在模型创建后才写
        # ``chat_model.request_timeout``；这不会回写已构造 httpx/OpenAI 客户端的
        # 实际超时与 SDK 重试。RAGAS 沙箱必须在创建客户端时就钉死这两个值，
        # 否则一次请求仍会沿用主链路 90s×重试，题级预算形同虚设。
        self.request_timeout_override = request_timeout
        self.max_retries_override = max_retries

        # 1. 显式关闭 thinking（按厂商约定的键名强制置为"禁用"状态，而非仅删除）。
        #    仅对已知支持 thinking 参数的厂商注入对应键，避免给不认识该字段的
        #    厂商（OpenAI/Azure 等）传入未知 extra_body 字段引发新的 400。
        raw_extra: dict = dict(original.provider_extra or {})
        self._clean_extra: dict = {
            k: v for k, v in raw_extra.items()
            if k not in _THINKING_PARAM_KEYS
        }
        provider_lower = (getattr(original, "provider", "") or "").lower()
        if provider_lower in _ALIBABA_THINKING_PROVIDERS:
            # enable_thinking=false 才能真正关闭；不传等同于模型自身默认值，
            # 部分 Qwen3 模型服务端默认值为 true
            self._clean_extra["enable_thinking"] = False
        elif provider_lower in _THINKING_OBJECT_PROVIDERS:
            self._clean_extra["thinking"] = {"type": "disabled"}

        # 2. 处理 max_tokens：
        #    - RAGAS_MAX_TOKENS 有值 → 使用显式值
        #    - 未设置 → 删除模型默认 max_tokens，让服务端按模型能力完整生成
        # 父进程沙箱仍会按 EVAL_SCORE_ITEM_TIMEOUT 硬终止，不会无限占用 worker。
        # 参数合并顺序：模型 default_parameters < 评测 LLM 分区覆盖（param_overrides）。
        # 评分链不做任何其他改写（无温度收敛、无环境变量覆盖），
        # 未覆盖参数原样沿用模型 default_parameters。
        # param_overrides 兼容两种形状（与 QA 链 _sanitize_llm_parameters 一致）：
        #   双层 {"default_parameters": {...}, "provider_extra": {...}}
        #   平铺 {"temperature": 0, ...}（直接视为 default_parameters 级覆盖）
        raw_params: dict = dict(original.default_parameters or {})
        overrides = dict(param_overrides or {})
        extra_overrides: dict = {}
        if "default_parameters" in overrides or "provider_extra" in overrides:
            extra_overrides = {
                k: v for k, v in dict(overrides.pop("provider_extra", None) or {}).items()
                if k not in _THINKING_PARAM_KEYS
            }
            dp = dict(overrides.pop("default_parameters", None) or {})
            overrides = {**dp, **overrides}
        raw_params.update(overrides)
        self._clean_extra.update(extra_overrides)
        if ragas_max_tokens is None:
            raw_params.pop("max_tokens", None)
        else:
            raw_params["max_tokens"] = ragas_max_tokens
        self._ragas_params: dict = raw_params

    def __getattr__(self, name: str) -> Any:
        if name == "provider_extra":
            return self._clean_extra
        if name == "default_parameters":
            return self._ragas_params
        return getattr(self._original, name)


class StrategyEmbeddingsAdapter(Embeddings):
    """将 BaseEmbeddingStrategy 包装为 langchain_core Embeddings 接口。
    同步方法用于向后兼容；异步方法走隔离的有界查询嵌入执行器。
    """

    def __init__(self, strategy: BaseEmbeddingStrategy, dimension: int) -> None:
        self._strategy = strategy
        self._dim = dimension

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._strategy.embed_batch(texts, self._dim)

    def embed_query(self, text: str) -> List[float]:
        return self._strategy.embed(text, self._dim)

    async def aembed_documents(self, texts: List[str]) -> List[List[float]]:
        return await run_query_embedding(
            self._strategy.embed_batch,
            texts,
            self._dim,
            provider=self._strategy.provider,
        )

    async def aembed_query(self, text: str) -> List[float]:
        return await run_query_embedding(
            self._strategy.embed,
            text,
            self._dim,
            provider=self._strategy.provider,
        )


def build_ragas_llm(
    llm_config,
    param_overrides: "dict | None" = None,
    *,
    request_timeout: float | None = None,
    max_retries: int | None = 0,
) -> LangchainLLMWrapper:
    """根据 LLMConfig（或兼容 duck-type 对象）构建 RAGAS LLM 包装器。

    通过 _RagasLLMConfig 代理同时解决两个问题：
      1. 显式关闭 thinking 参数 → 避免 DashScope 400
      2. 注入高 max_tokens → 避免 LLMDidNotFinishException
    参数唯一入口：param_overrides（来自问答编排「评测 LLM」分区的快照），
    原样合并进模型 default_parameters，评分链不做其他任何参数改写。
    返回原始 ChatModel 实例（非 RunnableBinding），RAGAS 可正常访问其属性。

    bypass_n=True：项目内所有 provider 统一走 ChatOpenAIExtended（OpenAI 兼容协议），
    因此 ragas.llms.base.is_multiple_completion_supported() 对任意 provider 都判定为
    "支持多候选生成"，导致 answer_relevancy 等指标以 n=self.strictness（默认 3）向底层
    模型发起单次 n>1 请求。这在 DashScope 思考模型上会报 "n must be 1 when
    enable_thinking is true"（即便已显式关闭 thinking，仍建议保留本开关作为兜底，
    因为部分 provider/模型本身就不支持 n>1）。bypass_n=True 会让 RAGAS 改为拆成 n 次
    独立的 n=1 请求（LangchainLLMWrapper.generate_text 的 else 分支），结果等价，
    仅多几次请求耗时，兼容性更好。
    """
    ragas_config = _RagasLLMConfig(
        llm_config,
        param_overrides=param_overrides,
        request_timeout=request_timeout,
        max_retries=max_retries,
    )
    # 评测 worker 的每个 run 都有独立 event loop；禁止跨 loop 复用 httpx 客户端。
    chat_model = _get_or_build_chat_model(ragas_config, fresh=True)
    _attach_async_provider_limiter(chat_model, ragas_config.provider)
    return LangchainLLMWrapper(chat_model, bypass_n=True)


def build_ragas_embeddings(
    strategy: BaseEmbeddingStrategy,
    dimension: int,
) -> LangchainEmbeddingsWrapper:
    """根据 BaseEmbeddingStrategy 构建 RAGAS embedding 包装器。"""
    adapter = StrategyEmbeddingsAdapter(strategy, dimension)
    return LangchainEmbeddingsWrapper(adapter)
