from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from foundation.domains.qa.schemas.retrieval_mode import RetrievalMode


class EvalRunResp(BaseModel):
    id: int
    eval_set_id: int
    name: Optional[str] = None
    llm_config_id: Optional[int] = None
    judge_llm_parameters: Optional[Dict[str, Any]] = None
    judge_prompt_template_id: Optional[int] = None
    collection_config: Optional[Dict[str, Any]] = None
    sample_config: Optional[Dict[str, Any]] = None
    retrieval_snapshot: Optional[Dict[str, Any]] = None
    status: str
    priority: int = 0
    total_items: int
    scored_items: int
    avg_faithfulness: Optional[float] = None
    avg_answer_relevancy: Optional[float] = None
    avg_context_precision: Optional[float] = None
    avg_context_recall: Optional[float] = None
    avg_ragas_score: Optional[float] = None
    p95_latency_ms: Optional[int] = None
    citation_coverage: Optional[float] = None
    qa_error_rate: Optional[float] = None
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
    priority: int = Field(
        default=0, ge=-100, le=100,
        description="评测队列优先级（数值越大越先执行；同优先级 FIFO）",
    )
    llm_config_id: Optional[int] = Field(
        default=None,
        description=(
            "已废弃：Judge LLM 统一由「问答编排 → 工具配置 → 评测 LLM」决定，"
            "此字段仅为兼容旧客户端保留，传入值会被忽略"
        ),
    )
    collection_config: Dict[str, Any] = Field(
        description=(
            "本次运行使用的知识库连接参数"
            "（provider/vector_db_name/collection_name/embedding_provider/embedding_model/dimension）"
        ),
    )
    sample_method: str = Field(
        default="random",
        description="抽样方式：目前仅支持 random（随机抽样）",
    )
    retrieval_mode: Optional[RetrievalMode] = Field(
        None,
        description="检索模式覆盖（路径预设）；缺省跟随当前问答编排的 retrieval_mode。归档进 run 的 collection_config",
    )
    retrieval_snapshot: Optional[Dict[str, Any]] = Field(
        None,
        description=(
            "检索编排参数快照（字段同 RetrievalConfig；发起页预填问答编排值可按 run 调整）。"
            "执行期按此整体覆盖实时编排，实现评测与问答编排解耦；缺省 NULL = 跟随实时编排（旧行为）"
        ),
    )
    sample_size: int = Field(
        default=10,
        ge=1,
        le=10000,
        description="抽样条数，实际条数不超过数据集总量",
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

    @field_validator("sample_method")
    @classmethod
    def normalize_sample_method(cls, v: str) -> str:
        method = (v or "random").strip().lower()
        if method != "random":
            raise ValueError("sample_method 仅支持 random")
        return method

    @field_validator("retrieval_snapshot")
    @classmethod
    def normalize_retrieval_snapshot(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """经 RetrievalConfig 校验并归一化后落库：未知字段直接拒绝（extra=forbid），
        保证快照与执行期合并用的是同一套字段语义与迁移规则。"""
        if v is None:
            return None
        if not isinstance(v, dict):
            raise ValueError("retrieval_snapshot 必须是对象")
        from foundation.domains.qa.schemas.dto.qa_config_sections_dto import RetrievalConfig

        try:
            normalized = RetrievalConfig.model_validate(dict(v))
        except Exception as exc:
            raise ValueError(f"retrieval_snapshot 字段非法: {exc}") from exc
        return normalized.model_dump(mode="json")


class EvalRunItemResp(BaseModel):
    id: int
    eval_run_id: int
    eval_set_item_id: int
    question: str
    ground_truth: str
    status: str
    generated_answer: Optional[str] = None
    retrieved_contexts: Optional[List[str]] = None
    pipeline_trace: Optional[List[Dict[str, Any]]] = None
    faithfulness: Optional[float] = None
    answer_relevancy: Optional[float] = None
    context_precision: Optional[float] = None
    context_recall: Optional[float] = None
    ragas_score: Optional[float] = None
    item_tokens_used: int
    qa_latency_ms: Optional[int] = None
    citation_markers: Optional[int] = None
    citation_valid: Optional[bool] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PaginatedRunItemsResp(BaseModel):
    items: List[EvalRunItemResp]
    total: int
    page: int
    page_size: int
