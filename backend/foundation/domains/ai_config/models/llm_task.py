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

# 内建三类任务（消费方按 task_type 精确读取；自定义任务类型不受此限）
TASK_TYPES = ("prompt_optimize", "eval", "graph_extract")

# 内建任务类型目录：label 与默认描述（前端新建任务时自动带入，可编辑）
TASK_TYPE_CATALOG: dict[str, dict[str, str]] = {
    "prompt_optimize": {
        "label": "提示词优化",
        "description": "模板库提示词的智能改写，按目标类型优化 system / user 提示词并校验变量占位符。",
    },
    "eval": {
        "label": "评测 LLM",
        "description": "评测任务的 RAGAS Judge，按评分准则对答案与引用逐项打分并快照进评测运行。",
    },
    "graph_extract": {
        "label": "抽取 LLM",
        "description": "图谱构建窗口抽取实体与关系（schema 白名单 + 严格 JSON 契约）。",
    },
}

# 内建类型 → 后端强校验的提示词模板类型（与消费方 require_prompt_template 对齐）；
# 自定义任务类型不在映射内：仅校验模板存在且启用，不强制模板类型匹配
TASK_PROMPT_TEMPLATE_TYPES: dict[str, int] = {
    "eval": 20,
    "graph_extract": 19,
    "prompt_optimize": 14,
}


class LLMTask(SQLModel, table=True):
    """后台任务模型绑定（每 task_type 至多一条未删除记录）。"""

    __tablename__ = "ai_llm_tasks"
    __table_args__ = (
        # 类型唯一（软删不占坑）：同 task_type 未删除行至多一条
        # （历史 CHECK 白名单 ck_llm_task_type 已随自定义任务类型能力移除，
        #  重启迁移会对其执行 DROP CONSTRAINT IF EXISTS 兜底）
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
        description="任务类型 key：内建 prompt_optimize / eval / graph_extract，或自定义小写字母数字下划线（同类型唯一）",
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
