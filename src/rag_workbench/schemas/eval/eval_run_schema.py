from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class EvalRunResp(BaseModel):
    id: int
    eval_set_id: int
    name: Optional[str] = None
    llm_config_id: Optional[int] = None
    collection_config: Optional[Dict[str, Any]] = None
    sample_config: Optional[Dict[str, Any]] = None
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
    llm_config_id: int = Field(description="本次运行使用的 Judge LLM")
    collection_config: Dict[str, Any] = Field(
        description=(
            "本次运行使用的知识库连接参数"
            "（provider/vector_db_name/collection_name/embedding_provider/embedding_model/dimension）"
        ),
    )
    sample_method: str = Field(
        default="random",
        description="抽样方式：random（随机抽样）/ stratified（分类抽样）",
    )
    sample_size: int = Field(
        default=10,
        ge=1,
        le=10000,
        description="抽样条数，实际条数不超过数据集总量",
    )
    sample_categories: Optional[List[str]] = Field(
        default=None,
        description="分类抽样时限定的分类列表；None 或空列表表示不限制（从全量分类抽）",
    )

    @field_validator("collection_config")
    @classmethod
    def require_collection_keys(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        required = (
            "provider",
            "vector_db_name",
            "collection_name",
            "embedding_provider",
            "embedding_model",
        )
        missing = [key for key in required if not v.get(key)]
        if missing:
            raise ValueError(f"collection_config 缺少字段: {', '.join(missing)}")
        return v

    @field_validator("sample_categories")
    @classmethod
    def clean_categories(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if not v:
            return None
        cleaned = [c.strip() for c in v if c and c.strip()]
        return cleaned or None


class EvalRunItemResp(BaseModel):
    id: int
    eval_run_id: int
    eval_set_item_id: int
    question: str
    ground_truth: str
    category: Optional[str] = None
    difficulty: Optional[str] = None
    query_kind: Optional[str] = "single"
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
    by_query_kind: List[BreakdownRowResp] = Field(default_factory=list)
