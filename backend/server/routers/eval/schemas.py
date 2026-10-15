"""eval 域 HTTP 契约模型（与 openapi-draft.json tag=eval 的 schema 一一对应）。

说明：
- 分页信封复用 ``server.web.pagination.Page``（items/total/page/size）；
- ``ErrorBody`` + ``ERROR_RESPONSES``：每个操作显式声明 ``default`` 响应，
  使 FastAPI 不再自动追加 422（与目标契约「显式状态码 + default: ValidationError」口径一致）；
- 时间出参按 D8 口径统一为带时区 ISO8601 UTC（naive 列按原 UTC 输出）；
- 领域 ORM 行 → 视图模型的映射函数集中在文件末尾（eval_set/eval_set_item/
  eval_run/eval_run_item 四类）。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import Request
from pydantic import AfterValidator, BaseModel, Field, ValidationError

from server.bootstrap.errors import invalid_request

# ─── 公共工具 ────────────────────────────────────────────────────────────────


def _ensure_utc(value: datetime | None) -> datetime | None:
    """D8：naive 时间按原 UTC 口径补时区。"""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


UtcDateTime = Annotated[datetime | None, AfterValidator(_ensure_utc)]


class ErrorBody(BaseModel):
    """统一错误体（全局唯一结构，见 ``server/bootstrap/errors.py``）。"""

    code: str
    message: str
    detail: Any = None
    trace_id: str | None = None


ERROR_RESPONSES: dict[str, Any] = {
    "default": {
        "model": ErrorBody,
        "description": "参数校验失败（统一错误体，总览 §5.3）",
    }
}


async def json_payload(request: Request) -> Any:
    """读取 JSON 请求体；非合法 JSON 抛统一 422。"""
    try:
        return await request.json()
    except Exception as exc:
        raise invalid_request("请求体必须是合法 JSON") from exc


def validation_detail(exc: ValidationError) -> list[dict[str, Any]]:
    """pydantic 校验错误 → JSON 可序列化 detail。

    全局处理器直接 ``json.dumps`` 错误体（server/bootstrap/errors.py），而
    field_validator 抛出的 ValueError 会留在 ``ctx`` 里不可序列化，
    故这里逐项兜底转字符串。
    """
    def _safe(value: Any) -> Any:
        try:
            json.dumps(value)
            return value
        except (TypeError, ValueError):
            return str(value)

    return [
        {k: _safe(v) for k, v in err.items()} for err in exc.errors(include_url=False)
    ]


# ─── 评测集 ──────────────────────────────────────────────────────────────────


class EvalSetView(BaseModel):
    """评测集视图（draft EvalSetResp）。"""

    id: int
    name: str
    description: str | None = None
    item_count: int
    created_at: UtcDateTime = None


class EvalSetItemView(BaseModel):
    """评测题目视图（draft EvalSetItemResp）。"""

    id: int
    eval_set_id: int
    question: str
    ground_truth: str
    external_id: str | None = None
    raw_extra: dict[str, Any] | None = None
    created_at: UtcDateTime = None


class EvalItemsImportResult(BaseModel):
    """题目批量导入结果（draft EvalItemsImportResult）。"""

    added: int = Field(ge=0)


# ─── 评测任务 ────────────────────────────────────────────────────────────────


class EvalRunView(BaseModel):
    """评测任务视图（draft EvalRunResp，D9 评测任务页 13 列数据源）。

    未完成的聚合分（avg_* / qa_error_rate / p95_latency_ms / citation_coverage）
    保持 null；eval_set_name / retrieval_mode / judge_model 为联表/归档派生列。
    """

    id: int
    eval_set_id: int
    name: str | None = None
    llm_config_id: int | None = None
    judge_llm_parameters: dict[str, Any] | None = None
    judge_prompt_template_id: int | None = None
    collection_config: dict[str, Any] | None = None
    sample_config: dict[str, Any] | None = None
    retrieval_snapshot: dict[str, Any] | None = None
    status: str
    priority: int = 0
    total_items: int
    scored_items: int
    avg_faithfulness: float | None = None
    avg_answer_relevancy: float | None = None
    avg_context_precision: float | None = None
    avg_context_recall: float | None = None
    avg_ragas_score: float | None = None
    p95_latency_ms: int | None = None
    citation_coverage: float | None = None
    qa_error_rate: float | None = None
    eval_tokens_used: int
    error_message: str | None = None
    started_at: UtcDateTime = None
    finished_at: UtcDateTime = None
    created_at: UtcDateTime = None
    # D9 派生列
    eval_set_name: str | None = Field(
        default=None, description="D9 数据集列，由 eval_sets.name 联表派生"
    )
    retrieval_mode: str | None = Field(
        default=None,
        description="D9 模式列，从归档检索快照派生（未归档的历史 run 为 null）",
    )
    judge_model: str | None = Field(
        default=None, description="D9 详情中的 judge 模型展示名"
    )


class EvalRunItemView(BaseModel):
    """逐题评测结果视图（draft EvalRunItemResp，列表轻量化口径）。

    retrieved_contexts / pipeline_trace 为大字段，不随分页列表下发；
    列表仅携带 retrieved_context_count 供「命中 N 块」展示，分块正文
    由 getEvalRunItem 详情接口按需拉取。
    """

    id: int
    eval_run_id: int
    eval_set_item_id: int
    question: str
    ground_truth: str
    status: str
    generated_answer: str | None = None
    retrieved_context_count: int | None = None
    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_precision: float | None = None
    context_recall: float | None = None
    ragas_score: float | None = None
    item_tokens_used: int
    qa_latency_ms: int | None = None
    citation_markers: int | None = None
    citation_valid: bool | None = None
    error_message: str | None = None
    created_at: UtcDateTime = None


class EvalRunItemDetailView(EvalRunItemView):
    """单题详情视图（draft EvalRunItemDetailResp）：额外下发命中分块正文与链路追踪。"""

    retrieved_contexts: list[str] | None = None
    pipeline_trace: list[dict[str, Any]] | None = None


# ─── ORM 行 → 视图映射 ──────────────────────────────────────────────────────


def archived_retrieval_mode(run: Any) -> str | None:
    """D9 模式列：从 run 归档派生（collection_config 优先，retrieval_snapshot 兜底）。

    未归档模式的历史 run 返回 None；列表过滤口径（hybrid 回填）见
    ``EvalRunService.list_runs_page``。
    """
    config = run.collection_config if isinstance(run.collection_config, dict) else {}
    mode = config.get("retrieval_mode")
    if not mode and isinstance(run.retrieval_snapshot, dict):
        mode = run.retrieval_snapshot.get("retrieval_mode")
    return str(mode) if mode else None


def eval_set_view(row: Any) -> EvalSetView:
    return EvalSetView(
        id=row.id,
        name=row.name,
        description=row.description,
        item_count=row.item_count,
        created_at=row.created_at,
    )


def eval_set_item_view(row: Any) -> EvalSetItemView:
    return EvalSetItemView(
        id=row.id,
        eval_set_id=row.eval_set_id,
        question=row.question,
        ground_truth=row.ground_truth,
        external_id=row.external_id,
        raw_extra=row.raw_extra,
        created_at=row.created_at,
    )


def eval_run_view(entry: Any) -> EvalRunView:
    """EvalRunWithMeta（或同形对象）→ EvalRunView。"""
    run = entry.run
    return EvalRunView(
        id=run.id,
        eval_set_id=run.eval_set_id,
        name=run.name,
        llm_config_id=run.llm_config_id,
        judge_llm_parameters=run.judge_llm_parameters,
        judge_prompt_template_id=run.judge_prompt_template_id,
        collection_config=run.collection_config,
        sample_config=run.sample_config,
        retrieval_snapshot=run.retrieval_snapshot,
        status=run.status,
        priority=run.priority,
        total_items=run.total_items,
        scored_items=run.scored_items,
        avg_faithfulness=run.avg_faithfulness,
        avg_answer_relevancy=run.avg_answer_relevancy,
        avg_context_precision=run.avg_context_precision,
        avg_context_recall=run.avg_context_recall,
        avg_ragas_score=run.avg_ragas_score,
        p95_latency_ms=run.p95_latency_ms,
        citation_coverage=run.citation_coverage,
        qa_error_rate=run.qa_error_rate,
        eval_tokens_used=run.eval_tokens_used,
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
        eval_set_name=entry.eval_set_name,
        retrieval_mode=archived_retrieval_mode(run),
        judge_model=entry.judge_model,
    )


def eval_run_item_view(row: Any) -> EvalRunItemView:
    return EvalRunItemView(
        id=row.id,
        eval_run_id=row.eval_run_id,
        eval_set_item_id=row.eval_set_item_id,
        question=row.question,
        ground_truth=row.ground_truth,
        status=row.status,
        generated_answer=row.generated_answer,
        retrieved_context_count=(
            len(row.retrieved_contexts)
            if row.retrieved_contexts is not None
            else None
        ),
        faithfulness=row.faithfulness,
        answer_relevancy=row.answer_relevancy,
        context_precision=row.context_precision,
        context_recall=row.context_recall,
        ragas_score=row.ragas_score,
        item_tokens_used=row.item_tokens_used,
        qa_latency_ms=row.qa_latency_ms,
        citation_markers=row.citation_markers,
        citation_valid=row.citation_valid,
        error_message=row.error_message,
        created_at=row.created_at,
    )


def eval_run_item_detail_view(row: Any) -> EvalRunItemDetailView:
    return EvalRunItemDetailView(
        **eval_run_item_view(row).model_dump(),
        retrieved_contexts=row.retrieved_contexts,
        pipeline_trace=row.pipeline_trace,
    )
