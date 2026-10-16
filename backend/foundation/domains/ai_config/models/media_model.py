"""视觉与语音模型配置入库 ai_media_model_configs（知识库直配 · 媒体加工）。

知识库媒体配置（knowledge_base_media_configs）通过外键直接绑定
``model_kind='vision'`` / ``'asr'`` 的模型实例；服务层在事务内校验
kind 与绑定列的匹配关系（见方案 §5「knowledge_base_media_configs」）。
敏感连接参数（API Key）不落本表，统一经 ``credential_id`` 托管凭据库。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    CheckConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlmodel import JSON, Column, Field, SQLModel


class MediaModelConfig(SQLModel, table=True):
    """视觉（VLM）/ 语音（ASR）模型配置实例"""

    __tablename__ = "ai_media_model_configs"
    __table_args__ = (
        CheckConstraint(
            "model_kind IN ('vision', 'asr')",
            name="ck_ai_media_model_kind",
        ),
        UniqueConstraint(
            "provider", "model_name", name="uq_ai_media_model_provider_model"
        ),
        Index(
            "ix_ai_media_model_available",
            "model_kind",
            "is_enabled",
            postgresql_where=text("deleted_flag = false"),
            sqlite_where=text("deleted_flag = false"),
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    provider: str = Field(
        max_length=64, description="提供方标识（如 openai、dashscope、本地）"
    )
    provider_display_name: str = Field(max_length=128, description="提供方展示名")
    model_name: str = Field(max_length=128, description="模型标识（provider 内唯一）")
    model_display_name: str = Field(max_length=256, description="模型展示名")
    model_kind: str = Field(
        max_length=16,
        index=True,
        description="模型类别：vision（视觉理解）/ asr（语音识别）",
    )
    base_url: str | None = Field(
        default=None, max_length=512, description="自建/代理接入地址（可选）"
    )
    credential_id: int | None = Field(
        default=None,
        index=True,
        description="绑定凭据 ID（ai_credentials.id；密钥托管凭据库，逻辑关联）",
    )
    capabilities: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="能力声明（图像描述/OCR/表格理解；转写语言/时长上限等）",
    )
    default_parameters: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="默认调用参数（温度、最大输出、语言提示等）",
    )
    is_enabled: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default="true", index=True),
        description="是否可用于新绑定与运行",
    )
    config_revision: int = Field(
        default=1,
        sa_column=Column(BigInteger, nullable=False, server_default="1"),
        description="配置代次（每次修改递增；快照只读取，不回写）",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=text("current_timestamp"), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=text("current_timestamp"),
            onupdate=text("current_timestamp"),
            nullable=False,
        ),
    )
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
