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
    relevant_doc_ids: Optional[List[str]] = None


class EvalQuestionUpdate(BaseModel):
    category: Optional[str] = None
    question: Optional[str] = None
    expected_keywords: Optional[str] = None
    reference_answer: Optional[str] = None
    difficulty: Optional[str] = None
    source: Optional[str] = None
    notes: Optional[str] = None
    relevant_doc_ids: Optional[List[str]] = None


class MetricConfig(BaseModel):
    """无LLM指标的开关配置（默认全开，计算成本极低）。"""

    enable_retrieval_ranking: bool = Field(
        default=True,
        description="启用检索排名指标：MRR（平均倒数排名）、NDCG@5（归一化折损累计增益）、Hits@1（命中率）。需要 expected_keywords 字段。",
    )
    enable_generation_text: bool = Field(
        default=True,
        description="启用生成质量指标：ROUGE-L（最长公共子序列 F1）、Token F1（词袋 F1）。需要 reference_answer 字段。",
    )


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
    metric_config: MetricConfig = Field(default_factory=MetricConfig)
    judge_enabled: bool = False
