from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class MessageInfo(BaseModel):
    id: int
    session_id: int
    client_message_id: Optional[str]
    role: str
    content: str
    thought_content: Optional[str]
    rating: Optional[bool]
    total_tokens: int
    retrieval_refs: List[Dict[str, Any]]
    statistics_data: Dict[str, Any]
    created_at: datetime
    updated_at: datetime


class MessageListResponse(BaseModel):
    items: List[MessageInfo]
    total: int
    has_more: bool = False
    next_before_id: Optional[int] = None


class MessageRetrievalDetailInfo(BaseModel):
    id: int
    message_id: int
    doc_id: Optional[str]
    title: Optional[str]
    raw_content: Optional[str]
    score: Optional[float]
    # 父子切块 Small-to-Big：raw_content 为注入的父块，child_content 为命中子块原文
    chunk_level: Optional[str] = None
    parent_id: Optional[str] = None
    child_content: Optional[str] = None
    # 文档分级（grade_documents 节点写入）
    grading_label: Optional[str] = None
    grading_score: Optional[float] = None
    grading_reasoning: Optional[str] = None
    created_at: datetime


class QuestionInfo(BaseModel):
    id: int
    content: str
    created_at: datetime


class QuestionListResponse(BaseModel):
    items: List[QuestionInfo]
    total: int
    has_more: bool = False
    next_before_id: Optional[int] = None
