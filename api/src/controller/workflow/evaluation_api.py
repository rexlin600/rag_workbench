"""
评估 API
提供评估批次的创建、列表、详情、趋势和删除接口，以及用户反馈统计。
支持通过 UI 触发异步评估任务（EvaluationTask），使用 FastAPI BackgroundTasks 后台执行。
"""

import os
import statistics
import time
from datetime import datetime
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import AsyncSessionLocal, get_session
from src.schemas.workflow.evaluation import (
    EvaluationResultCreate,
    EvaluationRunCreate,
    EvaluationRunInfo,
    EvaluationRunListResponse,
    EvaluationResultListResponse,
    EvaluationResultInfo,
    EvaluationTaskCreate,
    EvaluationTaskInfo,
    EvaluationTaskListResponse,
    EvaluationTrendPoint,
    EvaluationTrendResponse,
    FeedbackStats,
)
from src.services.workflow.eval_set_service import EvalSetService
from src.services.workflow.evaluation_service import EvaluationService

router = APIRouter(prefix="/evaluations", tags=["Evaluation"])


def _keyword_recall(answer: str, keywords: list[str]) -> float:
    if not keywords:
        return 1.0
    hits = sum(1 for kw in keywords if kw.lower() in answer.lower())
    return hits / len(keywords)


def _extract_search_results(search_results) -> list:
    if isinstance(search_results, dict):
        results = search_results.get("results", [])
        return results if isinstance(results, list) else []
    if isinstance(search_results, list):
        return search_results
    return []


async def _run_eval_task(task_id: int, payload: EvaluationTaskCreate, token: str) -> None:
    """后台异步执行评估任务，复用 eval_runner.py 的核心逻辑"""
    async with AsyncSessionLocal() as session:
        svc = EvaluationService(session)
        eval_set_svc = EvalSetService(session)

        await svc.update_task(task_id, status="running", progress=0, progress_detail="初始化中")

        questions = await eval_set_svc.list_all_questions(payload.eval_set_id)
        if not questions:
            await svc.update_task(task_id, status="failed", error_message="评估集无题目")
            return

        results = []
        api_url = os.getenv("INTERNAL_API_URL", "http://localhost:8080")

        try:
            async with httpx.AsyncClient(timeout=60) as client:
                for i, q in enumerate(questions):
                    t0 = time.monotonic()
                    answer = ""
                    contexts = []
                    error = None
                    try:
                        resp = await client.post(
                            f"{api_url}/api/v1/document-qa/search",
                            json={
                                "provider": payload.provider,
                                "vector_db_name": payload.vector_db_name,
                                "collection_name": payload.collection_name,
                                "question": q.question,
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
                    except Exception as e:
                        error = str(e)
                        if isinstance(e, ValueError):
                            raise

                    latency = time.monotonic() - t0
                    keywords = [kw.strip() for kw in (q.expected_keywords or "").split(",") if kw.strip()]
                    results.append({
                        "question_id": str(q.id),
                        "category": q.category or "",
                        "question": q.question,
                        "reference_answer": q.reference_answer or None,
                        "answer_preview": answer[:200],
                        "latency_s": latency,
                        "context_count": len(contexts),
                        "keyword_recall": _keyword_recall(answer, keywords),
                        "context_hit_rate": 1.0 if contexts else 0.0,
                        "error": error,
                    })

                    pct = int((i + 1) / len(questions) * 100)
                    await svc.update_task(
                        task_id,
                        progress=pct,
                        progress_detail=f"{i + 1}/{len(questions)} 完成",
                    )

            success_count = sum(1 for r in results if not r["error"])
            if success_count == 0:
                first_error = next((r["error"] for r in results if r["error"]), "所有评估题目执行失败")
                raise RuntimeError(first_error)

            latencies = [r["latency_s"] for r in results]
            kw_recalls = [r["keyword_recall"] for r in results if r["keyword_recall"] is not None]
            ctx_hits = [r["context_hit_rate"] for r in results]

            run_payload = EvaluationRunCreate(
                name=f"task-{task_id}",
                eval_set_name=f"eval_set_{payload.eval_set_id}",
                collection_name=payload.collection_name,
                llm_provider=payload.llm_provider,
                llm_model=payload.llm_model,
                embedding_provider=payload.embedding_provider,
                embedding_model=payload.embedding_model,
                rerank_enabled=payload.rerank_enabled,
                total_questions=len(results),
                success_count=success_count,
                avg_latency_s=statistics.mean(latencies) if latencies else 0.0,
                avg_keyword_recall=statistics.mean(kw_recalls) if kw_recalls else None,
                avg_context_hit_rate=statistics.mean(ctx_hits) if ctx_hits else None,
                results=[EvaluationResultCreate(**r) for r in results],
            )
            run = await svc.create_run(run_payload)
            await svc.update_task(task_id, status="done", progress=100, run_id=run.id,
                                  progress_detail="评估完成")
        except Exception as e:
            await svc.update_task(task_id, status="failed", error_message=str(e)[:500])


@router.post("/tasks", response_model=EvaluationTaskInfo)
async def create_evaluation_task(
    payload: EvaluationTaskCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """创建并异步执行评估任务。同一 eval_set + collection 同时只允许一个运行中任务（409）。"""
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
    return {
        "items": [EvaluationRunInfo.model_validate(r) for r in items],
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
    return {
        "points": [EvaluationTrendPoint.model_validate(r) for r in runs],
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
    return EvaluationRunInfo.model_validate(run)


@router.get("/{run_id}/results", response_model=EvaluationResultListResponse)
async def list_evaluation_results(
    run_id: int,
    page: int = 1,
    page_size: int = 100,
    session: AsyncSession = Depends(get_session),
):
    """获取某批次的逐题评估结果。"""
    service = EvaluationService(session)
    items, total = await service.list_results(run_id, page, page_size)
    return {
        "items": [EvaluationResultInfo.model_validate(r) for r in items],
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
