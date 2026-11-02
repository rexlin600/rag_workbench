"""后台任务设置：worker 并发 / 轮询 / 评测预算。

消费方（ingest / benchmark worker、graph 抽取、评测执行、eval_runner）
的运行参数统一在这里；接口约定：大写常量在进程 import 时固化，小写函数
每次调用现读环境变量（测试需要 monkeypatch.setenv 运行时覆盖的参数用
函数形态，如 ``eval_qa_concurrency``）。
"""

import logging as _logging
import os

_logger = _logging.getLogger(__name__)

# ─── 图谱抽取（worker 并发窗口 + 限流退避）───────────────────────────────────

# 图谱抽取并发窗口数：纯 IO 等待型任务，上限受 LLM 供应商有效并发约束；
# 超额请求由 429 指数退避兜底，只会拖慢不会打挂。sweep 实测：4/8/16/32 → 259/137/134/133s，
# 拐点在 8，16/32 持平属平台侧排队压并发，加并发零收益
GRAPH_EXTRACT_CONCURRENCY = int(os.getenv("GRAPH_EXTRACT_CONCURRENCY", "8"))
# 限流退避重试次数（2/4/8/16/30s 指数退避）
GRAPH_EXTRACT_RATE_RETRIES = int(os.getenv("GRAPH_EXTRACT_RATE_RETRIES", "5"))

# ─── worker 轮询（ingest / benchmark 出进程 worker 的队列轮询间隔）──────────

GRAPH_WORKER_POLL_INTERVAL = float(os.getenv("GRAPH_WORKER_POLL_INTERVAL", "2"))
EVAL_WORKER_POLL_INTERVAL = float(os.getenv("EVAL_WORKER_POLL_INTERVAL", "2"))

# ─── 评测预算（评测执行的单题/单指标开销上限）────────────────────────────────

# 单题 QA 执行与评分的超时预算（秒）
EVAL_QA_ITEM_TIMEOUT = int(os.getenv("EVAL_QA_ITEM_TIMEOUT", "500"))
EVAL_QA_ATTEMPT_TIMEOUT = float(os.getenv("EVAL_QA_ATTEMPT_TIMEOUT", "240"))
EVAL_QA_MAX_ATTEMPTS = int(os.getenv("EVAL_QA_MAX_ATTEMPTS", "2"))
EVAL_QA_RETRY_DELAY = float(os.getenv("EVAL_QA_RETRY_DELAY", "1"))
EVAL_SCORE_ITEM_TIMEOUT = float(os.getenv("EVAL_SCORE_ITEM_TIMEOUT", "360"))
# RAGAS：单指标预算（秒）与上下文截断
RAGAS_TIMEOUT = int(os.getenv("RAGAS_TIMEOUT", "300"))
RAGAS_MAX_CONTEXTS = int(os.getenv("EVAL_RAGAS_MAX_CONTEXTS", "8"))
# RAGAS SDK 层重试；缺失指标另由评分服务以全新沙箱定向重试一次
RAGAS_MAX_RETRIES = int(os.getenv("RAGAS_MAX_RETRIES", "0"))
# 结构化输出上限：默认 None（交模型服务端决定）；固定值会截断长答案的
# statements/verdict JSON，只有供应商强制要求时才配置正整数
_raw_ragas_max_tokens = os.getenv("RAGAS_MAX_TOKENS")
try:
    RAGAS_MAX_TOKENS: int | None = (
        max(256, int(_raw_ragas_max_tokens)) if _raw_ragas_max_tokens else None
    )
except ValueError:
    RAGAS_MAX_TOKENS = None
# ContextPrecision 逐上下文 Judge 的证据抽样条数与并发
EVAL_RAGAS_PRECISION_CONTEXTS = int(os.getenv("EVAL_RAGAS_PRECISION_CONTEXTS", "2"))

# ─── 评测并发 / 熔断 / DB 连接池 ─────────────────────────────────────────────

EVAL_QA_ERROR_RATE_THRESHOLD = float(os.getenv("EVAL_QA_ERROR_RATE_THRESHOLD", "0.2"))
# 评测线程专属池：QA 会话在整个问答链路期间持续占用连接，容量需 ≥ QA 并发
# + 评分 worker 数 + 余量，否则触发 QueuePool limit reached
EVAL_DB_POOL_SIZE = int(os.getenv("EVAL_DB_POOL_SIZE", "30"))
EVAL_DB_MAX_OVERFLOW = int(os.getenv("EVAL_DB_MAX_OVERFLOW", "20"))
EVAL_DB_POOL_TIMEOUT = int(os.getenv("EVAL_DB_POOL_TIMEOUT", "60"))

# ─── 评测 HTTP 客户端（eval_runner → core 回打）────────────────────────────

EVAL_CORE_BASE_URL = os.getenv("EVAL_CORE_BASE_URL", "http://127.0.0.1:18080")
EVAL_QA_HTTP_TIMEOUT = float(os.getenv("EVAL_QA_HTTP_TIMEOUT", "500"))
EVAL_EXECUTION_MODE = (os.getenv("EVAL__EXECUTION") or "http").strip().lower()


def _runtime_positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    try:
        return max(1, int(raw)) if raw is not None and raw.strip() else default
    except ValueError:
        _logger.warning("[settings.jobs] %s=%r 非法，使用默认值 %d", name, raw, default)
        return default


def eval_qa_concurrency() -> int:
    """QA 阶段并发（运行时读 env；上限钳制由消费方负责）。"""
    return _runtime_positive_int("EVAL_QA_CONCURRENCY", 4)


def eval_score_concurrency() -> int:
    """RAGAS 评分阶段并发（运行时读 env；上限钳制由消费方负责）。"""
    return _runtime_positive_int("EVAL_SCORE_CONCURRENCY", 2)


def ragas_timeout() -> int:
    """RAGAS 单指标预算（秒），运行时读 env。"""
    return _runtime_positive_int("RAGAS_TIMEOUT", 300)


def eval_ragas_context_precision_concurrency() -> int:
    """ContextPrecision 并发（运行时读 env；上限钳制由消费方负责）。"""
    return _runtime_positive_int("EVAL_RAGAS_CONTEXT_PRECISION_CONCURRENCY", 2)
