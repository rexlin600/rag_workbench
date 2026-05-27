from typing import Any, Dict, List, Optional

from pydantic import BaseModel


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


class RatingUpdate(BaseModel):
    rating: Optional[bool] = None
