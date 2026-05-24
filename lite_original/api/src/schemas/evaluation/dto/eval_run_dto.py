from typing import List, Optional

from pydantic import BaseModel, Field


class FeedbackStats(BaseModel):
    """反馈统计（统计聚合对象）"""

    total_messages: int
    rated_messages: int
    thumb_up_count: int
    thumb_down_count: int
    satisfaction_rate: Optional[float]


class EvaluationResultCreate(BaseModel):
    """评估结果内部 DTO（服务层构建，非用户请求）"""

    question_id: str
    category: str = ""
    question: str
    reference_answer: Optional[str] = None
    answer_preview: str = ""
    latency_s: Optional[float] = None
    context_count: int = 0
    keyword_recall: Optional[float] = None
    context_hit_rate: Optional[float] = None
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
    answer_relevance: Optional[float] = None
    faithfulness: Optional[float] = None
    context_precision: Optional[float] = None
    context_recall: Optional[float] = None
    error: Optional[str] = None


class EvaluationRunCreate(BaseModel):
    """评估批次内部 DTO（服务层构建，非用户请求）"""

    name: str = Field(..., description="批次名称")
    notes: Optional[str] = Field(None, description="本次迭代说明")
    eval_framework: str = Field("baseline", description="评测框架")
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
    avg_mrr: Optional[float] = None
    avg_ndcg: Optional[float] = None
    avg_map: Optional[float] = None
    avg_recall_at_k: Optional[float] = None
    avg_hits_at_k: Optional[float] = None
    avg_rouge_l: Optional[float] = None
    avg_bleu: Optional[float] = None
    avg_answer_f1: Optional[float] = None
    avg_answer_relevance: Optional[float] = None
    avg_faithfulness: Optional[float] = None
    avg_context_precision: Optional[float] = None
    avg_context_recall: Optional[float] = None
    results: List[EvaluationResultCreate] = Field(default_factory=list)
