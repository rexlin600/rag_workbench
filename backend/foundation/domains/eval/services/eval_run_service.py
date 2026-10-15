"""
评估运行服务

execute_run() 作为 asyncio background task 执行，采用生产者-消费者流水线：

  QA 协程（生产者）— Provider-Aware Semaphore 限流，答完即落库并入评分队列
  评分 worker（消费者）— 单题 ragas.evaluate()，失败只影响该题

结束后聚合 avg_* / avg_ragas_score。

并发调优环境变量：
  LLM_CONCURRENCY_{PROVIDER}=N  — 覆盖指定厂商的 LLM 并发数（如 LLM_CONCURRENCY_ALIBABA=8）
  EVAL_SCORE_CONCURRENCY=N      — 评分 worker 数（默认取 Judge provider 限流）
  EVAL_DB_POOL_SIZE=30           — 评测线程专属 DB 连接池大小（默认 30）
  EVAL_DB_MAX_OVERFLOW=20        — 评测线程 DB 连接池溢出上限（默认 20）
  EVAL_DB_POOL_TIMEOUT=60        — 评测线程 DB 连接池排队超时秒数（默认 60）
  EVAL_QA_ITEM_TIMEOUT=500       — 单题 QA 超时秒数
  EVAL_QA_ATTEMPT_TIMEOUT=240    — 单次尝试预算，默认给一次重试留出空间
  EVAL_QA_MAX_ATTEMPTS=2         — 单题最大尝试次数
  EVAL_QA_CONCURRENCY=8          — 单个 run 同时执行的 QA 题数
  EVAL_SCORE_ITEM_TIMEOUT=360    — 单题 RAGAS 全部指标的总预算秒数
  EVAL_RAGAS_MAX_CONTEXTS=8      — 单题送入 RAGAS 上下文指标的最多证据数
  EVAL_QA_ERROR_RATE_THRESHOLD=.2 — 超过该 QA 错误率时 run 标记 failed

  连接池容量说明：_ask_one() 中 QA 会话在整个问答链路（含 LLM/检索调用）期间
  持续占用一条连接，因此池容量必须 ≥ QA 并发数（各 provider 上限见
  core/rate_limit/provider_concurrency.py，目前最高 20）+ 评分 worker 数 + 少量
  余量，否则会出现 QueuePool limit reached 报错，进而触发检索服务里的
  "加载嵌入配置失败，使用默认配置" 静默降级，污染评测结果。
  RAGAS_TIMEOUT=300 / RAGAS_MAX_RETRIES=0 — 单个完整指标预算 / SDK 重试次数
"""

from __future__ import annotations

import asyncio
import logging
import math
import random
import re
import time
from collections.abc import Awaitable, Callable, Iterable
from datetime import datetime
from types import SimpleNamespace
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.eval.models.eval_run import EvalRun, EvalRunItem
from foundation.domains.eval.models.eval_set import EvalSetItem
from foundation.infra.settings import jobs as _job_settings
from foundation.infra.settings.gateway import (
    embed_query_max_retries_alibaba,
    embed_query_max_retries_zhipuai,
    embed_query_request_timeout_alibaba,
    embed_query_request_timeout_zhipuai,
)
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)

ORPHAN_INTERRUPT_MESSAGE = "服务重启，后台任务已中断，请重试"
_SCORE_SENTINEL = object()

# 四项核心指标（与 EvalRunItem 字段名对齐；不含 AnswerCorrectness）
_METRIC_KEYS: list[str] = [
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
]


def _ragas_metric_timeout(total_timeout: float) -> int:
    """返回单个 RAGAS 指标的预算，而不是错误地按指标数均分。

    RAGAS 把 ``RunConfig.timeout`` 传给 ``metric.single_turn_ascore``，所以它覆盖
    Faithfulness 的 statement 生成和 NLI 判断等全部串行调用，并非单次 HTTP
    请求超时。父沙箱另有题级硬期限，指标预算只需保留 10 秒清理余量。
    """
    configured = _job_settings.ragas_timeout()
    return min(configured, max(10, int(max(10.0, total_timeout - 10.0))))


async def _retry_missing_ragas_metrics(
    scores: dict[str, float | None],
    metric_keys: Iterable[str],
    retry_one: Callable[[str], Awaitable[dict[str, float | None]]],
) -> tuple[dict[str, float | None], dict[str, str]]:
    """逐个重试缺失指标，避免一个指标异常遮蔽另一个指标的真实结果。"""
    merged = dict(scores)
    errors: dict[str, str] = {}
    for key in _missing_ragas_metrics(merged, metric_keys):
        try:
            retried = await retry_one(key)
            value = _safe_score(retried.get(key))
            if value is not None:
                merged[key] = value
            else:
                errors[key] = "重试仍未返回有效分值"
        except Exception as exc:
            errors[key] = f"{type(exc).__name__}: {str(exc)[:240]}"
    return merged, errors


