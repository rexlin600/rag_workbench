"""
文档切块 API 路由
提供文档切块的 RESTful API 接口
"""

import asyncio
import json

from fastapi import APIRouter, Depends, Form, HTTPException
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

