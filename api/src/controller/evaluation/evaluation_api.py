"""
评估 API
提供评估批次的创建、列表、详情、趋势和删除接口，以及用户反馈统计。
支持通过 UI 触发异步评估任务（EvaluationTask），使用 FastAPI BackgroundTasks 后台执行。
"""

import os
import json
import random
import time
import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.api_logger import log_api_call
from src.core.database import AsyncSessionLocal, get_session
from src.core.config import DB_POOL_SIZE
from src.core.logging import setup_logger
from src.schemas.evaluation.dto.eval_run_dto import EvaluationResultCreate, EvaluationRunCreate, FeedbackStats
from src.schemas.evaluation.req.eval_set_req import EvaluationTaskCreate
from src.schemas.evaluation.resp.eval_run_resp import EvaluationRunInfo, EvaluationRunListResponse, EvaluationResultListResponse, EvaluationResultInfo, EvaluationTrendPoint, EvaluationTrendResponse
from src.schemas.evaluation.resp.eval_set_resp import EvaluationBaselineInfo, EvaluationTaskInfo, EvaluationTaskListResponse
from src.models.llm_config import LLMConfig
from src.models.qa_config_defaults import QAConfigDefaults
from src.services.evaluation.eval_judge_service import JudgeConfig, run_ragas_eval_in_thread
from src.services.evaluation.eval_metrics_service import (
    compute_retrieval_metrics,
    compute_rouge_l,
    compute_bleu,
    compute_answer_f1,
)
from src.services.pipeline.similarity_search_service import SimilaritySearchService
from src.services.evaluation.eval_set_service import EvalSetService
from src.services.evaluation.evaluation_service import EvaluationService

logger = setup_logger(__name__)


@dataclass
class _Phase1Result:
    """Holds Phase 1 (RAG execution) output, keeping ephemeral RAGAS fields separate
    from the persisted metrics dict so they never risk leaking into DB writes."""
    metrics: dict          # Fields to persist: question, answer_preview, scores, etc.
    answer: str            # Full answer text (for RAGAS Phase 2 — not persisted)
    ctx_texts: list        # Context texts (for RAGAS Phase 2 — not persisted)


router = APIRouter(prefix="/evaluations", tags=["Evaluation"])
# 后台任务不再长期持有连接，并发上限主要受 RAG HTTP 回调占用的连接数约束
_default_eval_concurrency = max(1, min(6, DB_POOL_SIZE - 1))
EVAL_MAX_CONCURRENCY = max(1, int(os.getenv("EVAL_MAX_CONCURRENCY", str(_default_eval_concurrency))))
EVAL_MAX_SAMPLE_SIZE = max(1, int(os.getenv("EVAL_MAX_SAMPLE_SIZE", "500")))
EVAL_RESULT_FLUSH_SIZE = max(1, int(os.getenv("EVAL_RESULT_FLUSH_SIZE", "10")))
METRIC_KEYS = (
    "keyword_recall",
    "context_hit_rate",
    "mrr",
    "ndcg",
    "map_score",
    "recall_at_k",
    "hits_at_k",
    "rouge_l",
    "bleu",
    "answer_f1",
    "answer_relevance",
    "faithfulness",
    "context_precision",
    "context_recall",
    "latency_s",
)
RUN_METRIC_KEYS = (
    "avg_keyword_recall",
    "avg_context_hit_rate",
    "avg_mrr",
    "avg_ndcg",
    "avg_map",
    "avg_recall_at_k",
    "avg_hits_at_k",
    "avg_rouge_l",
    "avg_bleu",
    "avg_answer_f1",
    "avg_answer_relevance",
    "avg_faithfulness",
    "avg_context_precision",
    "avg_context_recall",
    "avg_latency_s",
)


def _attach_run_baseline_fields(run, baseline_run_id: Optional[int]):
    payload = EvaluationRunInfo.model_validate(run).model_dump()
    payload["baseline_run_id"] = baseline_run_id
    payload["is_baseline"] = baseline_run_id == run.id if baseline_run_id is not None else False
    return payload


def _attach_trend_baseline_fields(run, baseline_run_id: Optional[int]):
    payload = EvaluationTrendPoint.model_validate(run).model_dump()
    payload["baseline_run_id"] = baseline_run_id
    payload["is_baseline"] = baseline_run_id == run.id if baseline_run_id is not None else False
    return payload


