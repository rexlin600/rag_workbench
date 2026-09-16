from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class EvalSetResp(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    item_count: int
    category_count: int = 0
    easy_count: int = 0
    medium_count: int = 0
    hard_count: int = 0
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvalSetCreateReq(BaseModel):
    name: str = Field(max_length=128)
    description: Optional[str] = None


class EvalSetItemResp(BaseModel):
    id: int
    eval_set_id: int
    question: str
    ground_truth: str
    category: Optional[str] = None
    difficulty: Optional[str] = None
    query_kind: Optional[str] = "single"
    expected_keywords: Optional[str] = None
    source: Optional[str] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvalSetItemInput(BaseModel):
    question: str = Field(min_length=1)
    ground_truth: str = Field(min_length=1)
    category: Optional[str] = None
    difficulty: Optional[str] = None
    query_kind: Optional[str] = "single"
    expected_keywords: Optional[str] = None
    source: Optional[str] = None
    remark: Optional[str] = None

    @field_validator("query_kind")
    @classmethod
    def _normalize_query_kind(cls, v: Optional[str]) -> str:
        raw = (v or "single").strip().lower()
        if raw in {"单跳", "single"}:
            return "single"
        if raw in {"多跳", "multi", "multi_hop", "multihop"}:
            return "multi"
        if raw in {"全局", "global"}:
            return "global"
        return "single"


class BulkAddItemsReq(BaseModel):
    items: List[EvalSetItemInput]


class PaginatedItemsResp(BaseModel):
    items: List[EvalSetItemResp]
    total: int
    page: int
    page_size: int
