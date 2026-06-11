"""
文档切块 API 路由
提供文档切块的 RESTful API 接口
"""

import asyncio
import json

from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session, get_sync_db
from core.logger import setup_logger
from services.pipeline.chunk_pipeline_service import ChunkDocumentService

logger = setup_logger(__name__)

router = APIRouter(prefix="/chunk-document", tags=["文档切块"])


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
                logger.error(f"[文档切块] 策略参数JSON解析失败 错误={str(e)}")
                raise HTTPException(
                    status_code=400, detail=f"切块策略参数格式错误: {str(e)}"
                )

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

            transformed_result = {
                "metadata": transformed_metadata,
                "chunks": transformed_chunks,
            }

            return {"success": True, "data": transformed_result}
        finally:
            sync_db.close()

    except ValueError as e:
        logger.error(f"[文档切块] 切块失败 错误={str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[文档切块] 切块失败 错误={str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"文档切块失败: {str(e)}")