class _EvalProgressTracker:
    """在 QA 被取消时仍可落库的实时阶段快照。"""

    def __init__(self) -> None:
        self._attempt = 0
        self._records: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []

    def begin_attempt(self, attempt: int) -> None:
        self._attempt = attempt

    async def callback(
        self, phase: str, status: str, detail: str | None
    ) -> None:
        if phase == "pipeline_plan":
            return
        key = f"{self._attempt}:{phase}"
        record = self._records.get(key)
        if record is None:
            record = {
                "node": phase,
                "label": phase,
                "status": "running",
                "elapsed_ms": 0.0,
                "detail": detail,
                "data": {"attempt": self._attempt},
                "_started_at": time.monotonic(),
            }
            self._records[key] = record
            self._order.append(key)
        if detail is not None:
            record["detail"] = detail
        if status != "start":
            started = record.pop("_started_at", None)
            if started is not None:
                record["elapsed_ms"] = round(
                    (time.monotonic() - started) * 1000, 1
                )
            record["status"] = "ok" if status == "end" else status

    def record_retry(self, reason: str) -> None:
        key = f"{self._attempt}:qa_retry"
        self._records[key] = {
            "node": "qa_retry",
            "label": "QA 重试",
            "status": "ok",
            "elapsed_ms": 0.0,
            "detail": reason,
            "data": {"attempt": self._attempt},
        }
        self._order.append(key)

    def last_stage(self) -> str:
        for key in reversed(self._order):
            record = self._records[key]
            if record["node"] != "qa_retry":
                return str(record["node"])
        return "unknown"

    def snapshot(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        output: list[dict[str, Any]] = []
        for index, key in enumerate(self._order, 1):
            record = dict(self._records[key])
            started = record.pop("_started_at", None)
            if started is not None:
                record["elapsed_ms"] = round((now - started) * 1000, 1)
            record["order"] = index
            output.append(record)
        return output


def _is_retryable_qa_exception(exc: BaseException) -> bool:
    if isinstance(exc, (asyncio.TimeoutError, ConnectionError, OSError)):
        return True
    text_value = f"{type(exc).__name__}: {exc}".lower()
    return any(
        marker in text_value
        for marker in (
            "timeout", "timed out", "connection", "temporarily unavailable",
            "rate limit", "429", "502", "503", "504",
        )
    )


def _compute_qa_error_rate(rows: list[dict[str, Any]]) -> tuple[int, float]:
    error_count = sum(1 for row in rows if row.get("error"))
    return error_count, (error_count / len(rows) if rows else 1.0)


def _merge_qa_retry_trace(
    tracker: _EvalProgressTracker,
    final_trace: list[dict[str, Any]],
    final_attempt: int,
) -> list[dict[str, Any]]:
    """重试成功时保留先前失败尝试，同时使用最终调用的完整轨迹。"""
    if final_attempt <= 1:
        return final_trace

    history = []
    for record in tracker.snapshot():
        attempt = (record.get("data") or {}).get("attempt")
        if record.get("node") == "qa_retry" or attempt < final_attempt:
            history.append(dict(record))

    merged = history
    for record in final_trace:
        copied = dict(record)
        copied["data"] = {
            **(copied.get("data") or {}),
            "attempt": final_attempt,
        }
        merged.append(copied)
    for order, record in enumerate(merged, 1):
        record["order"] = order
    return merged


class _QaAttemptsExhausted(Exception):
    def __init__(
        self,
        cause: BaseException,
        tracker: _EvalProgressTracker,
        elapsed_ms: int,
        attempts: int,
    ) -> None:
        self.cause = cause
        self.tracker = tracker
        self.elapsed_ms = elapsed_ms
        self.attempts = attempts
        super().__init__(str(cause))


async def _run_qa_with_retries(
    ask: Callable[[Any], Awaitable[Any]],
    *,
    total_timeout: float,
    attempt_timeout: float,
    max_attempts: int,
    retry_delay: float,
    on_retry: Callable[[str, float], None] | None = None,
) -> tuple[Any, _EvalProgressTracker, int, int]:
    """在统一墙钟预算内运行 QA；仅瞬时错误重试，且保留各次阶段轨迹。"""
    tracker = _EvalProgressTracker()
    started_at = time.monotonic()
    deadline = started_at + total_timeout
    last_error: BaseException = asyncio.TimeoutError()
    attempts_made = 0

    for attempt in range(1, max(1, max_attempts) + 1):
        attempts_made = attempt
        tracker.begin_attempt(attempt)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            last_error = asyncio.TimeoutError()
            break
        try:
            result = await asyncio.wait_for(
                ask(tracker.callback), timeout=min(attempt_timeout, remaining)
            )
            return (
                result,
                tracker,
                int((time.monotonic() - started_at) * 1000),
                attempts_made,
            )
        except Exception as exc:
            last_error = exc
            retry_remaining = deadline - time.monotonic() - retry_delay
            if not (
                _is_retryable_qa_exception(exc)
                and attempt < max_attempts
                and retry_remaining > 0
            ):
                break
            reason = (
                f"attempt={attempt}/{max_attempts} "
                f"stage={tracker.last_stage()} error={type(exc).__name__}"
            )
            tracker.record_retry(reason)
            if on_retry is not None:
                on_retry(reason, retry_remaining)
            if retry_delay:
                await asyncio.sleep(min(retry_delay, retry_remaining))

    raise _QaAttemptsExhausted(
        last_error,
        tracker,
        int((time.monotonic() - started_at) * 1000),
        attempts_made,
    )


async def _bounded_async_map(
    func: Callable[[Any], Awaitable[Any]],
    values: list[Any],
    concurrency: int,
) -> list[Any]:
    """固定 worker 数量执行异步映射，避免为大评测集一次性创建全部 Task。"""
    if not values:
        return []
    results: list[Any] = [None] * len(values)
    iterator = iter(enumerate(values))

    async def _worker() -> None:
        while True:
            try:
                index, value = next(iterator)
            except StopIteration:
                return
            results[index] = await func(value)

    worker_count = min(max(1, concurrency), len(values))
    await asyncio.gather(*(_worker() for _ in range(worker_count)))
    return results


class EvalRunNotRetryableError(Exception):
    """当前状态不允许重试（仅 failed 可重试）。"""

    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(f"仅失败的评测任务可以重试，当前状态为 {status}")


class EvalRunNotCancelableError(Exception):
    """当前状态不允许取消（终态 done/failed/canceled 不可取消）。"""

    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(f"评测任务已终态（{status}），无法取消")


class EvalJudgeNotConfiguredError(Exception):
    """评测 LLM 未配置或不可用（发起评测前置条件）。"""


async def resolve_judge_config(session: AsyncSession) -> tuple[int, dict[str, Any], int]:
    """从「问答编排 → 工具配置 → 评测 LLM」分区解析本次评测的 Judge 与提示词模板。

    Judge 模型、参数与提示词模板以编排配置为唯一事实源（必填、仅限已启用模型与模板），
    创建 run 时快照 llm_config_id + 参数覆盖 + prompt_template_id，保证 run 档案可复现
    （V7 教训：跨 run 对比必须钉死同一 judge 与评测 prompt，严禁代码硬编码）。
    """
    from foundation.domains.ai_config.models.llm_config import LLMConfig
    from foundation.domains.ai_config.services.required_prompt_template_service import (
        PromptTemplateConfigurationError,
        require_prompt_template,
    )
    from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
    from foundation.domains.qa.schemas.dto.qa_config_sections_dto import EvalLLMConfig

    config = (
        await session.execute(
            select(QAConfigDefaults)
            .where(
                QAConfigDefaults.deleted_flag == False,
                QAConfigDefaults.is_active == True,
            )
            .order_by(QAConfigDefaults.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    eval_section = ((config.fast_llm_config or {}).get("eval") or {}) if config else {}
    try:
        eval_llm = EvalLLMConfig.model_validate(eval_section)
    except Exception as exc:
        raise EvalJudgeNotConfiguredError(
            "评测 LLM 配置格式非法，请在「问答编排 → 工具配置 → 评测 LLM」中重新保存"
        ) from exc

    if not eval_llm.llm_config_id:
        raise EvalJudgeNotConfiguredError(
            "尚未配置评测 LLM，请先在「问答编排 → 工具配置 → 评测 LLM」中选择模型"
        )

    llm = (
        await session.execute(
            select(LLMConfig).where(
                LLMConfig.id == eval_llm.llm_config_id,
                LLMConfig.deleted_flag == False,
            )
        )
    ).scalar_one_or_none()
    if not llm:
        raise EvalJudgeNotConfiguredError(
            f"评测 LLM 配置 id={eval_llm.llm_config_id} 不存在或已删除，请重新选择"
        )
    if not llm.is_enabled:
        raise EvalJudgeNotConfiguredError(
            f"评测 LLM 指向的模型 {llm.model_display_name or llm.model_name} 未启用，"
            "请启用该模型或改选其他已启用模型"
        )

    if not eval_llm.prompt_template_id:
        raise EvalJudgeNotConfiguredError(
            "尚未配置评测提示词模板，请先在「问答编排 → 工具配置 → 评测 LLM」中选择 RAGAS 评测提示词"
        )

    try:
        await require_prompt_template(
            session,
            template_id=eval_llm.prompt_template_id,
            expected_type=20,
            scene_name="评测 LLM",
        )
    except PromptTemplateConfigurationError as exc:
        raise EvalJudgeNotConfiguredError(str(exc)) from exc

    return (
        int(eval_llm.llm_config_id),
        dict(eval_llm.llm_parameters or {}),
        int(eval_llm.prompt_template_id),
    )


def _avg(lst: list[float]) -> float | None:
    return round(sum(lst) / len(lst), 4) if lst else None


def _p95_latency_ms(qa_rows: list[dict[str, Any]]) -> int | None:
    """单题 QA 耗时 P95（最近邻秩）。无任何耗时样本时返回 None。"""
    latencies = sorted(
        int(r["latency_ms"]) for r in qa_rows if r.get("latency_ms") is not None
    )
    if not latencies:
        return None
    rank = min(len(latencies) - 1, max(0, math.ceil(0.95 * len(latencies)) - 1))
    return latencies[rank]


def _citation_coverage(qa_rows: list[dict[str, Any]]) -> float | None:
    """引用覆盖率：有有效 [doc:N] 引用的答案 / 有答案的题。无有效答案时 None。"""
    answered = [r for r in qa_rows if (r.get("answer") or "").strip()]
    if not answered:
        return None
    covered = sum(
        1
        for r in answered
        if _citation_stats(r.get("answer") or "", r.get("contexts") or [])[1]
    )
    return round(covered / len(answered), 4)


def compute_ragas_score(scores: dict[str, float | None]) -> float:
    """口径：有效分项均值；无有效分项返回 0.0。"""
    valid: list[float] = []
    for key in _METRIC_KEYS:
        v = scores.get(key)
        if v is None:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isnan(f):
            continue
        valid.append(f)
    if not valid:
        return 0.0
    return round(sum(valid) / len(valid), 4)


def build_sample_config(method: str = "random", size: int = 10) -> dict[str, Any]:
    return {
        "method": method or "random",
        "size": int(size) if size else 10,
    }


def resolve_sample_args(
    sample_method: str | None,
    sample_size: int | None,
    stored: dict[str, Any] | None,
) -> tuple[str, int]:
    """请求参数优先，缺省回落到 run.sample_config，再回落到随机 10 条。"""
    cfg = stored if isinstance(stored, dict) else {}
    method = (sample_method or cfg.get("method") or "random").strip().lower()
    if method != "random":
        method = "random"
    raw_size = sample_size if sample_size is not None else cfg.get("size")
    try:
        size = int(raw_size) if raw_size is not None else 10
    except (TypeError, ValueError):
        size = 10
    if size < 1:
        size = 10
    return method, size


def _item_view_from_run_item(row: EvalRunItem) -> SimpleNamespace:
    """把已落库明细转成与 EvalSetItem 同形的题目视图，便于 Phase 1 复用。"""
    return SimpleNamespace(
        id=row.eval_set_item_id,
        question=row.question,
        ground_truth=row.ground_truth,
    )


def _apply_sampling(items: list[EvalSetItem], size: int) -> list[EvalSetItem]:
    """随机不放回抽样；size >= 总量时返回全部（保持 id 升序）。"""
    if size >= len(items):
        return items
    sampled = random.sample(items, size)
    id_set = {item.id for item in sampled}
    return [item for item in items if item.id in id_set]


def _safe_score(v: Any) -> float | None:
    """将 RAGAS 返回的原始分数规范化为 float 或 None，屏蔽 NaN。"""
    if v is None:
        return None
    try:
        f = float(v)
        return None if math.isnan(f) else round(f, 4)
    except (TypeError, ValueError):
        return None


def _ragas_llm_snapshot(llm_cfg: Any) -> dict[str, Any]:
    """只提取子进程重建 Judge 所需的配置（不含任何密钥材料）。

    凭据库是唯一合法密钥源：子进程按 ``credential_id`` 实时查
    ``ai_credentials`` 解密；环境变量与配置行密文都不是密钥来源，
    故不传 ``api_key_env`` / ``api_key_cipher``。
    """
    fields = (
        "id", "provider", "model_name", "base_url",
        "credential_id",
        "default_parameters", "provider_extra", "extra_headers",
    )
    snapshot = {field: getattr(llm_cfg, field, None) for field in fields}
    snapshot["default_parameters"] = dict(snapshot["default_parameters"] or {})
    snapshot["provider_extra"] = dict(snapshot["provider_extra"] or {})
    snapshot["extra_headers"] = (
        dict(snapshot["extra_headers"]) if snapshot["extra_headers"] else None
    )
    return snapshot


def _ragas_prompt_snapshot(template: Any) -> dict[str, Any]:
    """将运行时模板转为 spawn 子进程可传递的纯数据。"""
    fields = (
        "id", "template_code", "template_name", "template_type", "language",
        "version", "system_prompt", "user_prompt_template", "variables",
        "example_input", "example_output", "description", "is_enabled", "deleted_flag",
    )
    snapshot = {field: getattr(template, field) for field in fields}
    snapshot["variables"] = dict(snapshot["variables"] or {})
    snapshot["example_input"] = (
        dict(snapshot["example_input"]) if snapshot["example_input"] else None
    )
    return snapshot


def _expected_ragas_metric_keys(
    *, include_context_metrics: bool, has_embeddings: bool,
) -> list[str]:
    keys: list[str] = []
    if include_context_metrics:
        keys.extend(("faithfulness", "context_precision", "context_recall"))
    if has_embeddings:
        keys.append("answer_relevancy")
    return keys


def _missing_ragas_metrics(
    scores: dict[str, float | None], metric_keys: Iterable[str]
) -> list[str]:
    """返回未产出分值的 RAGAS 指标。

    ragas 会在某个内部 Job 超时后继续返回其余 Job 的结果；若不检查完整性，
    UI 会把只有两项分数的题标成「已评分」，并以部分平均值污染 run 聚合。
    """
    return [key for key in metric_keys if scores.get(key) is None]


def _qa_error_message(row: dict[str, Any]) -> str | None:
    """单题写入详情时的错误文案：仅记录 QA 调用失败。"""
    err = row.get("error")
    if err:
        return str(err)[:300]
    return None


def _is_timeout_message(message: str | None) -> bool:
    """将可识别的调用预算耗尽与普通异常分成不同的用户可见终态。"""
    text = (message or "").lower()
    return "超时" in text or "timeout" in text or "timed out" in text


_CITATION_MARKER_RE = re.compile(r"\[doc:(\d+)\]", re.IGNORECASE)


def _citation_stats(answer: str, contexts: list[str]) -> tuple[int, bool | None]:
    """解析答案中的 [doc:N] 引用。

    返回 (标记总数, 是否存在有效引用)。有效 = N 落在入模上下文的序号范围内。
    无答案时 valid 为 None（不参与覆盖率统计）。
    """
    if not answer:
        return 0, None
    markers = _CITATION_MARKER_RE.findall(answer)
    if not markers:
        return 0, False
    upper = len(contexts or [])
    valid = any(1 <= int(n) <= upper for n in markers)
    return len(markers), valid


def _build_run_item(
    run_id: int,
    row: dict[str, Any],
    scores: dict[str, float | None] | None = None,
) -> EvalRunItem:
    """由 Phase 1 QA 结果构造 EvalRunItem（指标可为空，等 Phase 2 回填）。"""
    item = row["item"]
    scores = scores or {}
    markers, citation_valid = _citation_stats(row.get("answer") or "", row.get("contexts") or [])
    latency_ms = row.get("latency_ms")
    qa_error = _qa_error_message(row)
    item_status = (
        "timeout" if qa_error and _is_timeout_message(qa_error)
        else "error" if qa_error
        else "scored" if scores
        else "pending_score"
    )
    return EvalRunItem(
        eval_run_id=run_id,
        eval_set_item_id=item.id,
        question=item.question,
        ground_truth=item.ground_truth,
        generated_answer=row.get("answer") or None,
        retrieved_contexts=row.get("contexts") or None,
        pipeline_trace=row.get("pipeline_trace") or None,
        faithfulness=scores.get("faithfulness"),
        answer_relevancy=scores.get("answer_relevancy"),
        context_precision=scores.get("context_precision"),
        context_recall=scores.get("context_recall"),
        ragas_score=scores.get("ragas_score"),
        item_tokens_used=int(row.get("tokens_used") or 0),
        qa_latency_ms=int(latency_ms) if latency_ms is not None else None,
        citation_markers=markers,
        citation_valid=citation_valid,
        error_message=qa_error,
        status=item_status,
    )


def _score_update_values(scores: dict[str, float | None]) -> dict[str, float | None]:
    """评分回填到已有 EvalRunItem 的指标列（含综合分）。"""
    values = {key: scores.get(key) for key in _METRIC_KEYS}
    values["ragas_score"] = scores.get("ragas_score")
    return values


async def _ensure_run_item_stubs(session: AsyncSession, run_id: int, items: list[Any]) -> None:
    """抽样后先落题目 stub，reload 中断时仍能按同一批题重试。"""
    existing_ids = set(
        (
            await session.execute(
                select(EvalRunItem.eval_set_item_id).where(EvalRunItem.eval_run_id == run_id)
            )
        )
        .scalars()
        .all()
    )
    for item in items:
        if item.id in existing_ids:
            continue
        session.add(
            EvalRunItem(
                eval_run_id=run_id,
                eval_set_item_id=item.id,
                question=item.question,
                ground_truth=item.ground_truth,
            )
        )


async def _upsert_run_item(session: AsyncSession, run_id: int, row: dict[str, Any]) -> int:
    """按 (run_id, eval_set_item_id) 更新已有明细，没有则插入。"""
    item = row["item"]
    existing = (
        await session.execute(
            select(EvalRunItem)
            .where(
                EvalRunItem.eval_run_id == run_id,
                EvalRunItem.eval_set_item_id == item.id,
            )
            .order_by(EvalRunItem.id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    built = _build_run_item(run_id, row)
    if existing:
        existing.generated_answer = built.generated_answer
        existing.retrieved_contexts = built.retrieved_contexts
        existing.pipeline_trace = built.pipeline_trace
        existing.item_tokens_used = built.item_tokens_used
        existing.qa_latency_ms = built.qa_latency_ms
        existing.citation_markers = built.citation_markers
        existing.citation_valid = built.citation_valid
        existing.error_message = built.error_message
        existing.status = built.status
        existing.faithfulness = None
        existing.answer_relevancy = None
        existing.context_precision = None
        existing.context_recall = None
        existing.ragas_score = None
        await session.flush()
        return int(existing.id)
    session.add(built)
    await session.flush()
    return int(built.id)


class EvalRunWithMeta:
    """run + D9 派生列（联表结果，供新契约 EvalRunView 组装）。

    - eval_set_name：eval_sets.name 联表派生（集合软删后仍展示档案名）；
    - judge_model：judge LLM 配置的展示名（model_display_name，缺省回落 model_name）。
    """

    def __init__(
        self,
        run: EvalRun,
        eval_set_name: str | None = None,
        judge_model: str | None = None,
    ) -> None:
        self.run = run
        self.eval_set_name = eval_set_name
        self.judge_model = judge_model


class EvalRunService(BaseService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    def _run_with_meta_stmt(self):
        """run 联表查询（左联集合名 / judge 模型展示名）。"""
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        from foundation.domains.eval.models.eval_set import EvalSet

        return (
            select(
                EvalRun,
                EvalSet.name,
                LLMConfig.model_display_name,
                LLMConfig.model_name,
            )
            .outerjoin(EvalSet, EvalRun.eval_set_id == EvalSet.id)
            .outerjoin(LLMConfig, EvalRun.llm_config_id == LLMConfig.id)
        )

    async def list_runs_page(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        retrieval_mode: str | None = None,
        eval_set_id: int | None = None,
    ) -> tuple[list[EvalRunWithMeta], int]:
        """分页列表 + 联表派生列（新契约 GET /eval/runs 数据源）。

        retrieval_mode 过滤沿用旧 paged 口径：collection_config 未归档模式的
        历史 run 按 hybrid 回填参与匹配（展示列仍为归档原值，见路由层派生）。
        """
        mode_expr = func.coalesce(
            EvalRun.collection_config["retrieval_mode"].as_string(), "hybrid"
        )
        base = self._run_with_meta_stmt().where(EvalRun.deleted_flag == False)
        if eval_set_id is not None:
            base = base.where(EvalRun.eval_set_id == eval_set_id)
        if retrieval_mode:
            base = base.where(mode_expr == retrieval_mode)

        total = (
            await self.session.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        rows = (
            await self.session.execute(
                base.order_by(EvalRun.created_at.desc(), EvalRun.id.desc())
                .offset(max(page - 1, 0) * page_size)
                .limit(page_size)
            )
        ).all()
        entries = [
            EvalRunWithMeta(
                run=row[0],
                eval_set_name=row[1],
                judge_model=(row[2] or row[3]),
            )
            for row in rows
        ]
        return entries, int(total or 0)

    async def get_run_with_meta(self, run_id: int) -> EvalRunWithMeta | None:
        """单条详情 + 派生列（新契约 GET /eval/runs/{run_id} 数据源）。"""
        row = (
            await self.session.execute(
                self._run_with_meta_stmt().where(
                    EvalRun.id == run_id, EvalRun.deleted_flag == False
                )
            )
        ).first()
        if row is None:
            return None
        return EvalRunWithMeta(
            run=row[0], eval_set_name=row[1], judge_model=(row[2] or row[3])
        )

    async def list_runs(self, eval_set_id: int | None = None) -> list[EvalRun]:
        stmt = select(EvalRun).where(EvalRun.deleted_flag == False)
        if eval_set_id is not None:
            stmt = stmt.where(EvalRun.eval_set_id == eval_set_id)
        stmt = stmt.order_by(EvalRun.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_runs_paged(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        retrieval_mode: str | None = None,
        eval_set_id: int | None = None,
    ) -> dict[str, Any]:
        """分页列表 + 各模式计数（评测任务页 Tab 数据源）。

        mode_counts 为**全量**分布（不受当前模式筛选影响），供 Tab 徽标
        展示；历史运行在  前无 retrieval_mode 归档，口径按 hybrid 回填。
        """
        mode_expr = func.coalesce(
            EvalRun.collection_config["retrieval_mode"].as_string(), "hybrid"
        )
        base = select(EvalRun).where(EvalRun.deleted_flag == False)
        if eval_set_id is not None:
            base = base.where(EvalRun.eval_set_id == eval_set_id)
        if retrieval_mode:
            base = base.where(mode_expr == retrieval_mode)

        total = (
            await self.session.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        rows = (
            await self.session.execute(
                base.order_by(EvalRun.created_at.desc(), EvalRun.id.desc())
                .offset(max(page - 1, 0) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

        count_stmt = (
            select(mode_expr, func.count())
            .where(EvalRun.deleted_flag == False)
            .group_by(mode_expr)
        )
        if eval_set_id is not None:
            count_stmt = count_stmt.where(EvalRun.eval_set_id == eval_set_id)
        mode_counts = dict(
            (await self.session.execute(count_stmt)).all()
        )
        return {
            "items": list(rows),
            "total": int(total or 0),
            "page": page,
            "page_size": page_size,
            "mode_counts": mode_counts,
        }

    async def get_run(self, run_id: int) -> EvalRun | None:
        stmt = select(EvalRun).where(EvalRun.id == run_id, EvalRun.deleted_flag == False)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_run_items(
        self,
        run_id: int,
        page: int = 1,
        page_size: int = 20,
        status: str | None = None,
        order_by: list[Any] | None = None,
    ) -> tuple[list[EvalRunItem], int]:
        """逐题结果分页；status 可选过滤（pending_answer/pending_score/scored/error/timeout）。

        order_by 为路由层按白名单装配的 SQLAlchemy 表达式（缺省 id 升序），
        分析看板 case 下钻按 faithfulness 升序（最差优先）翻页。
        """
        base = select(EvalRunItem).where(EvalRunItem.eval_run_id == run_id)
        if status:
            base = base.where(EvalRunItem.status == status)
        total = (
            await self.session.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        rows = list(
            (
                await self.session.execute(
                    base.order_by(*(order_by or [EvalRunItem.id.asc()]))
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return rows, total

    async def get_run_item(self, run_id: int, item_id: int) -> EvalRunItem | None:
        """单题详情（含 retrieved_contexts 大字段，供逐题弹窗按需拉取）。"""
        stmt = select(EvalRunItem).where(
            EvalRunItem.id == item_id, EvalRunItem.eval_run_id == run_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create_run(
        self,
        eval_set_id: int,
        name: str | None = None,
        priority: int = 0,
        llm_config_id: int | None = None,
        collection_config: dict[str, Any] | None = None,
        sample_config: dict[str, Any] | None = None,
        judge_llm_parameters: dict[str, Any] | None = None,
        judge_prompt_template_id: int | None = None,
        retrieval_snapshot: dict[str, Any] | None = None,
    ) -> EvalRun:
        run = EvalRun(
            eval_set_id=eval_set_id,
            name=name,
            priority=priority,
            llm_config_id=llm_config_id,
            collection_config=collection_config,
            sample_config=sample_config,
            judge_llm_parameters=judge_llm_parameters,
            judge_prompt_template_id=judge_prompt_template_id,
            retrieval_snapshot=retrieval_snapshot,
        )
        self.session.add(run)
        await self.session.commit()
        await self.session.refresh(run)
        if not name:
            run.name = f"Run-{run.id}"
            await self.session.commit()
        return run

    async def delete_run(self, run_id: int) -> bool:
        run = await self.get_run(run_id)
        if not run:
            return False
        run.deleted_flag = True
        await self.session.commit()
        return True

    async def fail_orphaned_runs(self) -> int:
        """把进程死后仍停在 pending/running 的任务标为失败，避免一直显示运行中。"""
        result = await self.session.execute(
            update(EvalRun)
            .where(
                EvalRun.deleted_flag == False,
                EvalRun.status.in_(["pending", "running"]),
            )
            .values(
                status="failed",
                error_message=ORPHAN_INTERRUPT_MESSAGE,
                finished_at=datetime.now(),
            )
        )
        await self.session.commit()
        return int(result.rowcount or 0)

    async def retry_run(self, run_id: int) -> EvalRun | None:
        """复用同一条记录重跑：清空答案与分数，保留题目明细。"""
        run = await self.get_run(run_id)
        if not run:
            return None
        if run.status != "failed":
            raise EvalRunNotRetryableError(run.status)

        run.status = "pending"
        run.error_message = None
        run.started_at = None
        run.finished_at = None
        run.scored_items = 0
        run.eval_tokens_used = 0
        # 清掉上一轮的领取痕迹，交回 pending 池由 eval worker 重新领取
        run.claimed_by = None
        run.claimed_at = None
        run.heartbeat_at = None
        run.avg_faithfulness = None
        run.avg_answer_relevancy = None
        run.avg_context_precision = None
        run.avg_context_recall = None
        run.avg_ragas_score = None
        run.qa_error_rate = None

        await self.session.execute(
            update(EvalRunItem)
            .where(EvalRunItem.eval_run_id == run_id)
            .values(
                generated_answer=None,
                retrieved_contexts=None,
                pipeline_trace=None,
                faithfulness=None,
                answer_relevancy=None,
                context_precision=None,
                context_recall=None,
                ragas_score=None,
                item_tokens_used=0,
                error_message=None,
                status="pending_answer",
            )
        )
        await self.session.commit()
        await self.session.refresh(run)
        return run

    async def cancel_run(self, run_id: int) -> EvalRun | None:
        """取消评测运行（用户决策 #7）。

        - pending：立即置 canceled（worker claim 已排除 canceled，不再被领取）
        - running：置 cancel_requested=true，worker 在题间/评分前检查后落 canceled
        - done/failed/canceled：抛 EvalRunNotCancelableError（409）
        """
        run = await self.get_run(run_id)
        if not run:
            return None
        if run.status in ("done", "failed", "canceled"):
            raise EvalRunNotCancelableError(run.status)
        if run.status == "pending":
            run.status = "canceled"
            run.finished_at = datetime.now()
            run.error_message = "用户取消"
        else:  # running
            run.cancel_requested = True
        await self.session.commit()
        await self.session.refresh(run)
        return run


# ─── Background execution ─────────────────────────────────────────────────────

async def execute_run(
    run_id: int,
    sample_method: str | None = None,
    sample_size: int | None = None,
) -> None:
    """由 router 通过 asyncio.create_task() 调用；任何异常均更新状态为 failed。"""
    import asyncio
    try:
        await asyncio.to_thread(_run_in_thread, run_id, sample_method, sample_size)
    except Exception as exc:
        logger.exception("[EvalRun] run_id=%d 执行失败: %s", run_id, exc)
        await _mark_run_failed(run_id, str(exc)[:500])


def _run_in_thread(
    run_id: int,
    sample_method: str | None,
    sample_size: int | None,
) -> None:
    import asyncio
    import sys

    if sys.platform == "win32":
        loop = asyncio.ProactorEventLoop()
    else:
        loop = asyncio.SelectorEventLoop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_do_execute_run(run_id, sample_method, sample_size))
    finally:
        loop.close()


async def _do_execute_run(
    run_id: int,
    sample_method: str | None,
    sample_size: int | None,
) -> None:
    # ── 动态打补丁解决 langchain-community 0.4.x 移除 vertexai 模块导致 ragas 导入失败的问题 ──
    import sys
    from types import ModuleType
    try:
        import langchain_google_vertexai
        sys.modules['langchain_community.chat_models.vertexai'] = langchain_google_vertexai
        sys.modules['langchain_community.embeddings.vertexai'] = langchain_google_vertexai
    except ImportError:
        if 'langchain_community.chat_models.vertexai' not in sys.modules:
            m1 = ModuleType('langchain_community.chat_models.vertexai')
            m1.ChatVertexAI = object
            sys.modules['langchain_community.chat_models.vertexai'] = m1
        if 'langchain_community.embeddings.vertexai' not in sys.modules:
            m2 = ModuleType('langchain_community.embeddings.vertexai')
            m2.VertexAIEmbeddings = object
            sys.modules['langchain_community.embeddings.vertexai'] = m2

    from sqlalchemy.ext.asyncio import (
        AsyncSession,
        async_sessionmaker,
        create_async_engine,
    )

    from foundation.infra.config import (
        DATABASE_URL,
        DB_ECHO,
        DB_POOL_RECYCLE,
    )
    from foundation.infra.settings.core import pg_application_name
    from foundation.utils.app_context_util import session_local_override

    # 评测线程专属 DB 连接池：QA 会话在整个问答链路期间持续占用连接，
    # 池容量需 ≥ QA 并发数（各 provider 上限见 provider_concurrency.py，目前最高 20）
    # + 评分 worker 数（默认与 QA 并发数相同）+ 少量余量，否则会触发
    # QueuePool limit reached，进而让检索服务静默降级为默认 Embedding 配置。
    # 默认 30 + 20 = 50，覆盖当前最高 provider 并发（20 QA + 20 评分）仍留余量；
    # 如后续调高某 provider 并发上限，需同步调大本值或用环境变量覆盖。
    _eval_pool_size = _job_settings.EVAL_DB_POOL_SIZE
    _eval_max_overflow = _job_settings.EVAL_DB_MAX_OVERFLOW
    _eval_pool_timeout = _job_settings.EVAL_DB_POOL_TIMEOUT

    # 创建专属于当前后台线程 event loop 的数据库 engine
    thread_engine = create_async_engine(
        DATABASE_URL,
        pool_size=_eval_pool_size,
        max_overflow=_eval_max_overflow,
        pool_timeout=_eval_pool_timeout,
        pool_recycle=DB_POOL_RECYCLE,
        echo=DB_ECHO,
        connect_args={
            "timeout": 10,
            "server_settings": {"application_name": pg_application_name("eval-run")},
        },
        pool_pre_ping=True,
        # AUTOCOMMIT：评测运行横跨 QA 并发与 RAGAS 评分多个长阶段，逐语句提交
        # 避免只读查询后的会话长期停留 idle in transaction（会以 ACCESS SHARE
        # 锁阻塞后端重启时的启动迁移 DDL）；进度/心跳本就按条独立落库。
        isolation_level="AUTOCOMMIT",
    )
    logger.info(
        "[EvalRun] run_id=%d 评测专属 DB 连接池：pool_size=%d max_overflow=%d pool_timeout=%ds",
        run_id, _eval_pool_size, _eval_max_overflow, _eval_pool_timeout,
    )
    thread_session_local = async_sessionmaker(
        thread_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )

    token = session_local_override.set(thread_session_local)
    try:
        await _inner_do_execute_run(run_id, sample_method, sample_size)
    finally:
        session_local_override.reset(token)
        await thread_engine.dispose()


async def _inner_do_execute_run(
    run_id: int,
    sample_method: str | None,
    sample_size: int | None,
) -> None:
    from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
    from foundation.domains.ai_config.models.llm_config import LLMConfig
    from foundation.domains.ai_config.services.required_prompt_template_service import (
        require_prompt_template,
    )
    from foundation.domains.eval.services.ragas.ragas_sandbox import (
        RagasSandboxTimeout,
        aevaluate_in_sandbox,
    )
    from foundation.infra.rate_limit import (
        get_concurrency_limit,
        get_process_semaphore_pool,
    )
    from foundation.utils.app_context_util import get_async_session_local

    AsyncSessionLocal = get_async_session_local()

    # ── 读取 run + items ──────────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        run = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one_or_none()
        if not run:
            logger.warning("[EvalRun] run_id=%d 不存在", run_id)
            return

        existing_rows: list[EvalRunItem] = list(
            (
                await session.execute(
                    select(EvalRunItem)
                    .where(EvalRunItem.eval_run_id == run_id)
                    .order_by(EvalRunItem.id.asc())
                )
            )
            .scalars()
            .all()
        )
        set_items: list[EvalSetItem] = list(
            (
                await session.execute(
                    select(EvalSetItem)
                    .where(EvalSetItem.eval_set_id == run.eval_set_id, EvalSetItem.deleted_flag == False)
                    .order_by(EvalSetItem.id.asc())
                )
            )
            .scalars()
            .all()
        )

    collection_config: dict[str, Any] | None = run.collection_config
    if not collection_config:
        await _mark_run_failed(run_id, "未配置评测知识库，请在发起评测时选择知识库集合")
        return

    # 检索快照（评测与编排解耦）：NULL = 旧 run 跟随实时编排
    retrieval_snapshot: dict[str, Any] | None = (
        dict(run.retrieval_snapshot) if isinstance(run.retrieval_snapshot, dict) else None
    )

    if not run.llm_config_id:
        await _mark_run_failed(run_id, "未配置评估 LLM，请在发起评测时选择 Judge LLM")
        return

    if not run.judge_prompt_template_id:
        await _mark_run_failed(run_id, "未配置评测提示词模板，不允许无模板执行评测")
        return

    # 已有明细（含中断前写出的 stub）则复用同一批题；否则按抽样参数抽一次
    if existing_rows:
        items: list[Any] = [_item_view_from_run_item(row) for row in existing_rows]
        logger.info("[EvalRun] run_id=%d 复用已有明细 %d 题", run_id, len(items))
    else:
        if not set_items:
            await _mark_run_failed(run_id, "评测集为空")
            return
        method, size = resolve_sample_args(
            sample_method, sample_size, run.sample_config,
        )
        original_count = len(set_items)
        items = _apply_sampling(set_items, size)
        if len(items) < original_count:
            logger.info(
                "[EvalRun] run_id=%d 抽样完成：方式=%s 抽样数=%d（原始总量=%d）",
                run_id, method, len(items), original_count,
            )

    # Embedding 从本次 run 的 collection_config 解析 provider/model
    embed_provider: str = collection_config.get("embedding_provider", "")
    embed_model: str = collection_config.get("embedding_model", "")
    embed_dimension: int = int(collection_config.get("dimension", 1024))

    async with AsyncSessionLocal() as session:
        effective_llm_id = run.llm_config_id
        llm_cfg = (
            await session.execute(
                select(LLMConfig).where(LLMConfig.id == effective_llm_id, LLMConfig.deleted_flag == False)
            )
        ).scalar_one_or_none()

        # 按 provider+model 查找 EmbeddingConfig（包含 base_url / api_key_env 等连接信息）
        embed_cfg = None
        if embed_provider and embed_model:
            embed_cfg = (
                await session.execute(
                    select(EmbeddingConfig).where(
                        EmbeddingConfig.provider == embed_provider,
                        EmbeddingConfig.model_name == embed_model,
                        EmbeddingConfig.deleted_flag == False,
                    )
                )
            ).scalar_one_or_none()

        try:
            eval_prompt_template = await require_prompt_template(
                session,
                template_id=run.judge_prompt_template_id,
                expected_type=20,
                scene_name="RAGAS评测",
            )
        except Exception as exc:
            await _mark_run_failed(run_id, f"加载评测提示词模板失败：{exc}")
            return

    if not llm_cfg:
        await _mark_run_failed(run_id, f"LLM 配置 id={effective_llm_id} 不存在或已删除")
        return

    # ── Provider-Aware 并发限制 ────────────────────────────────────────────────
    llm_provider: str = (llm_cfg.provider or "unknown").lower()
    judge_concurrency = get_concurrency_limit(llm_provider, "llm")
    # 任务仍由唯一 worker 串行领取；任务内部采用“QA 并行 → 评分并行”的
    # 两阶段模型，两个阶段绝不重叠。QA=4 能覆盖 I/O 等待且低于查询嵌入池
    # 默认容量 8；评分=2 是因为每题会展开多个 Judge 请求。上限避免错误的
    # 环境变量恢复成历史上按 Provider=20 无界放大的模式。
    qa_concurrency = min(8, _job_settings.eval_qa_concurrency())
    logger.info(
        "[EvalRun] run_id=%d QA流水线并发=%d Judge=%s Judge进程级并发=%d",
        run_id, qa_concurrency, llm_provider, judge_concurrency,
    )

    # Judge 参数覆盖：创建 run 时从「评测 LLM」编排分区快照（缺省空 dict）
    judge_llm_parameters: dict[str, Any] = dict(run.judge_llm_parameters or {})

    # RAGAS 评分运行在可硬终止的 spawn 子进程中。这里仅构造可序列化快照，
    # 禁止在父 worker 预先创建 HTTP 客户端或 embedding 策略，以免超时后遗留
    # 无法取消的连接/线程。
    ragas_llm_snapshot = _ragas_llm_snapshot(llm_cfg)
    ragas_embedding_payload: dict[str, Any] | None = None
    if embed_cfg:
        extra = embed_cfg.model_config_extra or {}
        if not isinstance(extra, dict):
            extra = {}
        embed_model_config = {
            **extra,
            "dimensions": list(embed_cfg.dimensions or []),
            "max_input_length": embed_cfg.max_input_length,
            "is_local": embed_cfg.is_local,
            "tokenizer_path": embed_cfg.tokenizer_path,
            "base_url": embed_cfg.base_url,
            # 凭据库唯一合法密钥源：子进程策略按 credential_id 实时查库解密
            "credential_id": embed_cfg.credential_id,
        }
        embed_provider_lower = (embed_cfg.provider or "").lower()
        if embed_provider_lower in {"alibaba", "alibaba_cloud", "aliyun", "dashscope"}:
            embed_model_config.update({
                "request_timeout": embed_query_request_timeout_alibaba(),
                "max_retries": embed_query_max_retries_alibaba(),
                "short_connection": True,
            })
        elif embed_provider_lower in {"zhipuai", "zhipu_ai", "bigmodel", "z.ai"}:
            embed_model_config.update({
                "request_timeout": embed_query_request_timeout_zhipuai(),
                "max_retries": embed_query_max_retries_zhipuai(),
            })
        ragas_embedding_payload = {
            "provider": embed_cfg.provider,
            "model_name": embed_cfg.model_name,
            "model_config": embed_model_config,
            "dimension": embed_dimension,
        }
    ragas_prompt_snapshot = _ragas_prompt_snapshot(eval_prompt_template)

    # ── 标记 running，并先写入题目 stub，避免中断后只剩部分明细 ──────────────
    async with AsyncSessionLocal() as session:
        run_obj = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one()
        run_obj.status = "running"
        run_obj.total_items = len(items)
        run_obj.started_at = datetime.now()
        await _ensure_run_item_stubs(session, run_id, items)
        await session.commit()

    # ── 生产者-消费者：QA 入队 → 评分 worker 单题 evaluate ────────────────────
    #
    # ragas>=0.3 提供原生异步 aevaluate()。但其内部 SDK/子任务可能在收到
    # asyncio 取消后继续等待，因此每个评分仍放进独立 spawn 子进程：父 worker
    # 可在总预算到期时硬终止，避免一个评分冻结整个任务队列。

    QARow = dict[str, Any]
    # 这些是评测系统的安全上限，而非由部署环境任意放大的容量旋钮。曾有
    # worker 将它们覆盖成 1200s/1800s，导致已经失效的题目长期占住调度者。
    _QA_ITEM_TIMEOUT = min(500, max(1, _job_settings.EVAL_QA_ITEM_TIMEOUT))
    _QA_ATTEMPT_TIMEOUT = min(240.0, max(0.1, _job_settings.EVAL_QA_ATTEMPT_TIMEOUT))
    _QA_MAX_ATTEMPTS = min(2, max(1, _job_settings.EVAL_QA_MAX_ATTEMPTS))
    _QA_RETRY_DELAY = max(0.0, _job_settings.EVAL_QA_RETRY_DELAY)
    _SCORE_ITEM_TIMEOUT = min(360.0, max(30.0, _job_settings.EVAL_SCORE_ITEM_TIMEOUT))
    # ContextPrecision 会逐条上下文调用 Judge；把 20~50 条完整检索结果直接
    # 交给它会使“单题评分”退化成分钟级串行任务。评测 QA 仍使用全量 top-k，
    # 这里只限制评分抽样，且固定取相关度排序靠前的证据以保证可复现。
    _RAGAS_MAX_CONTEXTS = min(12, max(1, _job_settings.RAGAS_MAX_CONTEXTS))
    _score_concurrency = min(4, _job_settings.eval_score_concurrency())
    # QA 阶段结束后才开始评分。仅保留有限待评分项，避免大 run 的内存队列
    # 无界增长；消费者数与评分并发同步。
    score_queue: asyncio.Queue = asyncio.Queue(maxsize=_score_concurrency * 2)
    scores_acc: dict[str, list[float]] = {k: [] for k in _METRIC_KEYS}
    scores_acc["ragas_score"] = []
    score_fail_count = 0
    scores_lock = asyncio.Lock()

    async def _persist_scores(
        run_item_id: int | None,
        row: QARow,
        scores: dict[str, float | None],
        error_message: str | None = None,
        terminal_status: str | None = None,
    ) -> None:
        async with AsyncSessionLocal() as session:
            if run_item_id:
                values = _score_update_values(scores)
                if error_message is not None:
                    values["error_message"] = error_message
                values["status"] = (
                    terminal_status or ("error" if error_message is not None else "scored")
                )
                await session.execute(
                    update(EvalRunItem)
                    .where(EvalRunItem.id == run_item_id)
                    .values(**values)
                )
                await session.execute(
                    update(EvalRun)
                    .where(EvalRun.id == run_id)
                    .values(scored_items=EvalRun.scored_items + 1)
                )
            else:
                built = _build_run_item(run_id, row, scores)
                if error_message is not None:
                    built.error_message = error_message
                    built.status = terminal_status or "error"
                session.add(built)
            await session.commit()

    async def _score_one(job: dict[str, Any]) -> None:
        """单题评分：每题新建 metric 实例，失败只影响本题。"""
        nonlocal score_fail_count
        row: QARow = job["row"]
        run_item_id = job.get("run_item_id")
        item = row["item"]
        try:
            # 指标与客户端在隔离子进程内新建：RAGAS/SDK 不响应 asyncio 取消时，
            # 父 worker 仍能在题级预算到期后硬终止子进程。
            score_contexts = list(row["contexts"] or [])[:_RAGAS_MAX_CONTEXTS]
            has_contexts = bool(score_contexts)
            metric_keys = _expected_ragas_metric_keys(
                include_context_metrics=has_contexts,
                has_embeddings=ragas_embedding_payload is not None,
            )
            if not metric_keys:
                scores = dict.fromkeys(_METRIC_KEYS)
                scores["ragas_score"] = 0.0
                await _persist_scores(
                    run_item_id, row, scores, error_message="无可用 RAGAS 指标（请检查 Judge LLM / Embedding）"
                )
                async with scores_lock:
                    score_fail_count += 1
                return

            sample = {
                "user_input": item.question,
                "response": row["answer"],
                "reference": item.ground_truth,
            }
            if has_contexts:
                sample["retrieved_contexts"] = score_contexts
            if len(row["contexts"] or []) > len(score_contexts):
                logger.info(
                    "[EvalRun] run_id=%d item_id=%d RAGAS上下文截断 %d→%d",
                    run_id, item.id, len(row["contexts"]), len(score_contexts),
                )
            # RunConfig.timeout 是「单个完整指标」预算，不是单次 HTTP 请求预算。
            # Faithfulness 至少串行执行 statement 生成和 NLI 判断，不能按四个
            # 指标均分题级预算；父沙箱仍以题级总预算做最终硬终止。
            ragas_retries = min(1, max(0, _job_settings.RAGAS_MAX_RETRIES))
            ragas_request_timeout = _ragas_metric_timeout(_SCORE_ITEM_TIMEOUT)
            logger.info(
                "[EvalRun] run_id=%d item_id=%d RAGAS预算 总=%.0fs 单指标=%ds SDK重试=%d 指标=%d",
                run_id, item.id, _SCORE_ITEM_TIMEOUT, ragas_request_timeout,
                ragas_retries, len(metric_keys),
            )
            # 每个 RAGAS 沙箱都是独立进程，子进程内的内存信号量彼此不可见。
            # 在父 worker 取得整个评分项的 Provider 槽位，才使 EVAL_SCORE_CONCURRENCY
            # 成为跨沙箱真正有效的准入控制，并且与 QA 阶段的同一池保持统一口径。
            async with get_process_semaphore_pool().acquire(llm_provider, "llm"):
                item_scores = await aevaluate_in_sandbox(
                    sample=sample,
                    llm_config=ragas_llm_snapshot,
                    judge_llm_parameters=judge_llm_parameters,
                    prompt_template=ragas_prompt_snapshot,
                    embedding=ragas_embedding_payload,
                    include_context_metrics=has_contexts,
                    request_timeout=ragas_request_timeout,
                    max_retries=ragas_retries,
                    total_timeout=_SCORE_ITEM_TIMEOUT,
                )
            scores: dict[str, float | None] = {
                key: _safe_score(item_scores.get(key)) for key in metric_keys
            }
            initial_missing = _missing_ragas_metrics(scores, metric_keys)
            retry_errors: dict[str, str] = {}
            if initial_missing:
                logger.warning(
                    "[EvalRun] run_id=%d item_id=%d RAGAS缺失指标，开始单指标重试：%s",
                    run_id, item.id, initial_missing,
                )

                async def _retry_one(metric_key: str) -> dict[str, float | None]:
                    async with get_process_semaphore_pool().acquire(llm_provider, "llm"):
                        return await aevaluate_in_sandbox(
                            sample=sample,
                            llm_config=ragas_llm_snapshot,
                            judge_llm_parameters=judge_llm_parameters,
                            prompt_template=ragas_prompt_snapshot,
                            embedding=ragas_embedding_payload,
                            include_context_metrics=has_contexts,
                            request_timeout=ragas_request_timeout,
                            max_retries=ragas_retries,
                            total_timeout=min(
                                _SCORE_ITEM_TIMEOUT,
                                float(ragas_request_timeout + 10),
                            ),
                            metric_keys=[metric_key],
                            raise_exceptions=True,
                        )

                scores, retry_errors = await _retry_missing_ragas_metrics(
                    scores, metric_keys, _retry_one,
                )
            for key in _METRIC_KEYS:
                scores.setdefault(key, None)
            missing_metrics = _missing_ragas_metrics(scores, metric_keys)
            if missing_metrics:
                # RAGAS 会吞掉单个 Job 的异常并返回部分结果。部分结果可保留供
                # 排障，但不能作为完成评分参与 run 聚合或在 UI 中伪装为已评分。
                scores["ragas_score"] = None
                retry_detail = "; ".join(
                    f"{key}={retry_errors[key]}"
                    for key in missing_metrics
                    if key in retry_errors
                )
                await _persist_scores(
                    run_item_id,
                    row,
                    scores,
                    error_message=(
                        "RAGAS 评分不完整（缺少指标："
                        + ", ".join(missing_metrics)
                        + "）"
                        + (f"；单指标重试失败：{retry_detail}" if retry_detail else "")
                    ),
                )
                async with scores_lock:
                    score_fail_count += 1
                return
            scores["ragas_score"] = compute_ragas_score(scores)
            await _persist_scores(run_item_id, row, scores)

            async with scores_lock:
                for key in _METRIC_KEYS:
                    val = scores.get(key)
                    if val is not None:
                        scores_acc[key].append(val)
                # 仅成功写出 metrics 的题计入综合分均值
                scores_acc["ragas_score"].append(float(scores["ragas_score"]))
        except (asyncio.TimeoutError, RagasSandboxTimeout):
            err = f"RAGAS 评分超时（总预算 {_SCORE_ITEM_TIMEOUT:.0f}s）"
            logger.error("[EvalRun] run_id=%d item_id=%d %s", run_id, item.id, err)
            scores = dict.fromkeys(_METRIC_KEYS)
            scores["ragas_score"] = 0.0
            prior = row.get("error")
            await _persist_scores(
                run_item_id,
                row,
                scores,
                error_message=(str(prior)[:300] if prior else err),
                terminal_status="timeout",
            )
            async with scores_lock:
                score_fail_count += 1
        except Exception as e:
            err = f"RAGAS 评分失败：{str(e)[:300]}"
            logger.error("[EvalRun] run_id=%d item_id=%d %s", run_id, item.id, err)
            scores = dict.fromkeys(_METRIC_KEYS)
            scores["ragas_score"] = 0.0
            # 保留已有 QA error；仅在无 QA error 时写入评分错误
            prior = row.get("error")
            await _persist_scores(
                run_item_id,
                row,
                scores,
                error_message=(str(prior)[:300] if prior else err),
            )
            async with scores_lock:
                score_fail_count += 1

    async def _score_worker(worker_id: int) -> None:
        while True:
            job = await score_queue.get()
            try:
                if job is _SCORE_SENTINEL:
                    return
                await _score_one(job)
            finally:
                score_queue.task_done()

    async def _ask_one(item: EvalSetItem) -> QARow:
        """单题 QA：答完落库；有有效最终答案即入评分队列。"""
        # 实际 LLM/Embedding/Rerank 调用在各服务入口按真实 provider 使用
        # 进程级 semaphore；这里仅承担单个 run 的流水线并发上限。
        async with qa_run_semaphore:
            async def _attempt(progress_callback: Any):
                result = await _ask_question(
                    item.question,
                    collection_config,
                    retrieval_snapshot,
                    progress_callback=progress_callback,
                )
                if not result[0].strip():
                    raise ValueError("QA 未返回有效生成答案")
                return result

            def _log_retry(reason: str, remaining: float) -> None:
                logger.warning(
                    "[EvalRun] item_id=%d QA 将重试 %s 剩余预算=%.1fs",
                    item.id, reason, remaining,
                )

            try:
                (
                    (answer, contexts, tokens_used, pipeline_trace, _latency_ms),
                    _tracker,
                    elapsed_ms,
                    _attempts,
                ) = await _run_qa_with_retries(
                    _attempt,
                    total_timeout=_QA_ITEM_TIMEOUT,
                    attempt_timeout=_QA_ATTEMPT_TIMEOUT,
                    max_attempts=_QA_MAX_ATTEMPTS,
                    retry_delay=_QA_RETRY_DELAY,
                    on_retry=_log_retry,
                )
                pipeline_trace = _merge_qa_retry_trace(
                    _tracker, pipeline_trace, _attempts
                )
                row: QARow = {
                    "item": item,
                    "answer": answer,
                    "contexts": contexts,
                    "tokens_used": tokens_used,
                    "pipeline_trace": pipeline_trace,
                    "latency_ms": elapsed_ms,
                    "error": None,
                }
            except _QaAttemptsExhausted as exhausted:
                stage = exhausted.tracker.last_stage()
                trace = exhausted.tracker.snapshot()
                try:
                    from foundation.engine.provider.adapters.embed.query_executor import (
                        query_embedding_executor_stats,
                    )

                    embed_executor = query_embedding_executor_stats()
                except Exception:
                    embed_executor = {}
                if isinstance(exhausted.cause, asyncio.TimeoutError):
                    error = (
                        f"QA 超时（总预算 {_QA_ITEM_TIMEOUT}s，"
                        f"尝试 {exhausted.attempts} 次，最后阶段 {stage}）"
                    )
                    logger.warning(
                        "[EvalRun] item_id=%d %s trace_steps=%d embed_executor=%s",
                        item.id, error, len(trace), embed_executor,
                    )
                else:
                    detail = str(exhausted.cause or "未知错误")[:220]
                    error = f"QA 失败（最后阶段 {stage}）：{detail}"
                    logger.warning("[EvalRun] item_id=%d %s", item.id, error)
                row = {
                    "item": item,
                    "answer": "",
                    "contexts": [],
                    "tokens_used": 0,
                    "pipeline_trace": trace,
                    "latency_ms": exhausted.elapsed_ms,
                    "error": error[:300],
                }

        run_item_id: int | None = None
        try:
            async with AsyncSessionLocal() as _sess:
                run_item_id = await _upsert_run_item(_sess, run_id, row)
                values = {
                    "eval_tokens_used": EvalRun.eval_tokens_used + row["tokens_used"],
                }
                # QA 异常不会进入评分阶段，但已是题目终态，计入任务进度。
                if row["error"]:
                    values["scored_items"] = EvalRun.scored_items + 1
                await _sess.execute(
                    update(EvalRun)
                    .where(EvalRun.id == run_id)
                    .values(**values)
                )
                await _sess.commit()
        except Exception as persist_err:
            logger.warning("[EvalRun] item_id=%d 即时落库失败: %s", item.id, persist_err)

        row["run_item_id"] = run_item_id
        return row

    _pipeline_start = time.time()
    qa_run_semaphore = asyncio.Semaphore(qa_concurrency)
    logger.info(
        "[EvalRun] run_id=%d 串行流水线启动：QA并发=%d 评分worker=%d 评分队列容量=%d "
        "指标构建依赖 embedding=%s",
        run_id,
        qa_concurrency,
        _score_concurrency,
        score_queue.maxsize,
        bool(ragas_embedding_payload),
    )

    qa_rows: list[QARow] = list(
        await _bounded_async_map(_ask_one, items, qa_concurrency)
    )
    # Phase 1 已全部落库后才执行 Phase 2：题目稳定经历
    # pending_answer → pending_score → scored/error，QA 与评分不会并发争抢依赖。
    workers = [
        asyncio.create_task(_score_worker(i))
        for i in range(_score_concurrency)
    ]
    for row in qa_rows:
        if row.get("answer") and row.get("run_item_id") is not None:
            await score_queue.put({"row": row, "run_item_id": row["run_item_id"]})
    for _ in range(_score_concurrency):
        await score_queue.put(_SCORE_SENTINEL)
    await asyncio.gather(*workers)

    _pipeline_elapsed = time.time() - _pipeline_start
    logger.info(
        "[EvalRun] run_id=%d 流水线完成：%d 题 QA，%d 题入评分（其中 %d 题有上下文），评分失败=%d，耗时=%.1fs",
        run_id,
        len(qa_rows),
        sum(1 for r in qa_rows if r.get("answer")),
        sum(1 for r in qa_rows if r.get("answer") and r.get("contexts")),
        score_fail_count,
        _pipeline_elapsed,
    )

    # ── 更新 EvalRun 聚合指标 ────────────────────────────────────────────────

    avg_ragas = _avg(scores_acc["ragas_score"])
    if avg_ragas is None:
        avg_ragas = 0.0  # 无可计入题时综合分为 0
    qa_error_count, qa_error_rate = _compute_qa_error_rate(qa_rows)
    qa_error_threshold = min(
        1.0, max(0.0, _job_settings.EVAL_QA_ERROR_RATE_THRESHOLD)
    )
    qa_gate_failed = qa_error_rate > qa_error_threshold

    async with AsyncSessionLocal() as session:
        run_obj = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one()
        # 题级状态已可精确表达 QA / 评分错误；run 级也必须反映不可用于
        # 指标对比的结果，不能在唯一题评分失败时仍显示「完成」。
        run_obj.status = "failed" if qa_gate_failed or score_fail_count else "done"
        run_obj.avg_faithfulness = _avg(scores_acc["faithfulness"])
        run_obj.avg_answer_relevancy = _avg(scores_acc["answer_relevancy"])
        run_obj.avg_context_precision = _avg(scores_acc["context_precision"])
        run_obj.avg_context_recall = _avg(scores_acc["context_recall"])
        run_obj.avg_ragas_score = avg_ragas
        run_obj.p95_latency_ms = _p95_latency_ms(qa_rows)
        run_obj.citation_coverage = _citation_coverage(qa_rows)
        run_obj.qa_error_rate = round(qa_error_rate, 4)
        run_obj.finished_at = datetime.now()
        error_parts: list[str] = []
        if qa_gate_failed:
            error_parts.append(
                f"QA 异常率 {qa_error_rate:.1%} 超过门槛 {qa_error_threshold:.1%}"
                f"（{qa_error_count}/{len(qa_rows)} 题）"
            )
        if score_fail_count:
            error_parts.append(f"{score_fail_count} 题 RAGAS 评分失败")
        run_obj.error_message = "；".join(error_parts) or None
        await session.commit()

    logger.info(
        "[EvalRun] run_id=%d 结束 status=%s | faith=%.3f ar=%.3f ctx_p=%.3f ctx_r=%.3f ragas=%.3f "
        "| qa_error_rate=%.3f p95=%sms citation=%.3f | tokens=%d",
        run_id,
        run_obj.status,
        _avg(scores_acc["faithfulness"]) or 0,
        _avg(scores_acc["answer_relevancy"]) or 0,
        _avg(scores_acc["context_precision"]) or 0,
        _avg(scores_acc["context_recall"]) or 0,
        avg_ragas,
        qa_error_rate,
        run_obj.p95_latency_ms or 0,
        run_obj.citation_coverage if run_obj.citation_coverage is not None else -1,
        sum(r["tokens_used"] for r in qa_rows),
    )


async def _ask_question(
    question: str,
    collection_config: dict[str, Any],
    retrieval_snapshot: dict[str, Any] | None = None,
    progress_callback: Any | None = None,
) -> tuple[str, list[str], int, list[dict[str, Any]], int]:
    """调用 QA 服务获取答案、检索上下文、token 用量与执行链路追踪。

    返回 (answer, contexts, tokens_used, pipeline_trace, latency_ms)。
    latency_ms 为单题 QA 墙钟耗时（含检索与生成），供 P95 统计。
    retrieval_snapshot 为创建时冻结的检索编排快照，优先于实时编排。
    """
    from foundation.domains.qa.services.chat.qa_service import DocumentQAService

    request = build_eval_qa_request(question, collection_config, retrieval_snapshot)

    qa_start = time.perf_counter()
    async with get_async_session_local()() as session:
        result = await DocumentQAService(session).qa(
            request, progress_callback=progress_callback
        )
    latency_ms = int((time.perf_counter() - qa_start) * 1000)

    answer: str = result.get("answer") or ""
    effective_contexts = result.get("effective_contexts") or []
    contexts: list[str] = [
        c.content if hasattr(c, "content") else c.get("content", "")
        for c in effective_contexts
        if (c.content if hasattr(c, "content") else c.get("content", ""))
    ]
    stats = result.get("stats")
    tokens_used: int = getattr(stats, "total_tokens", 0) if stats else 0
    pipeline_trace = [
        step.model_dump() if hasattr(step, "model_dump") else dict(step)
        for step in (getattr(stats, "pipeline_trace", None) or [])
    ]
    return answer, contexts, tokens_used, pipeline_trace, latency_ms


def build_eval_qa_request(
    question: str,
    collection_config: dict[str, Any],
    retrieval_snapshot: dict[str, Any] | None = None,
) -> Any:
    """构造与正常问答一致的评测请求：禁用自适应直答路由，检索编排按 run 快照覆盖。"""
    from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest

    return DocumentQARequest(
        question=question,
        force_rag=True,
        retrieval_overrides=dict(retrieval_snapshot) if isinstance(retrieval_snapshot, dict) else None,
        **collection_config,
    )


def get_async_session_local():
    from foundation.utils.app_context_util import get_async_session_local as _get
    return _get()


async def _mark_run_failed(run_id: int, reason: str) -> None:
    try:
        async with get_async_session_local()() as session:
            run = (await session.execute(select(EvalRun).where(EvalRun.id == run_id))).scalar_one_or_none()
            if run:
                run.status = "failed"
                run.error_message = reason
                run.finished_at = datetime.now()
                await session.commit()
    except Exception as e:
        logger.error("[EvalRun] 更新失败状态出错 run_id=%d: %s", run_id, e)
