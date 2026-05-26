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