def _build_result_delta_payload(result, baseline_result, baseline_run_id: Optional[int]):
    payload = EvaluationResultInfo.model_validate(result).model_dump()
    payload["baseline_run_id"] = baseline_run_id
    if baseline_result is None:
        payload["baseline_metrics"] = None
        payload["metric_deltas"] = None
        return payload

    baseline_metrics = {key: getattr(baseline_result, key, None) for key in METRIC_KEYS}
    metric_deltas = {}
    for key in METRIC_KEYS:
        current_val = getattr(result, key, None)
        baseline_val = getattr(baseline_result, key, None)
        metric_deltas[key] = (
            None if current_val is None or baseline_val is None else round(current_val - baseline_val, 4)
        )
    payload["baseline_metrics"] = baseline_metrics
    payload["metric_deltas"] = metric_deltas
    return payload


def _sort_results_with_baseline(items: list[dict], sort_by: Optional[str], metric: Optional[str]) -> list[dict]:
    if sort_by != "regression" or not metric:
        return items

    def _sort_key(item: dict):
        deltas = item.get("metric_deltas") or {}
        delta = deltas.get(metric)
        current = item.get(metric)
        if delta is None:
            return (1, 0.0, current or 0.0, item.get("id", 0))
        direction = -delta if metric == "latency_s" else delta
        return (0, direction, current or 0.0, item.get("id", 0))

    return sorted(items, key=_sort_key)


def _context_keyword_recall(contexts: list, keywords: list[str]) -> float:
    """检查 expected_keywords 在检索上下文中的命中比例（无 LLM，快速基线）。"""
    if not keywords:
        return 1.0
    combined = " ".join(
        ctx.get("content", ctx.get("text", "")).lower()
        for ctx in contexts
    )
    hits = sum(1 for kw in keywords if kw.lower() in combined)
    return hits / len(keywords)


def _keyword_recall(combined_context: str, keywords: list[str]) -> float:
    """Test-compatible variant: accepts combined text string instead of context dicts."""
    if not keywords:
        return 1.0
    text = combined_context.lower()
    hits = sum(1 for kw in keywords if kw.lower() in text)
    return hits / len(keywords)


def _context_texts(contexts: list) -> list[str]:
    """Extract plain text strings from context dicts for RAGAS input."""
    return [ctx.get("content", ctx.get("text", "")) for ctx in contexts if ctx]


def _effective_eval_contexts(payload: dict, fallback_contexts: list[str]) -> list[str]:
    contexts: list[str] = []

    for item in payload.get("effective_contexts") or []:
        if not isinstance(item, dict):
            continue
        content = (item.get("content") or "").strip()
        if content:
            contexts.append(content)

    memory_context = (payload.get("memory_context_used") or "").strip()
    if memory_context:
        contexts.insert(0, memory_context)

    return contexts or fallback_contexts


def _extract_search_results(search_results) -> list:
    if isinstance(search_results, dict):
        results = search_results.get("results", [])
        return results if isinstance(results, list) else []
    if isinstance(search_results, list):
        return search_results
    return []


def _normalize_sample_size(sample_size: Optional[int], total: int) -> int:
    if total <= 0:
        return 0
    size = sample_size or EVAL_MAX_SAMPLE_SIZE
    size = max(1, min(size, EVAL_MAX_SAMPLE_SIZE))
    return min(size, total)


def _select_eval_questions(questions: list, payload: EvaluationTaskCreate) -> tuple[list, int]:
    selected = list(questions)
    if payload.sample_strategy == "category":
        selected_categories = [item.strip() for item in payload.selected_categories if item.strip()]
        if not selected_categories:
            raise ValueError("分类抽样必须至少选择一个分类")
        selected = [q for q in selected if (q.category or "") in selected_categories]
    total_candidates = len(selected)
    sample_size = _normalize_sample_size(payload.sample_size, total_candidates)
    if sample_size == 0:
        return [], total_candidates
    if payload.sample_strategy == "head":
        return selected[:sample_size], total_candidates
    if sample_size >= total_candidates:
        return selected, total_candidates
    return random.sample(selected, sample_size), total_candidates


