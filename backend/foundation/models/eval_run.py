"""评估运行 ORM 模型"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, TIMESTAMP, BigInteger, Boolean, Integer, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

_JSONB = JSON().with_variant(JSONB(), "postgresql")


class EvalRun(SQLModel, table=True):
    __tablename__ = "eval_runs"
    __table_args__ = {}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    eval_set_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    name: Optional[str] = Field(default=None, max_length=128)
    llm_config_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, nullable=True),
        description="本次运行使用的 Judge LLM 配置 ID",
    )
    collection_config: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="本次运行使用的知识库连接参数",
    )
    sample_config: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="抽样参数 {method, size}，供中断后重试复用",
    )
    judge_llm_parameters: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="创建时快照的 Judge LLM 参数覆盖（来自问答编排/工具配置的评测 LLM 分区），保证 run 可复现",
    )
    judge_prompt_template_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, nullable=True),
        description="创建时快照的 RAGAS 评测提示词模板 ID（来自问答编排/工具配置的评测 LLM 分区），保证 run 可复现",
    )
    retrieval_snapshot: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description=(
            "创建时快照的检索编排参数（字段同 RetrievalConfig，预填问答编排值可按 run 调整）；"
            "执行期按此覆盖实时编排，保证 run 可复现且与编排解耦。NULL = 旧 run 跟随实时编排"
        ),
    )
    status: str = Field(
        default="pending",
        max_length=32,
        description="pending / running / done / failed",
    )
    priority: int = Field(
        default=0,
        sa_column=Column(Integer, nullable=False, server_default="0", index=True),
        description="队列优先级（数值越大越先执行；同优先级按创建时间先进先出）",
    )
    claimed_by: Optional[str] = Field(
        default=None,
        max_length=64,
        description="领取该 run 的 eval worker 进程标识（uuid:pid）",
    )
    claimed_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, nullable=True),
        description="worker 领取时间",
    )
    heartbeat_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, nullable=True),
        description="worker 执行心跳时间，用于孤儿 run 判定",
    )
    total_items: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    scored_items: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    avg_faithfulness: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    avg_answer_relevancy: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    avg_context_precision: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    avg_context_recall: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    avg_ragas_score: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    p95_latency_ms: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True),
        description="本次运行单题 QA 耗时 P95（毫秒）；基线门槛 ≤ 6000",
    )
    citation_coverage: Optional[float] = Field(
        default=None,
        sa_column=Column(Numeric(6, 4), nullable=True),
        description="引用覆盖率：有有效 [doc:N] 引用的答案占比；基线门槛 ≥ 0.80",
    )
    qa_error_rate: Optional[float] = Field(
        default=None,
        sa_column=Column(Numeric(6, 4), nullable=True),
        description="QA 失败或超时题数 / 总题数；超过运行门槛时任务标记 failed",
    )
    eval_tokens_used: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    error_message: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True)
    )
    started_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, nullable=True)
    )
    finished_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, nullable=True)
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )


class EvalRunItem(SQLModel, table=True):
    __tablename__ = "eval_run_items"
    __table_args__ = {}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    eval_run_id: int = Field(
        sa_column=Column(BigInteger, nullable=False, index=True)
    )
    eval_set_item_id: int = Field(sa_column=Column(BigInteger, nullable=False))
    question: str = Field(sa_column=Column(Text, nullable=False))
    ground_truth: str = Field(sa_column=Column(Text, nullable=False))
    status: str = Field(
        default="pending_answer",
        max_length=32,
        sa_column=Column(Text, nullable=False, server_default="pending_answer", index=True),
        description="pending_answer / pending_score / scored / error / timeout",
    )
    generated_answer: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True)
    )
    retrieved_contexts: Optional[List[str]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="传给 RAGAS 的 contexts 列表（存为 JSON array）",
    )
    pipeline_trace: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        sa_column=Column(_JSONB, nullable=True),
        description="RAG 执行链路逐步骤追踪（节点/状态/耗时/分来源计数）",
    )
    faithfulness: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    answer_relevancy: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    context_precision: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    context_recall: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    ragas_score: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(6, 4), nullable=True)
    )
    item_tokens_used: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    qa_latency_ms: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True),
        description="单题 QA 调用墙钟耗时（毫秒），含检索与生成",
    )
    citation_markers: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, nullable=True),
        description="答案中 [doc:N] 引用标记总数",
    )
    citation_valid: Optional[bool] = Field(
        default=None,
        sa_column=Column(Boolean, nullable=True),
        description="是否存在至少一个映射到入模上下文的有效引用",
    )
    error_message: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True)
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
