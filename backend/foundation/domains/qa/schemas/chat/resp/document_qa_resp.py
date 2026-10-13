from typing import Any

from pydantic import BaseModel, Field

from foundation.domains.qa.schemas.chat.dto.document_qa_dto import (
    DocumentQAStats,
    StreamChunkType,
)


class DocumentQAResponseData(BaseModel):
    """知识问答响应数据"""

    answer: str = Field(..., description="生成的答案")
    references: list[dict[str, Any]] | None = Field(None, description="按需返回的最终引用")
    trace: dict[str, Any] | None = Field(None, description="按需返回的检索链路摘要或调试信息")
    usage: dict[str, int] | None = Field(None, description="本次调用 token 用量")
    latency_ms: int | None = Field(None, description="端到端耗时（毫秒）")


class DocumentQAResponse(BaseModel):
    """知识问答响应（非流式）"""

    success: bool
    message: str | None = None
    data: DocumentQAResponseData | None = None


class StreamChunk(BaseModel):
    """流式输出 Chunk（支持思考过程）"""

    type: str = Field(..., description="chunk 类型: search_result/reasoning_chunk/answer_chunk/done/error")
    content: str | None = Field(None, description="内容")
    data: Any | None = Field(None, description="附加数据")
    stats: DocumentQAStats | None = Field(None, description="统计信息")
    error: str | None = Field(None, description="错误信息")
__all__ = [
    "DocumentQAResponse",
    "DocumentQAResponseData",
    "StreamChunk",
    "StreamChunkType",
]
