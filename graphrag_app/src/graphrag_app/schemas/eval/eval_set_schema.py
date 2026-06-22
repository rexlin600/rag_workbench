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


class UpdateItemDocsReq(BaseModel):
    document_ids: Optional[str] = None



class PaginatedItemsResp(BaseModel):
    items: List[EvalSetItemResp]
    total: int
    page: int
    page_size: int
