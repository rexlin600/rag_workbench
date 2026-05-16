"""
对话历史相关 Schema
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


class ChatSessionCreate(BaseModel):
    title: Optional[str] = Field(default=None)


class ChatSessionUpdate(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class ChatSessionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    user_id: int
    title: str
    summary: Optional[str]
    metadata: Dict[str, Any] = Field(validation_alias="metadata_json")
    created_at: datetime
    updated_at: datetime


class ChatSessionListResponse(BaseModel):
    items: List[ChatSessionInfo]
    total: int


class MessageCreate(BaseModel):
    client_message_id: Optional[str] = None
    role: str
    content: str
    thought_content: Optional[str] = None
    total_tokens: int = 0
    retrieval_refs: List[Dict[str, Any]] = []
    statistics_data: Dict[str, Any] = {}


class MessagePairCreate(BaseModel):
    user: MessageCreate
    assistant: MessageCreate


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


class RatingUpdate(BaseModel):
    rating: Optional[bool] = None
