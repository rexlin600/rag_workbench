from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class EvalSetResp(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    item_count: int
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
    expected_keywords: Optional[str] = None
    source: Optional[str] = None
    remark: Optional[str] = None
    document_ids: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvalSetItemInput(BaseModel):
    question: str = Field(min_length=1)
    ground_truth: str = Field(min_length=1)
    category: Optional[str] = None
    difficulty: Optional[str] = None
    expected_keywords: Optional[str] = None
    source: Optional[str] = None
    remark: Optional[str] = None
    document_ids: Optional[str] = None


class BulkAddItemsReq(BaseModel):
    items: List[EvalSetItemInput]


class GenerateItemsReq(BaseModel):
    llm_config_id: int
    categories: List[str] = Field(min_length=1, description="分类名列表，至少1个")
    count_per_category: int = Field(default=50, ge=1, le=100)
    topic: str = Field(default="", description="主题背景描述（可选）")

    @field_validator("categories")
    @classmethod
    def categories_not_empty(cls, v: List[str]) -> List[str]:
        cleaned = [c.strip() for c in v if c.strip()]
        if not cleaned:
            raise ValueError("categories 不能全为空字符串")
        return cleaned


class PaginatedItemsResp(BaseModel):
    items: List[EvalSetItemResp]
    total: int
    page: int
    page_size: int
