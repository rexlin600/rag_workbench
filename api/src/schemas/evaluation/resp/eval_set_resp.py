import json
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator


class EvalSetInfo(BaseModel):
    id: int
    name: str
    description: Optional[str]
    question_count: int = 0
    deleted_flag: bool
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    model_config = {"from_attributes": True}


class EvalSetListResponse(BaseModel):
    items: List[EvalSetInfo]
    total: int


class EvalQuestionInfo(BaseModel):
    id: int
    eval_set_id: int
    category: str
    question: str
    expected_keywords: str
    reference_answer: str
    difficulty: Optional[str]
    source: Optional[str]
    notes: Optional[str]
    relevant_doc_ids: Optional[List[str]] = None
    created_at: Optional[datetime]

    model_config = {"from_attributes": True}

    @field_validator("relevant_doc_ids", mode="before")
    @classmethod
    def parse_relevant_doc_ids(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return None
        return v


class EvalQuestionListResponse(BaseModel):
    items: List[EvalQuestionInfo]
    total: int


class EvalImportPreview(BaseModel):
    """CSV/Excel 导入预览结果"""

    parsed_count: int
    preview_rows: List[EvalQuestionInfo]
    errors: List[str] = []


class EvaluationTaskInfo(BaseModel):
    id: int
    eval_set_id: int
    collection_name: str
    llm_provider: str
    llm_model: str
    rerank_enabled: bool
    eval_mode: str
    sample_size: int
    sample_strategy: str
    selected_categories_text: Optional[str]
    total_candidates: int
    actual_sample_size: int
    status: str
    progress: int
    progress_detail: str
    run_id: Optional[int]
    error_message: Optional[str]
    judge_enabled: bool = False
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    model_config = {"from_attributes": True}


class EvaluationTaskListResponse(BaseModel):
    items: List[EvaluationTaskInfo]
    total: int


class EvaluationBaselineInfo(BaseModel):
    collection_name: str
    run_id: int
    run_name: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
