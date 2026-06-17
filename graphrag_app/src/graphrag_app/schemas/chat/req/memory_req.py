"""长期记忆请求 Schema（mem0）"""
from typing import Optional

from pydantic import BaseModel, Field


class MemorySearchRequest(BaseModel):
    """调试用：经 mem0 语义召回长期记忆"""

    query: str = Field(..., description="查询文本", min_length=1)
    top_k: int = Field(5, ge=1, le=50, description="返回条数")
    threshold: float = Field(0.3, ge=0.0, le=1.0, description="mem0 召回相似度阈值")
    kb_collection: Optional[str] = Field(None, description="按知识库隔离（可选）")
