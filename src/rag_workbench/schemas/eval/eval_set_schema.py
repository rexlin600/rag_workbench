from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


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
    external_id: Optional[str] = None
    raw_extra: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvalSetItemInput(BaseModel):
    question: str = Field(min_length=1)
    ground_truth: str = Field(min_length=1)
    external_id: Optional[str] = None
    raw_extra: Optional[Dict[str, Any]] = None


class BulkAddItemsReq(BaseModel):
    items: List[EvalSetItemInput]


class PaginatedItemsResp(BaseModel):
    items: List[EvalSetItemResp]
    total: int
    page: int
    page_size: int