async def _load_judge_config(
    session,
    payload: "EvaluationTaskCreate",
    embed_fn=None,
) -> Optional[JudgeConfig]:
    """Build a JudgeConfig from the active QAConfigDefaults.evaluation_llm_config."""
    if not payload.judge_enabled:
        return None

    from sqlalchemy import select as _select

    # Load active QAConfigDefaults to get evaluation LLM config
    qa_defaults = (
        await session.execute(
            _select(QAConfigDefaults).where(
                QAConfigDefaults.is_active == True,
                QAConfigDefaults.deleted_flag == False,
            ).order_by(QAConfigDefaults.updated_at.desc()).limit(1)
        )
    ).scalar_one_or_none()

    if not qa_defaults or not qa_defaults.evaluation_llm_config:
        logger.warning("[judge] 未找到评估 LLM 配置，跳过 RAGAS 评估")
        return None

    eval_llm_cfg = qa_defaults.evaluation_llm_config
    llm_config_id = eval_llm_cfg.get("llm_config_id")
    llm_parameters: dict = eval_llm_cfg.get("llm_parameters") or {}

    if not llm_config_id:
        logger.warning("[judge] evaluation_llm_config 缺少 llm_config_id，跳过 RAGAS 评估")
        return None

    llm_row = (
        await session.execute(
            _select(LLMConfig).where(
                LLMConfig.id == llm_config_id,
                LLMConfig.deleted_flag == False,
                LLMConfig.is_enabled == True,
            )
        )
    ).scalar_one_or_none()

    if not llm_row:
        logger.warning("[judge] 评估 LLM 配置 id=%s 未找到或已禁用，跳过 RAGAS 评估", llm_config_id)
        return None

    # 兼容三种 shape：
    #   - 双层（新）：{"default_parameters": {"max_tokens": N}, "provider_extra": {...}}
    #   - 平铺（旧）：{"max_tokens": N, ...}
    #   - 极旧别名：{"max_token": N}
    if "default_parameters" in llm_parameters or "provider_extra" in llm_parameters:
        nested_defaults = llm_parameters.get("default_parameters") or {}
        max_tokens = (
            nested_defaults.get("max_tokens")
            or nested_defaults.get("max_completion_tokens")
        )
    else:
        max_tokens = (
            llm_parameters.get("max_tokens")
            or llm_parameters.get("max_completion_tokens")
            or llm_parameters.get("max_token")
        )

    return JudgeConfig(
        llm_config=llm_row,
        embedding_provider=payload.embedding_provider,
        embedding_model=payload.embedding_model,
        embed_fn=embed_fn,
        max_tokens=int(max_tokens) if max_tokens else None,
    )


async def _load_judge_config_with_short_session(
    payload: "EvaluationTaskCreate",
    embed_fn=None,
) -> Optional[JudgeConfig]:
    """短生命周期 session 版本的 _load_judge_config。"""
    async with AsyncSessionLocal() as session:
        return await _load_judge_config(session, payload, embed_fn=embed_fn)


def _avg_or_none(total: float, count: int) -> Optional[float]:
    if count <= 0:
        return None
    return total / count


def _build_run_metric_snapshot(stats: dict, total_questions: int) -> dict:
    processed_count = stats["processed_count"]
    return {
        "total_questions": total_questions,
        "success_count": stats["success_count"],
        "avg_latency_s": (stats["latency_sum"] / processed_count) if processed_count else 0.0,
        "avg_keyword_recall": _avg_or_none(stats["keyword_recall_sum"], stats["keyword_recall_count"]),
        "avg_context_hit_rate": _avg_or_none(stats["context_hit_sum"], stats["context_hit_count"]),
        "avg_mrr": _avg_or_none(stats["mrr_sum"], stats["mrr_count"]),
        "avg_ndcg": _avg_or_none(stats["ndcg_sum"], stats["ndcg_count"]),
        "avg_map": _avg_or_none(stats["map_sum"], stats["map_count"]),
        "avg_recall_at_k": _avg_or_none(stats["recall_at_k_sum"], stats["recall_at_k_count"]),
        "avg_hits_at_k": _avg_or_none(stats["hits_at_k_sum"], stats["hits_at_k_count"]),
        "avg_rouge_l": _avg_or_none(stats["rouge_l_sum"], stats["rouge_l_count"]),
        "avg_bleu": _avg_or_none(stats["bleu_sum"], stats["bleu_count"]),
        "avg_answer_f1": _avg_or_none(stats["answer_f1_sum"], stats["answer_f1_count"]),
        "avg_answer_relevance": _avg_or_none(stats["answer_relevance_sum"], stats["answer_relevance_count"]),
        "avg_faithfulness": _avg_or_none(stats["faithfulness_sum"], stats["faithfulness_count"]),
        "avg_context_precision": _avg_or_none(stats["context_precision_sum"], stats["context_precision_count"]),
        "avg_context_recall": _avg_or_none(stats["context_recall_sum"], stats["context_recall_count"]),
    }


def _accumulate_run_metrics(stats: dict, result: dict) -> None:
    stats["processed_count"] += 1
    stats["latency_sum"] += result["latency_s"] or 0.0
    if not result["error"]:
        stats["success_count"] += 1
    elif not stats["first_error"]:
        stats["first_error"] = result["error"]

    metric_fields = (
        ("keyword_recall", "keyword_recall_sum", "keyword_recall_count"),
        ("context_hit_rate", "context_hit_sum", "context_hit_count"),
        ("mrr", "mrr_sum", "mrr_count"),
        ("ndcg", "ndcg_sum", "ndcg_count"),
        ("map_score", "map_sum", "map_count"),
        ("recall_at_k", "recall_at_k_sum", "recall_at_k_count"),
        ("hits_at_k", "hits_at_k_sum", "hits_at_k_count"),
        ("rouge_l", "rouge_l_sum", "rouge_l_count"),
        ("bleu", "bleu_sum", "bleu_count"),
        ("answer_f1", "answer_f1_sum", "answer_f1_count"),
        ("answer_relevance", "answer_relevance_sum", "answer_relevance_count"),
        ("faithfulness", "faithfulness_sum", "faithfulness_count"),
        ("context_precision", "context_precision_sum", "context_precision_count"),
        ("context_recall", "context_recall_sum", "context_recall_count"),
    )
    for field_name, sum_key, count_key in metric_fields:
        value = result.get(field_name)
        if value is not None:
            stats[sum_key] += value
            stats[count_key] += 1


