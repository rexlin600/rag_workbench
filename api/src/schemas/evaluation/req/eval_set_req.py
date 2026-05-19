from typing import List, Optional

from pydantic import BaseModel, Field


class EvalSetCreate(BaseModel):
    name: str
    description: Optional[str] = None


class EvalSetUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class EvalQuestionCreate(BaseModel):
    category: str = ""
    question: str
    expected_keywords: str = ""
    reference_answer: str = ""
    difficulty: Optional[str] = None
    source: Optional[str] = None
    notes: Optional[str] = None


class EvalQuestionUpdate(BaseModel):
    category: Optional[str] = None
    question: Optional[str] = None
    expected_keywords: Optional[str] = None
    reference_answer: Optional[str] = None
    difficulty: Optional[str] = None
    source: Optional[str] = None
    notes: Optional[str] = None


class EvaluationTaskCreate(BaseModel):
    eval_set_id: int
    provider: str
    vector_db_name: str
    collection_name: str
    embedding_provider: str
    embedding_model: str
    llm_provider: str
    llm_model: str
    rerank_enabled: bool = False
    eval_mode: str = "baseline"
    sample_size: int = 50
    sample_strategy: str = "random"
    selected_categories: List[str] = Field(default_factory=list)
    judge_enabled: bool = False
