from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class EvalRunResp(BaseModel):
    id: int
    eval_set_id: int
    name: Optional[str] = None
    status: str
    total_items: int
    scored_items: int
    avg_faithfulness: Optional[float] = None
    avg_answer_relevancy: Optional[float] = None
    avg_context_precision: Optional[float] = None
    avg_context_recall: Optional[float] = None
    avg_answer_correctness: Optional[float] = None
    eval_tokens_used: int
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvalRunCreateReq(BaseModel):
    eval_set_id: int
    name: Optional[str] = Field(default=None, max_length=128)


class EvalRunItemResp(BaseModel):
    id: int
    eval_run_id: int
    eval_set_item_id: int
    question: str
    ground_truth: str
    category: Optional[str] = None
    difficulty: Optional[str] = None
    generated_answer: Optional[str] = None
    retrieved_contexts: Optional[List[str]] = None
    faithfulness: Optional[float] = None
    answer_relevancy: Optional[float] = None
    context_precision: Optional[float] = None
    context_recall: Optional[float] = None
    answer_correctness: Optional[float] = None
    item_tokens_used: int
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PaginatedRunItemsResp(BaseModel):
    items: List[EvalRunItemResp]
    total: int
    page: int
    page_size: int


class FilterOptionsResp(BaseModel):
    categories: List[str]
    difficulties: List[str]


class BreakdownRowResp(BaseModel):
    group: str
    count: int
    avg_faithfulness: Optional[float] = None
    avg_answer_relevancy: Optional[float] = None
    avg_context_precision: Optional[float] = None
    avg_context_recall: Optional[float] = None
    avg_answer_correctness: Optional[float] = None


class BreakdownResp(BaseModel):
    by_category: List[BreakdownRowResp]
    by_difficulty: List[BreakdownRowResp]
