"""
文档切块 API 路由
提供文档切块的 RESTful API 接口
"""

import asyncio
import json

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.core.database import get_session, get_sync_db
from rag_workbench.core.logger import setup_logger
from rag_workbench.studio.services.pipeline.chunk_pipeline_service import ChunkDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/chunk-document", tags=["文档切块"])


@router.post("/validate-separator", summary="验证父层分隔符正则")
async def validate_separator(
    file_id: str = Form(..., description="已加载文档的文件ID"),
    parent_separator: str = Form(..., description="父层分隔符（正则或字面量）"),
    is_separator_regex: bool = Form(True, description="是否为正则表达式"),
    max_preview: int = Form(5, description="预览段落数上限"),
    session: AsyncSession = Depends(get_session),
):
    """
    在正式切块前，验证父层分隔符正则是否有效并预览切分结果。

    返回：匹配次数、段落数、前 N 段内容预览（截断至 200 字符）。
    """
    import re

    try:
        sync_db = get_sync_db()
        try:
            chunk_service = ChunkDocumentService()
            loaded = await asyncio.to_thread(
                chunk_service._load_document_by_id, file_id
            )
        finally:
            sync_db.close()

        if not loaded:
            raise HTTPException(status_code=404, detail=f"未找到文件ID为 '{file_id}' 的已加载文档")

        documents_data = loaded.get("documents", [])
        full_text = "\n".join(
            (d.get("content", "") if isinstance(d, dict) else str(d))
            for d in documents_data
        )

        if not parent_separator:
            raise HTTPException(status_code=400, detail="parent_separator 不能为空")

        pattern = parent_separator if is_separator_regex else re.escape(parent_separator)
        try:
            matches = list(re.finditer(pattern, full_text))
        except re.error as e:
            return {"success": False, "error": f"正则表达式无效: {e}"}

        match_count = len(matches)

        # 按与 _split_by_structure 相同的逻辑生成段落
        segments = []
        if match_count > 0:
            if matches[0].start() > 0:
                segments.append(full_text[: matches[0].start()])
            for i, m in enumerate(matches):
                end = matches[i + 1].start() if i + 1 < len(matches) else len(full_text)
                segments.append(full_text[m.start(): end])
            segments = [s for s in segments if s.strip()]

        preview = [
            {
                "index": i + 1,
                "char_count": len(seg),
                "content_preview": seg[:200] + ("…" if len(seg) > 200 else ""),
            }
            for i, seg in enumerate(segments[:max(max_preview, 1)])
        ]

        return {
            "success": True,
            "data": {
                "match_count": match_count,
                "segment_count": len(segments),
                "total_chars": len(full_text),
                "preview": preview,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("[分隔符验证] 失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"验证失败: {str(e)}") from None


@router.post("/preview-separators", summary="递归切块分隔符试切示例")
async def preview_separators(
    file_id: str = Form(..., description="已加载文档的文件ID"),
    chunk_strategy_params: str = Form("{}", description="切块策略参数（JSON字符串，与正式切块一致）"),
    max_examples: int = Form(2, description="返回示例块数上限"),
    sample_chars: int = Form(3000, description="样本总字符上限"),
    content_limit: int = Form(160, description="单块示例内容截断长度"),
):
    """
    用当前分隔符参数对文档开头实切（与正式切块同一策略类），返回前 N 块示例。

    用于配置分隔符时快速验证分割形式是否符合预期。
    """
    import re

    try:
        try:
            params = json.loads(chunk_strategy_params) if chunk_strategy_params else {}
        except (TypeError, ValueError, json.JSONDecodeError):
            raise HTTPException(status_code=400, detail="chunk_strategy_params 必须是合法 JSON") from None

        service = ChunkDocumentService()
        result = await asyncio.to_thread(
            service.preview_separator_chunks,
            file_id,
            params,
            max_examples,
            sample_chars,
            content_limit,
        )
        return {"success": True, "data": result}
    except re.error as e:
        return {"success": False, "error": f"正则表达式无效: {e}"}
    except ValueError as e:
        return {"success": False, "error": str(e)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[切分示例] 失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"试切失败: {str(e)}") from None


@router.post("/start", summary="开始切块文档")
async def start_chunk_document(
    file_id: str = Form(..., description="已加载文档的文件ID"),
    chunk_strategy: str = Form(..., description="切块策略代码"),
    chunk_strategy_params: str = Form(None, description="切块策略参数（JSON字符串）"),
    tokenizer_path: str = Form(None, description="Tokenizer 路径（可选，用于准确计算 token 数量）"),
    session: AsyncSession = Depends(get_session),
):
    """
    开始对已加载的文档进行切块处理

    流程：
    1. 接收已加载文档的文件ID
    2. 解析切块策略参数（JSON格式）
    3. 调用切块服务进行文档切块
    4. 返回切块结果（包含切块文件ID、切块数量等信息）

    Args:
        file_id: 已加载文档的文件ID（UUID，无横线）
        chunk_strategy: 切块策略代码（对应 chunking_strategies 表的 strategy_code）
        chunk_strategy_params: 切块策略参数（JSON字符串，可选）
        tokenizer_path: Tokenizer 路径（可选，用于准确计算 token 数量）
        session: 数据库会话（依赖注入）

    Returns:
        包含切块结果的响应
    """
    try:
        # 1. 解析JSON参数
        chunk_strategy_params_dict = None
        if chunk_strategy_params:
            try:
                chunk_strategy_params_dict = json.loads(chunk_strategy_params)
            except json.JSONDecodeError as e:
                logger.error("[文档切块] 策略参数JSON解析失败 错误=%s", e)
                raise HTTPException(
                    status_code=400, detail=f"切块策略参数格式错误: {str(e)}"
                ) from None

        # 2. 调用切块服务（在线程中运行同步服务，避免阻塞事件循环）
        sync_db = get_sync_db()
        try:
            chunk_service = ChunkDocumentService()
            result = await asyncio.to_thread(
                chunk_service.chunk_document,
                file_id=file_id,
                chunk_strategy_code=chunk_strategy,
                chunk_strategy_params=chunk_strategy_params_dict,
                db=sync_db,
                tokenizer_path=tokenizer_path,
            )

            if not result.get("success", False):
                raise HTTPException(
                    status_code=500, detail=result.get("message", "文档切块失败")
                )

            metadata = result.get("metadata", {})
            chunks = result.get("chunks", [])
            chunk_info = metadata.get("chunk", {})

            # 转换 chunks：从嵌套的 metadata 结构转换为扁平结构
            transformed_chunks = []
            for chunk in chunks:
                if isinstance(chunk, dict):
                    content = chunk.get("content", "")
                    chunk_metadata = chunk.get("metadata", {})
                    if isinstance(chunk_metadata, dict):
                        chunk_id = chunk_metadata.get("chunk_id", "")
                        word_count = chunk_metadata.get("word_count", len(content) if content else 0)
                        schema = chunk_metadata.get("schema", {})
                        chunk_level = chunk_metadata.get("chunk_level")
                        parent_id = chunk_metadata.get("parent_id")
                    else:
                        # 兼容旧格式
                        chunk_id = chunk.get("chunk_id", "")
                        word_count = chunk.get("word_count", len(content) if content else 0)
                        schema = chunk.get("schema", {})
                        chunk_level = None
                        parent_id = None

                    transformed_chunk = {
                        "chunk_id": chunk_id,
                        "content": content,
                        "word_count": word_count,
                        "schema": schema,
                    }
                    if chunk_level:
                        transformed_chunk["chunk_level"] = chunk_level
                    if parent_id:
                        transformed_chunk["parent_id"] = parent_id
                    transformed_chunks.append(transformed_chunk)

            transformed_metadata = {
                "id": metadata.get("id", ""),
                "doc_id": metadata.get("doc_id", ""),
                "doc_name": metadata.get("doc_name", ""),
                "doc_category": metadata.get("doc_category", ""),
                "doc_size": metadata.get("doc_size"),
                "chunk": {
                    "chunk_code": chunk_info.get("chunk_code", ""),
                    "chunk_name": chunk_info.get("chunk_name", ""),
                    "chunk_params": chunk_info.get("chunk_params", {}),
                    "chunk_duration": chunk_info.get("chunk_duration", 0.0),
                    "total": chunk_info.get("total", len(transformed_chunks)),
                    "parent_total": chunk_info.get("parent_total"),
                    "child_total": chunk_info.get("child_total"),
                },
                "timestamp": metadata.get("timestamp", ""),
            }

            # 限制预览返回条数，避免超大响应体阻塞前端（切块文件已落盘，全量数据可通过切块记录接口访问）
            PREVIEW_LIMIT = 200
            preview_chunks = transformed_chunks[:PREVIEW_LIMIT]
            transformed_metadata["chunk"]["preview_total"] = len(preview_chunks)
            transformed_metadata["chunk"]["is_truncated"] = len(transformed_chunks) > PREVIEW_LIMIT

            transformed_result = {
                "metadata": transformed_metadata,
                "chunks": preview_chunks,
            }

            return {"success": True, "data": transformed_result}
        finally:
            sync_db.close()

    except ValueError as e:
        logger.error("[文档切块] 切块失败 错误=%s", e)
        raise HTTPException(status_code=404, detail=str(e)) from None
    except HTTPException:
        raise
    except Exception as e:
        logger.error("[文档切块] 切块失败 错误=%s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档切块失败: {str(e)}") from None


@router.post("/stream", summary="流式切块文档（SSE）")
async def stream_chunk_document(
    file_id: str = Form(..., description="已加载文档的文件ID"),
    chunk_strategy: str = Form(..., description="切块策略代码"),
    chunk_strategy_params: str = Form(None, description="切块策略参数（JSON字符串）"),
    http_request: Request = None,
    session: AsyncSession = Depends(get_session),
):
    """提交后台切块任务并观看进度。断开连接不会取消任务。"""
    from rag_workbench.engine.structured.record_util import parse_json_object
    from rag_workbench.studio.routers.pipeline.pipeline_job_router import stream_job_response
    from rag_workbench.studio.services.pipeline.pipeline_job_manager import get_pipeline_job_manager

    params_dict = None
    if chunk_strategy_params:
        try:
            params_dict = parse_json_object(chunk_strategy_params, "chunk_strategy_params") or None
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    job = get_pipeline_job_manager().submit(
        "chunk",
        {
            "file_id": file_id,
            "chunk_strategy": chunk_strategy,
            "chunk_strategy_params": params_dict,
        },
        label=f"{file_id}:{chunk_strategy}",
    )
    return stream_job_response(job.id, http_request, include_snapshot=False)