async def _flush_result_batch(
    *,
    task_id: int,
    run_id: int,
    total_questions: int,
    pending_results: list[dict],
    stats: dict,
) -> None:
    """用短生命周期 session 批量落库评估结果并更新进度。"""
    async with AsyncSessionLocal() as session:
        svc = EvaluationService(session)
        if pending_results:
            await svc.append_run_results(
                run_id,
                [EvaluationResultCreate(**item) for item in pending_results],
            )
            pending_results.clear()

        await svc.update_run_metrics(run_id, **_build_run_metric_snapshot(stats, total_questions))
        processed_count = stats["processed_count"]
        progress = int(processed_count / total_questions * 100) if total_questions else 0
        await svc.update_task(
            task_id,
            progress=progress,
            progress_detail=f"{processed_count}/{total_questions} 完成，结果已落库",
            run_id=run_id,
        )


async def _run_eval_task(task_id: int, payload: EvaluationTaskCreate, token: str) -> None:
    """后台异步执行评估任务。每次 DB 操作使用短生命周期 session，不跨 I/O 持有连接。"""
    run_id: Optional[int] = None

    # ── 初始化：更新任务状态 ──────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        svc = EvaluationService(session)
        await svc.update_task(task_id, status="running", progress=0, progress_detail="初始化中")
    logger.info(
        "[评估任务] 任务开始 任务ID=%d 评估集ID=%d 知识库=%s",
        task_id, payload.eval_set_id, payload.collection_name,
    )

    # ── 加载评估集题目 ────────────────────────────────────────────────────
    async with AsyncSessionLocal() as session:
        eval_set_svc = EvalSetService(session)
        questions = await eval_set_svc.list_all_questions(payload.eval_set_id)
    if not questions:
        async with AsyncSessionLocal() as session:
            await EvaluationService(session).update_task(task_id, status="failed", error_message="评估集无题目")
        return

    try:
        sampled_questions, total_candidates = _select_eval_questions(questions, payload)
    except ValueError as exc:
        async with AsyncSessionLocal() as session:
            await EvaluationService(session).update_task(task_id, status="failed", error_message=str(exc)[:500])
        return
    if not sampled_questions:
        async with AsyncSessionLocal() as session:
            await EvaluationService(session).update_task(task_id, status="failed", error_message="没有可用于评估的题目")
        return

    async with AsyncSessionLocal() as session:
        await EvaluationService(session).update_task(
            task_id,
            progress=0,
            progress_detail=f"已采样 {len(sampled_questions)}/{total_candidates} 题",
            total_candidates=total_candidates,
            actual_sample_size=len(sampled_questions),
        )
    logger.info(
        "[评估任务] 采样完成 候选=%d 采样=%d 策略=%s 并发=%d",
        total_candidates, len(sampled_questions), payload.sample_strategy, EVAL_MAX_CONCURRENCY,
    )

    api_url = os.getenv("INTERNAL_API_URL", "http://localhost:8080")

    try:
        # ── 预加载 judge 配置（短 session） ──────────────────────────────────
        embed_fn = None
        if payload.judge_enabled:
            try:
                async with AsyncSessionLocal() as session:
                    sim_svc = SimilaritySearchService(session)
                    embed_fn = await sim_svc.create_embed_fn(
                        payload.embedding_provider,
                        payload.embedding_model,
                    )
            except Exception as exc:
                logger.warning("[judge] embed_fn 创建失败，AnswerRelevancy 可能不准: %s", exc)

        judge_cfg = await _load_judge_config_with_short_session(payload, embed_fn=embed_fn)

        # ── 获取评估集信息（短 session） ─────────────────────────────────────
        async with AsyncSessionLocal() as session:
            eval_set = await EvalSetService(session).get_set(payload.eval_set_id)
        run_payload = EvaluationRunCreate(
            name=f"task-{task_id}",
            eval_set_name=eval_set.name if eval_set else f"eval_set_{payload.eval_set_id}",
            collection_name=payload.collection_name,
            llm_provider=payload.llm_provider,
            llm_model=payload.llm_model,
            embedding_provider=payload.embedding_provider,
            embedding_model=payload.embedding_model,
            rerank_enabled=payload.rerank_enabled,
            eval_mode=payload.eval_mode,
            sample_size=len(sampled_questions),
            sample_strategy=payload.sample_strategy,
            selected_categories_text=json.dumps(payload.selected_categories, ensure_ascii=False) if payload.selected_categories else None,
            total_candidates=total_candidates,
            total_questions=len(sampled_questions),
            success_count=0,
            avg_latency_s=0.0,
            avg_keyword_recall=None,
            avg_context_hit_rate=None,
            avg_mrr=None,
            avg_ndcg=None,
            avg_map=None,
            avg_recall_at_k=None,
            avg_hits_at_k=None,
            avg_rouge_l=None,
            avg_bleu=None,
            avg_answer_f1=None,
            avg_answer_relevance=None,
            avg_faithfulness=None,
            avg_context_precision=None,
            avg_context_recall=None,
            results=[],
        )

        # ── 创建空批次（短 session） ────────────────────────────────────────
        async with AsyncSessionLocal() as session:
            svc = EvaluationService(session)
            run = await svc.create_empty_run(run_payload)
            run_id = run.id
            await svc.update_task(task_id, run_id=run_id, progress_detail="评估批次已创建，准备执行")

        semaphore = asyncio.Semaphore(EVAL_MAX_CONCURRENCY)
        pending_results: list[dict] = []
        stats = {
            "processed_count": 0,
            "success_count": 0,
            "latency_sum": 0.0,
            "keyword_recall_sum": 0.0,
            "keyword_recall_count": 0,
            "context_hit_sum": 0.0,
            "context_hit_count": 0,
            "mrr_sum": 0.0,
            "mrr_count": 0,
            "ndcg_sum": 0.0,
            "ndcg_count": 0,
            "map_sum": 0.0,
            "map_count": 0,
            "recall_at_k_sum": 0.0,
            "recall_at_k_count": 0,
            "hits_at_k_sum": 0.0,
            "hits_at_k_count": 0,
            "rouge_l_sum": 0.0,
            "rouge_l_count": 0,
            "bleu_sum": 0.0,
            "bleu_count": 0,
            "answer_f1_sum": 0.0,
            "answer_f1_count": 0,
            "answer_relevance_sum": 0.0,
            "answer_relevance_count": 0,
            "faithfulness_sum": 0.0,
            "faithfulness_count": 0,
            "context_precision_sum": 0.0,
            "context_precision_count": 0,
            "context_recall_sum": 0.0,
            "context_recall_count": 0,
            "first_error": None,
        }

        async def _evaluate_question(client: httpx.AsyncClient, q) -> _Phase1Result:
            async with semaphore:
                t0 = time.monotonic()
                answer = ""
                contexts = []
                effective_contexts: list[str] = []
                error = None
                try:
                    resp = await client.post(
                        f"{api_url}/api/v1/document-qa/search",
                        json={
                            "provider": payload.provider,
                            "vector_db_name": payload.vector_db_name,
                            "collection_name": payload.collection_name,
                            "question": q.question,
                            "scenario": "evaluation",
                            "embedding_provider": payload.embedding_provider,
                            "embedding_model": payload.embedding_model,
                            "llm_provider": payload.llm_provider,
                            "llm_model": payload.llm_model,
                        },
                        headers={"Authorization": f"Bearer {token}"},
                    )
                    if resp.status_code == 200:
                        data = resp.json().get("data", {})
                        answer = data.get("answer", "")
                        contexts = _extract_search_results(data.get("search_results"))
                        effective_contexts = _effective_eval_contexts(
                            data,
                            _context_texts(contexts),
                        )
                    elif resp.status_code == 422:
                        try:
                            detail = resp.json().get("detail", "")
                        except Exception:
                            detail = resp.text
                        raise ValueError(
                            f"评估任务检索配置无效: {detail or 'document-qa/search 返回 422'}"
                        )
                    else:
                        error = f"HTTP {resp.status_code}"
                except Exception as exc:
                    error = str(exc)
                    if isinstance(exc, ValueError):
                        raise

                latency = time.monotonic() - t0
                keywords = [kw.strip() for kw in (q.expected_keywords or "").split(",") if kw.strip()]
                ctx_texts = effective_contexts or _context_texts(contexts)
                reference = q.reference_answer or ""

                # ── 提取检索结果的 doc_id 和分数（用于 ranx 方案B）────────
                # 同步过滤 ID 和分数，避免 zip 偏移；处理 0.0 分数被视为 False 的问题
                retrieved_data = []
                for ctx in contexts:
                    doc_id = ctx.get("id")
                    if not doc_id:
                        continue
                    # 优先取 score，若不存在或 None 则取 rerank_score，最后保底 0.0
                    s = ctx.get("score")
                    if s is None:
                        s = ctx.get("rerank_score")
                    retrieved_data.append((doc_id, float(s if s is not None else 0.0)))

                retrieved_doc_ids = [x[0] for x in retrieved_data]
                retrieved_scores = [x[1] for x in retrieved_data]

                relevant_doc_ids = None
                raw_rdids = getattr(q, "relevant_doc_ids", None)
                if raw_rdids:
                    try:
                        relevant_doc_ids = json.loads(raw_rdids)
                    except Exception:
                        pass

                # ── 无LLM指标计算（ranx 统一调用）──────────────────────
                mrr_val = ndcg_val = map_val = recall_at_k_val = hits_at_k_val = context_hit = None
                mc = payload.metric_config
                if mc.enable_retrieval_ranking:
                    # Ranking 指标应只使用原始检索结果，排除 memory 等注入的影响
                    raw_ctx_texts = _context_texts(contexts)
                    ret = compute_retrieval_metrics(
                        raw_ctx_texts, keywords,
                        retrieved_doc_ids=retrieved_doc_ids or None,
                        retrieved_scores=retrieved_scores or None,
                        relevant_doc_ids=relevant_doc_ids,
                        k=5,
                    )
                    context_hit = ret.get("precision_at_k")
                    mrr_val = ret.get("mrr")
                    ndcg_val = ret.get("ndcg")
                    map_val = ret.get("map")
                    recall_at_k_val = ret.get("recall_at_k")
                    hits_at_k_val = ret.get("hits_at_k")

                rouge_l_val = bleu_val = answer_f1_val = None
                if mc.enable_generation_text and reference and answer is not None and not error:
                    rouge_l_val = compute_rouge_l(answer, reference)
                    bleu_val = compute_bleu(answer, reference)
                    answer_f1_val = compute_answer_f1(answer, reference)

                metrics = {
                    "question_id": str(q.id),
                    "category": q.category or "",
                    "question": q.question,
                    "reference_answer": reference or None,
                    "answer_preview": answer[:200],
                    "latency_s": latency,
                    "context_count": len(contexts),
                    "keyword_recall": _context_keyword_recall(contexts, keywords),
                    "context_hit_rate": context_hit,
                    "mrr": mrr_val,
                    "ndcg": ndcg_val,
                    "map_score": map_val,
                    "recall_at_k": recall_at_k_val,
                    "hits_at_k": hits_at_k_val,
                    "rouge_l": rouge_l_val,
                    "bleu": bleu_val,
                    "answer_f1": answer_f1_val,
                    "answer_relevance": None,
                    "faithfulness": None,
                    "context_precision": None,
                    "context_recall": None,
                    "error": error,
                }
                return _Phase1Result(metrics=metrics, answer=answer, ctx_texts=ctx_texts)

        # ── Phase 1: 并发执行评估（HTTP 调用期间不持有任何 DB 连接） ─────────
        phase1_results: list[_Phase1Result] = []

        async with httpx.AsyncClient(timeout=60) as client:
            tasks = [asyncio.create_task(_evaluate_question(client, q)) for q in sampled_questions]
            try:
                for done in asyncio.as_completed(tasks):
                    p1 = await done
                    phase1_results.append(p1)
                    pending_results.append(p1.metrics)
                    _accumulate_run_metrics(stats, p1.metrics)
                    if len(pending_results) >= EVAL_RESULT_FLUSH_SIZE:
                        await _flush_result_batch(
                            task_id=task_id,
                            run_id=run_id,
                            total_questions=len(sampled_questions),
                            pending_results=pending_results,
                            stats=stats,
                        )
            except ValueError:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                finished = await asyncio.gather(*tasks, return_exceptions=True)
                seen_ids = {p.metrics["question_id"] for p in phase1_results}
                for r in finished:
                    if isinstance(r, _Phase1Result) and r.metrics["question_id"] not in seen_ids:
                        phase1_results.append(r)
                if pending_results:
                    await _flush_result_batch(
                        task_id=task_id,
                        run_id=run_id,
                        total_questions=len(sampled_questions),
                        pending_results=pending_results,
                        stats=stats,
                    )
                raise

        await _flush_result_batch(
            task_id=task_id,
            run_id=run_id,
            total_questions=len(sampled_questions),
            pending_results=pending_results,
            stats=stats,
        )

        if stats["success_count"] == 0:
            raise RuntimeError(stats["first_error"] or "所有评估题目执行失败")

        # ── Phase 2: RAGAS batch evaluation ───────────────────────────────
        if judge_cfg is not None:
            async with AsyncSessionLocal() as session:
                await EvaluationService(session).update_task(
                    task_id,
                    progress=95,
                    progress_detail="RAGAS 指标计算中（LLM-as-Judge）...",
                )
            success_items = [p for p in phase1_results if not p.metrics.get("error")]
            if success_items:
                ragas_input = [
                    {
                        "question": p.metrics["question"],
                        "answer": p.answer,
                        "contexts": p.ctx_texts,
                        "reference_answer": p.metrics.get("reference_answer") or "",
                    }
                    for p in success_items
                ]
                try:
                    ragas_metrics = await asyncio.to_thread(
                        run_ragas_eval_in_thread, ragas_input, judge_cfg
                    )
                    metrics_by_qid = {
                        success_items[i].metrics["question_id"]: ragas_metrics[i]
                        for i in range(len(success_items))
                    }
                    async with AsyncSessionLocal() as session:
                        svc = EvaluationService(session)
                        await svc.update_results_ragas_metrics(run_id, metrics_by_qid)
                        await svc.recalculate_run_averages(run_id)
                    logger.info(
                        "[RAGAS] Phase 2 完成 run_id=%d 评估题数=%d",
                        run_id, len(success_items),
                    )
                except Exception as exc:
                    logger.warning(
                        "[RAGAS] Phase 2 失败，已跳过（不影响主流程） run_id=%d error=%s",
                        run_id, exc,
                    )

        async with AsyncSessionLocal() as session:
            await EvaluationService(session).update_task(
                task_id,
                status="done",
                progress=100,
                run_id=run_id,
                progress_detail="评估完成",
            )
        avg_latency = (stats["latency_sum"] / stats["processed_count"]) if stats["processed_count"] else 0.0
        logger.info(
            "[评估任务] 任务完成 任务ID=%d 批次ID=%d 总题数=%d 成功=%d 平均耗时=%.2fs",
            task_id, run_id, len(sampled_questions), stats["success_count"], avg_latency,
        )
    except Exception as e:
        failure_detail = str(e)[:500]
        logger.error(
            "[评估任务] 任务失败 任务ID=%d 错误=%s", task_id, failure_detail, exc_info=True,
        )
        if run_id is not None and "pending_results" in locals() and pending_results:
            await _flush_result_batch(
                task_id=task_id,
                run_id=run_id,
                total_questions=len(sampled_questions),
                pending_results=pending_results,
                stats=stats,
            )
        async with AsyncSessionLocal() as session:
            if run_id is not None:
                await EvaluationService(session).update_task(
                    task_id,
                    status="failed",
                    run_id=run_id,
                    error_message=failure_detail,
                    progress_detail="评估失败，已保留部分结果",
                )
            else:
                await EvaluationService(session).update_task(task_id, status="failed", error_message=failure_detail)


