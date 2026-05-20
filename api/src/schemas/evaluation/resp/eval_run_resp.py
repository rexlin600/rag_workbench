from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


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
    # 检索排名指标（无LLM）
    mrr: Optional[float] = None
    ndcg: Optional[float] = None
    map_score: Optional[float] = None
    recall_at_k: Optional[float] = None
    hits_at_k: Optional[float] = None
    # 生成质量指标（无LLM）
    rouge_l: Optional[float] = None
    bleu: Optional[float] = None
    answer_f1: Optional[float] = None
    # LLM-as-Judge 指标（RAGAS）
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
    avg_mrr: Optional[float] = None
    avg_ndcg: Optional[float] = None
    avg_map: Optional[float] = None
    avg_recall_at_k: Optional[float] = None
    avg_hits_at_k: Optional[float] = None
    avg_rouge_l: Optional[float] = None
    avg_bleu: Optional[float] = None
    avg_answer_f1: Optional[float] = None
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
    avg_mrr: Optional[float] = None
    avg_ndcg: Optional[float] = None
    avg_map: Optional[float] = None
    avg_recall_at_k: Optional[float] = None
    avg_hits_at_k: Optional[float] = None
    avg_rouge_l: Optional[float] = None
    avg_bleu: Optional[float] = None
    avg_answer_f1: Optional[float] = None
    avg_answer_relevance: Optional[float]
    avg_faithfulness: Optional[float]
    avg_context_precision: Optional[float]
    avg_context_recall: Optional[float]
    is_baseline: bool = False
    baseline_run_id: Optional[int] = None

    model_config = {"from_attributes": True}


class EvaluationTrendResponse(BaseModel):
    points: List[EvaluationTrendPoint]
