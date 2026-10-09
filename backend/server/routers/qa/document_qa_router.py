"""无状态文档知识问答 API。"""

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.infra.database import get_session
from foundation.domains.qa.services.chat.qa_service import DocumentQAService
from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest
from foundation.domains.qa.schemas.chat.resp.document_qa_resp import DocumentQAResponse, StreamChunk

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/document-qa", tags=["知识问答"])


def _public_result(payload: DocumentQARequest, result: dict) -> dict:
    """将内部问答结果投影为面向调用方的、按需扩展的响应。"""
    stats = result.get("stats")
    response: dict = {
        "answer": result.get("answer", ""),
        "usage": {
            "input_tokens": int(getattr(stats, "input_tokens", 0) or 0),
            "output_tokens": int(getattr(stats, "output_tokens", 0) or 0),
            "total_tokens": int(getattr(stats, "total_tokens", 0) or 0),
        },
        "latency_ms": round(float(getattr(stats, "total_time", 0.0) or 0.0) * 1000),
    }
    if payload.include_references:
        references = []
        for context in (result.get("effective_contexts") or [])[: payload.max_references]:
            item = context.model_dump() if hasattr(context, "model_dump") else dict(context)
            reference = {
                "reference_id": item.get("doc_ref"),
                "document_id": item.get("doc_id"),
                # 来源集合：多集合问答逐块透传；单集合回退请求的主集合名
                "collection_name": item.get("collection") or payload.collection_name,
                "score": item.get("score"),
                "excerpt": str(item.get("content") or "")[:500],
            }
            if payload.include_chunk_content:
                reference["content"] = str(item.get("content") or "")[:16_000]
            references.append(reference)
        response["references"] = references
    if payload.trace_level != "none":
        trace = {
            "trace_id": getattr(stats, "trace_id", None),
            "original_query": getattr(stats, "original_query", None),
            "retrieval_query": getattr(stats, "retrieval_query", None),
            "rewrite_applied": getattr(stats, "rewrite_applied", None),
            "stages": {
                "retrieved": getattr(stats, "context_candidate_docs", None),
                "reranked": getattr(stats, "context_injected_docs", None),
                "references": len(response.get("references") or []),
            },
        }
        if payload.trace_level == "debug":
            trace["pipeline"] = [
                step.model_dump() if hasattr(step, "model_dump") else step
                for step in (getattr(stats, "pipeline_trace", None) or [])
            ]
        response["trace"] = trace
    return response


@router.post("/search", response_model=DocumentQAResponse, summary="无状态知识问答")
async def document_qa_search(
    payload: DocumentQARequest,
    session: AsyncSession = Depends(get_session),
) -> DocumentQAResponse:
    """执行一次独立问答；历史、记忆与审计均由调用方持有。"""
    try:
        result = await DocumentQAService(session).qa(payload)
        return DocumentQAResponse(success=True, message="知识问答成功", data=_public_result(payload, result))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.warning("[知识问答] 服务异常 错误=%s", exc)
        raise HTTPException(status_code=503, detail=f"服务不可用: {exc}") from exc


@router.post("/stream", summary="无状态知识问答流")
async def document_qa_stream(
    payload: DocumentQARequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    """以 SSE 返回本次请求的生成事件，不创建可恢复的服务端任务。"""

    async def event_generator():
        try:
            answer_parts: list[str] = []
            async for chunk in DocumentQAService(session).qa_stream(payload):
                if await http_request.is_disconnected():
                    break
                if chunk.type == "answer_chunk" and chunk.content:
                    answer_parts.append(chunk.content)
                if chunk.type == "search_result" and not (
                    payload.include_references or payload.trace_level != "none"
                ):
                    continue
                if chunk.type == "done":
                    raw_data = chunk.data if isinstance(chunk.data, dict) else {}
                    public = _public_result(payload, {
                        "answer": "".join(answer_parts),
                        "effective_contexts": raw_data.get("effective_contexts") or [],
                        "stats": chunk.stats,
                    })
                    chunk = chunk.model_copy(update={"data": public})
                yield f"data: {chunk.model_dump_json()}\n\n"
        except asyncio.CancelledError:
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("[知识问答流] 失败")
            yield f"data: {StreamChunk(type='error', error=str(exc)).model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )
