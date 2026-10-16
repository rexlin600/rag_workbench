"""图谱抽取词表 ORM 模型。

一行一个实体/关系词条：
- `collection_name=''` = 全局预设，对所有知识库直接生效；
- `collection_name='<库>'` = 本库稀疏覆盖（按 (kind,label) 覆盖 enabled/deleted/描述，或新增本库独有词条）。

详见 docs/g1-final-closure-plan.md §4.3/§4.4；种子见 sql/init.sql。
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    TIMESTAMP,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

_JSON = JSON().with_variant(JSONB(), "postgresql")


class GraphSchemaType(SQLModel, table=True):
    __tablename__ = "graph_schema_type"
    __table_args__ = (
        UniqueConstraint(
            "collection_name", "kind", "label", name="uk_graph_schema_type"
        ),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
        description="自增主键",
    )
    collection_name: str = Field(
        max_length=256,
        index=True,
        description="作用域 graph_id；'' = 全局预设（对所有库生效）",
    )
    kind: str = Field(max_length=16, description="entity | relation")
    label: str = Field(max_length=128, description="词条规范名")
    description: str | None = Field(
        default=None,
        sa_column=Column(Text),
        description="一行定义（注入 prompt）",
    )
    examples: list[str] = Field(
        default_factory=list,
        sa_column=Column(_JSON, nullable=False),
        description="实体示例",
    )
    source_hint: list[str] = Field(
        default_factory=list,
        sa_column=Column(_JSON, nullable=False),
        description="关系主体约束",
    )
    target_hint: list[str] = Field(
        default_factory=list,
        sa_column=Column(_JSON, nullable=False),
        description="关系客体约束",
    )
    origin: str = Field(
        default="user",
        max_length=16,
        description="来源：preset | user | observed | promoted",
    )
    enabled: bool = Field(default=True, description="是否注入 prompt")
    deleted_flag: bool = Field(default=False, description="逻辑删除")
    pack: str = Field(
        default="base", max_length=32, description="领域包标签（批量勾选）"
    )
    required: bool = Field(default=False, description="预设必填：恒注入且不可停用/删除")
    display_config: dict | None = Field(
        default=None,
        sa_column=Column(_JSON),
        description="展示配置（P1-10）：{color, shape}——图谱探索页类型颜色/形状，跨设备一致",
    )
    sort_order: int = Field(
        default=0,
        sa_column=Column(Integer, nullable=False, server_default="0"),
        description="注入 prompt 的稳定顺序",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
