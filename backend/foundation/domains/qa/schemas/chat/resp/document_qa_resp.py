from typing import Any, Optional

from pydantic import BaseModel, Field

from foundation.domains.qa.schemas.chat.dto.document_qa_dto import (
    DocumentQAStats,
    StreamChunkType,
)


class DocumentQAResponseData(BaseModel):
    """知识问答响应数据"""

    answer: str = Field(..., description="生成的答案")
    references: Optional[list[dict[str, Any]]] = Field(None, description="按需返回的最终引用")
    trace: Optional[dict[str, Any]] = Field(None, description="按需返回的检索链路摘要或调试信息")
    usage: Optional[dict[str, int]] = Field(None, description="本次调用 token 用量")
    latency_ms: Optional[int] = Field(None, description="端到端耗时（毫秒）")


class DocumentQAResponse(BaseModel):
    """知识问答响应（非流式）"""

    success: bool
    message: Optional[str] = None
    data: Optional[DocumentQAResponseData] = None


class StreamChunk(BaseModel):
    """流式输出 Chunk（支持思考过程）"""

    type: str = Field(..., description="chunk 类型: search_result/reasoning_chunk/answer_chunk/done/error")
    content: Optional[str] = Field(None, description="内容")
    data: Optional[Any] = Field(None, description="附加数据")
    stats: Optional[DocumentQAStats] = Field(None, description="统计信息")
    error: Optional[str] = Field(None, description="错误信息")
__all__ = [
    "DocumentQAResponseData",
    "DocumentQAResponse",
    "StreamChunk",
    "StreamChunkType",
]
