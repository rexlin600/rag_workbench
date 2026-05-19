"""
评估批次与逐题结果的请求/响应 Schema
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


# ─── EvalSet ───────────────────────────────────────────────────────────────────

class EvalSetCreate(BaseModel):
    name: str
    description: Optional[str] = None


class EvalSetUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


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


# ─── EvalQuestion ──────────────────────────────────────────────────────────────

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
    created_at: Optional[datetime]

    model_config = {"from_attributes": True}


class EvalQuestionListResponse(BaseModel):
    items: List[EvalQuestionInfo]
    total: int


class EvalImportPreview(BaseModel):
    """CSV/Excel 导入预览结果"""
    parsed_count: int
    preview_rows: List[EvalQuestionInfo]
    errors: List[str] = []


# ─── EvaluationTask ────────────────────────────────────────────────────────────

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
    # RAGAS LLM-as-Judge 开关；启用时复用评估 LLM 配置
    judge_enabled: bool = False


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


# ─── FeedbackStats ─────────────────────────────────────────────────────────────

class FeedbackStats(BaseModel):
    total_messages: int
    rated_messages: int
    thumb_up_count: int
    thumb_down_count: int
    satisfaction_rate: Optional[float]


class EvaluationResultCreate(BaseModel):
    question_id: str
    category: str = ""
    question: str
    reference_answer: Optional[str] = None
    answer_preview: str = ""
    latency_s: Optional[float] = None
    context_count: int = 0
    keyword_recall: Optional[float] = None
    context_hit_rate: Optional[float] = None
    answer_relevance: Optional[float] = None
    faithfulness: Optional[float] = None
    context_precision: Optional[float] = None
    context_recall: Optional[float] = None
    error: Optional[str] = None


class EvaluationRunCreate(BaseModel):
    name: str = Field(..., description="批次名称，如 'phase1-after-rewrite'")
    notes: Optional[str] = Field(None, description="本次迭代说明")
    eval_framework: str = Field("baseline", description="评测框架：baseline/ragas/deepeval 等")
    eval_set_name: str
    collection_name: str
    embedding_provider: str
    embedding_model: str
    llm_provider: str
    llm_model: str
    rerank_enabled: bool = False
    eval_mode: str = "baseline"
    sample_size: int = 0
    sample_strategy: str = "random"
    selected_categories_text: Optional[str] = None
    total_candidates: int = 0
    total_questions: int
    success_count: int
    avg_latency_s: float
    avg_keyword_recall: Optional[float] = None
    avg_context_hit_rate: Optional[float] = None
    avg_answer_relevance: Optional[float] = None
    avg_faithfulness: Optional[float] = None
    avg_context_precision: Optional[float] = None
    avg_context_recall: Optional[float] = None
    results: List[EvaluationResultCreate] = Field(default_factory=list)


class EvaluationResultInfo(BaseModel):
    id: int
    run_id: int
    question_id: str
    category: str
    question: str
    reference_answer: Optional[str]
    answer_preview: str
    latency_s: Optional[float]
    context_count: int
    keyword_recall: Optional[float]
    context_hit_rate: Optional[float]
    answer_relevance: Optional[float]
    faithfulness: Optional[float]
    context_precision: Optional[float]
    context_recall: Optional[float]
    error: Optional[str]
    created_at: Optional[datetime]
    baseline_run_id: Optional[int] = None
    baseline_metrics: Optional[dict] = None
    metric_deltas: Optional[dict] = None

    model_config = {"from_attributes": True}


class EvaluationRunInfo(BaseModel):
    id: int
    name: str
    notes: Optional[str]
    eval_framework: str
    eval_set_name: str
    collection_name: str
    embedding_provider: str
    embedding_model: str
    llm_provider: str
    llm_model: str
    rerank_enabled: bool
    eval_mode: str
    sample_size: int
    sample_strategy: str
    selected_categories_text: Optional[str]
    total_candidates: int
    total_questions: int
    success_count: int
    avg_latency_s: float
    avg_keyword_recall: Optional[float]
    avg_context_hit_rate: Optional[float]
    avg_answer_relevance: Optional[float]
    avg_faithfulness: Optional[float]
    avg_context_precision: Optional[float]
    avg_context_recall: Optional[float]
    deleted_flag: bool
    is_baseline: bool = False
    baseline_run_id: Optional[int] = None
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    model_config = {"from_attributes": True}


class EvaluationRunListResponse(BaseModel):
    items: List[EvaluationRunInfo]
    total: int


class EvaluationResultListResponse(BaseModel):
    items: List[EvaluationResultInfo]
    total: int


class EvaluationTrendPoint(BaseModel):
    """趋势折线图中的单个数据点（一次评估批次）"""
    id: int
    name: str
    created_at: Optional[datetime]
    eval_mode: str
    sample_size: int
    sample_strategy: str
    total_candidates: int
    avg_latency_s: float
    avg_keyword_recall: Optional[float]
    avg_context_hit_rate: Optional[float]
    avg_answer_relevance: Optional[float]
    avg_faithfulness: Optional[float]
    avg_context_precision: Optional[float]
    avg_context_recall: Optional[float]
    is_baseline: bool = False
    baseline_run_id: Optional[int] = None

    model_config = {"from_attributes": True}


class EvaluationTrendResponse(BaseModel):
    points: List[EvaluationTrendPoint]


class EvaluationBaselineInfo(BaseModel):
    collection_name: str
    run_id: int
    run_name: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
