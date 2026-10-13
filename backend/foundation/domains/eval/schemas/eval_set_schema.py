from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class EvalSetResp(BaseModel):
    id: int
    name: str
    description: str | None = None
    item_count: int
    created_at: datetime | None = None

    class Config:
        from_attributes = True


class EvalSetCreateReq(BaseModel):
    name: str = Field(max_length=128)
    description: str | None = None


class EvalSetItemResp(BaseModel):
    id: int
    eval_set_id: int
    question: str
    ground_truth: str
    external_id: str | None = None
    raw_extra: dict[str, Any] | None = None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


class EvalSetItemInput(BaseModel):
    question: str = Field(min_length=1)
    ground_truth: str = Field(min_length=1)
    external_id: str | None = None
    raw_extra: dict[str, Any] | None = None


class BulkAddItemsReq(BaseModel):
    items: list[EvalSetItemInput]


class PaginatedItemsResp(BaseModel):
    items: list[EvalSetItemResp]
    total: int
    page: int
    page_size: int