@router.post("/tasks", response_model=EvaluationTaskInfo)
@log_api_call
async def create_evaluation_task(
    payload: EvaluationTaskCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """创建并异步执行评估任务。同一 eval_set + collection 同时只允许一个运行中任务（409）。"""
    if payload.sample_size > EVAL_MAX_SAMPLE_SIZE:
        raise HTTPException(status_code=400, detail=f"sample_size 不能超过 {EVAL_MAX_SAMPLE_SIZE}")
    if payload.sample_strategy not in {"random", "head", "category"}:
        raise HTTPException(status_code=400, detail="sample_strategy 仅支持 random/head/category")
    if payload.sample_strategy == "category" and not [item for item in payload.selected_categories if item.strip()]:
        raise HTTPException(status_code=400, detail="分类抽样必须至少选择一个分类")
    service = EvaluationService(session)
    if await service.has_running_task(payload.eval_set_id, payload.collection_name):
        raise HTTPException(status_code=409, detail="该评估集正在运行，请等待完成后重试")
    task = await service.create_task(payload)
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    background_tasks.add_task(_run_eval_task, task.id, payload, token)
    return EvaluationTaskInfo.model_validate(task)


@router.get("/tasks", response_model=EvaluationTaskListResponse)
async def list_evaluation_tasks(
    page: int = 1,
    page_size: int = 20,
    session: AsyncSession = Depends(get_session),
):
    """列出评估任务（最新在前）。"""
    service = EvaluationService(session)
    items, total = await service.list_tasks(page, page_size)
    return {"items": [EvaluationTaskInfo.model_validate(t) for t in items], "total": total}


@router.get("/tasks/{task_id}", response_model=EvaluationTaskInfo)
async def get_evaluation_task(
    task_id: int,
    session: AsyncSession = Depends(get_session),
):
    """获取单个评估任务的当前状态（用于前端轮询进度）。"""
    service = EvaluationService(session)
    task = await service.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return EvaluationTaskInfo.model_validate(task)


@router.post("", response_model=EvaluationRunInfo)
async def create_evaluation_run(
    payload: EvaluationRunCreate,
    session: AsyncSession = Depends(get_session),
):
    """创建评估批次（含所有逐题结果）。eval_runner --persist 调用此接口。"""
    service = EvaluationService(session)
    run = await service.create_run(payload)
    return EvaluationRunInfo.model_validate(run)


@router.get("", response_model=EvaluationRunListResponse)
async def list_evaluation_runs(
    page: int = 1,
    page_size: int = 20,
    collection_name: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    """列出评估批次（分页，可按 collection_name 过滤）。"""
    service = EvaluationService(session)
    items, total = await service.list_runs(page, page_size, collection_name)
    baselines = await service.get_baselines_map([item.collection_name for item in items])
    return {
        "items": [
            _attach_run_baseline_fields(
                r,
                baselines.get(r.collection_name).run_id if baselines.get(r.collection_name) else None,
            )
            for r in items
        ],
        "total": total,
    }


@router.get("/trend", response_model=EvaluationTrendResponse)
async def get_evaluation_trend(
    collection_name: Optional[str] = None,
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
):
    """返回时间序列趋势数据（按 created_at 升序），用于前端折线图。"""
    service = EvaluationService(session)
    runs = await service.get_trend(collection_name, limit)
    baselines = await service.get_baselines_map([run.collection_name for run in runs])
    return {
        "points": [
            _attach_trend_baseline_fields(
                run,
                baselines.get(run.collection_name).run_id if baselines.get(run.collection_name) else None,
            )
            for run in runs
        ],
    }


@router.get("/baseline", response_model=Optional[EvaluationBaselineInfo])
async def get_evaluation_baseline(
    collection_name: str,
    session: AsyncSession = Depends(get_session),
):
    """获取指定知识库当前设置的基线批次。"""
    service = EvaluationService(session)
    baseline = await service.get_baseline(collection_name)
    if not baseline:
        return None
    run = await service.get_run(baseline.run_id)
    return {
        "collection_name": baseline.collection_name,
        "run_id": baseline.run_id,
        "run_name": run.name if run else None,
        "created_at": baseline.created_at,
        "updated_at": baseline.updated_at,
    }


@router.get("/feedback-stats", response_model=FeedbackStats)
async def get_feedback_stats(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    session: AsyncSession = Depends(get_session),
):
    """统计真实用户点赞/点踩数据（基于 Message.rating 字段）。"""
    service = EvaluationService(session)
    return await service.get_feedback_stats(start_date, end_date)


@router.get("/{run_id}", response_model=EvaluationRunInfo)
async def get_evaluation_run(
    run_id: int,
    session: AsyncSession = Depends(get_session),
):
    """获取单个评估批次详情。"""
    service = EvaluationService(session)
    run = await service.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="评估批次不存在")
    baseline = await service.get_baseline(run.collection_name)
    return _attach_run_baseline_fields(run, baseline.run_id if baseline else None)


@router.put("/{run_id}/baseline", response_model=EvaluationBaselineInfo)
async def set_evaluation_baseline(
    run_id: int,
    session: AsyncSession = Depends(get_session),
):
    """将某个评估批次设为所属知识库的基线。"""
    service = EvaluationService(session)
    baseline = await service.set_baseline(run_id)
    if not baseline:
        raise HTTPException(status_code=404, detail="评估批次不存在")
    run = await service.get_run(run_id)
    return {
        "collection_name": baseline.collection_name,
        "run_id": baseline.run_id,
        "run_name": run.name if run else None,
        "created_at": baseline.created_at,
        "updated_at": baseline.updated_at,
    }


@router.get("/{run_id}/results", response_model=EvaluationResultListResponse)
async def list_evaluation_results(
    run_id: int,
    page: int = 1,
    page_size: int = 100,
    baseline_run_id: Optional[int] = None,
    sort_by: Optional[str] = None,
    metric: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    """获取某批次的逐题评估结果。"""
    service = EvaluationService(session)
    items, total = await service.list_results(run_id, page, page_size)
    baseline_map = {}
    if baseline_run_id:
        baseline_items = await service.list_all_results(baseline_run_id)
        baseline_map = {item.question_id: item for item in baseline_items}
    payload_items = [
        _build_result_delta_payload(item, baseline_map.get(item.question_id), baseline_run_id)
        for item in items
    ]
    payload_items = _sort_results_with_baseline(payload_items, sort_by, metric)
    return {
        "items": payload_items,
        "total": total,
    }


@router.delete("/{run_id}")
async def delete_evaluation_run(
    run_id: int,
    session: AsyncSession = Depends(get_session),
):
    """软删除评估批次。"""
    service = EvaluationService(session)
    success = await service.delete_run(run_id)
    if not success:
        raise HTTPException(status_code=404, detail="评估批次不存在")
    return {"success": True, "message": "评估批次已删除"}
