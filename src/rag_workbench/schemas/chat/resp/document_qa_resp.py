from typing import Any, Optional

from pydantic import BaseModel, Field

from rag_workbench.schemas.chat.dto.document_qa_dto import (
    DocumentQAStats,
    EffectiveContextItem,
    PromptUsed,
    StreamChunkType,
)


class DocumentQAResponseData(BaseModel):
    """知识问答响应数据"""

    search_results: Any = Field(..., description="检索结果")
    answer: str = Field(..., description="生成的答案")
    effective_contexts: list[EffectiveContextItem] = Field(default_factory=list, description="实际用于生成答案的检索上下文")
    memory_context_used: Optional[str] = Field(None, description="实际拼接进提示词的记忆上下文")
    prompt_used: PromptUsed = Field(..., description="实际使用的提示词")
    stats: DocumentQAStats = Field(..., description="统计信息")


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
    status: Optional[str] = Field(None, description="任务状态")
    task_id: Optional[str] = Field(None, description="后台任务 ID")
    turn_id: Optional[str] = Field(None, description="问答轮次 ID")


class QASubmitResponse(BaseModel):
    """异步任务提交响应"""

    task_id: str = Field(..., description="任务 ID，用于订阅 SSE 流")
    status: str = Field(..., description="任务状态: generating | queued")
    turn_id: Optional[str] = None
    user_message_id: Optional[int] = None
    user_client_id: Optional[str] = None
    question: Optional[str] = None


class QASessionStatusResponse(BaseModel):
    """会话当前任务状态"""

    active_task_id: Optional[str] = None
    active_task_status: Optional[str] = None
    active_turn_id: Optional[str] = None
    active_user_message_id: Optional[int] = None
    active_user_client_id: Optional[str] = None
    active_question: Optional[str] = None
    has_queued: bool = False
    queued_task_id: Optional[str] = None
    queued_turn_id: Optional[str] = None
    queued_user_message_id: Optional[int] = None
    queued_user_client_id: Optional[str] = None
    queued_question: Optional[str] = None


class QAActiveTaskItem(BaseModel):
    session_id: int
    task_id: str
    status: str
    turn_id: Optional[str] = None
    user_message_id: Optional[int] = None
    user_client_id: Optional[str] = None
    question: Optional[str] = None


class QAActiveTasksResponse(BaseModel):
    items: list[QAActiveTaskItem] = Field(default_factory=list)


__all__ = [
    "DocumentQAResponseData",
    "DocumentQAResponse",
    "StreamChunk",
    "QASubmitResponse",
    "QASessionStatusResponse",
    "QAActiveTaskItem",
    "QAActiveTasksResponse",
    "StreamChunkType",
]
