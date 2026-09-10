"""长期记忆响应 Schema（mem0）"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class MemoryInfo(BaseModel):
    id: Optional[str] = None
    memory: str
    metadata: Dict[str, Any] = {}
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class MemoryListResponse(BaseModel):
    items: List[MemoryInfo]
    total: int


class MemoryDeleteResponse(BaseModel):
    success: bool
    message: str = ""


class MemorySearchHit(BaseModel):
    id: Optional[str] = None
    memory: str
    score: Optional[float] = None
    metadata: Dict[str, Any] = {}
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class MemorySearchResponse(BaseModel):
    items: List[MemorySearchHit]
    total: int


class MemoryProfileResponse(BaseModel):
    profile: Dict[str, Any] = {}
    rendered_block: str = ""
    version: int = 0
