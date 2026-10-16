"""任务模型（阶段 6a：ai_llm_tasks 独立实体表）。

提示词优化 / 评测 LLM / 图谱抽取三个后台任务场景此前挂在唯一一条
qa_configs（QAConfigDefaults）的 fast_llm_config JSONB 分区上，只能随问答
编排一起读改写；本表将其升级为独立资源：每类型（task_type）仅一条未删除
记录，编辑即覆盖，删除即回到「未配置」语义（消费方各自回退）。

- ``task_type``：prompt_optimize / eval / graph_extract 三类（CHECK 白名单）；
- ``llm_config_id`` → ai_llm_configs、``prompt_template_id`` → ai_prompt_templates
  均为 RESTRICT 逻辑外键（服务层校验存在性与启用状态）；
- 类型唯一：部分唯一索引 ``ux_llm_task_type_active``（软删不占坑，与
  knowledge_documents 的 ux_kb_external_document_active 同款双方言写法）。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

TASK_TYPES = ("prompt_optimize", "eval", "graph_extract")

# 任务类型 → 后端强校验的提示词模板类型（与消费方 require_prompt_template 对齐）
TASK_PROMPT_TEMPLATE_TYPES: dict[str, int] = {
    "eval": 20,
    "graph_extract": 19,
    "prompt_optimize": 14,
}


class LLMTask(SQLModel, table=True):
    """后台任务模型绑定（每 task_type 至多一条未删除记录）。"""

    __tablename__ = "ai_llm_tasks"
    __table_args__ = (
        CheckConstraint(
            "task_type IN ('prompt_optimize','eval','graph_extract')",
            name="ck_llm_task_type",
        ),
        # 类型唯一（软删不占坑）：同 task_type 未删除行至多一条
        Index(
            "ux_llm_task_type_active",
            "task_type",
            unique=True,
            postgresql_where=text("deleted_flag = false"),
            sqlite_where=text("deleted_flag = 0"),
        ),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        description="自增主键",
    )
    task_type: str = Field(
        max_length=32,
        sa_column=Column(String(32), nullable=False, index=True),
        description="任务类型：prompt_optimize-提示词优化 / eval-评测 LLM / graph_extract-图谱抽取",
    )
    name: str = Field(
        max_length=200,
        sa_column=Column(String(200), nullable=False),
        description="任务显示名",
    )
    description: str | None = Field(
        default=None,
        sa_column=Column(Text, nullable=True),
        description="任务说明（可空）",
    )
    llm_config_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("ai_llm_configs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        description="绑定的 LLM 配置 ID（ai_llm_configs.id，须存在且启用）",
    )
    prompt_template_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("ai_prompt_templates.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        description="绑定的提示词模板 ID（ai_prompt_templates.id，类型须匹配）",
    )
    llm_parameters: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="LLM 参数覆盖（temperature / max_tokens / timeout / max_retries 等）",
    )
    enabled: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default="true", index=True),
        description="是否启用（停用后消费方按未配置回退）",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="删除标记",
    )
    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
