"""模型目录三表之一：cfg_model_catalog（方案 B §3.6 / M1）。

字段即 LiteLLM model_prices 原生口径直映射；唯一归一化项是 model_key
= litellm_provider + "/" + 模型名。同步只更新渠道字段列，不覆盖本地列
（display_name 等）；源中消失的条目标 deprecated 不删。
"""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import TIMESTAMP, Boolean, BigInteger, Index, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class ModelCatalogBase(SQLModel):
    model_key: str = Field(max_length=256, description="provider/model 唯一键", index=True)
    provider: str = Field(max_length=128, description="litellm_provider")
    display_name: Optional[str] = Field(default=None, max_length=256, description="本地可编辑展示名")
    mode: Optional[str] = Field(
        default=None, max_length=64, description="chat/embedding/rerank/completion/…"
    )
    endpoints: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSONB), description="由 mode 本地推导的 endpoint 集合"
    )
    protocol: Optional[str] = Field(
        default=None, max_length=64, description="本地推导自 provider（可覆盖）"
    )
    context_window: Optional[int] = Field(default=None, description="上下文窗口")
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens")
    output_vector_size: Optional[int] = Field(default=None, description="输出向量维度")
    input_modalities: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSONB), description="输入模态"
    )
    output_modalities: Optional[list[str]] = Field(
        default=None, sa_column=Column(JSONB), description="输出模态"
    )
    supports_function_calling: bool = Field(default=False, description="支持函数调用")
    supports_parallel_function_calling: bool = Field(default=False, description="支持并行函数调用")
    supports_vision: bool = Field(default=False, description="支持视觉")
    supports_audio_input: bool = Field(default=False, description="支持音频输入")
    supports_audio_output: bool = Field(default=False, description="支持音频输出")
    supports_reasoning: bool = Field(default=False, description="支持思考")
    supports_prompt_caching: bool = Field(default=False, description="支持提示词缓存")
    supports_response_schema: bool = Field(
        default=False, description="支持 JSON 输出（supported_openai_params 含 response_format）"
    )
    supported_params: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(JSONB),
        description="supported_openai_params；源缺失则 NULL=不做白名单限制",
    )
    input_cost_per_token: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 10)), description="输入单价/每 token"
    )
    output_cost_per_token: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 10)), description="输出单价/每 token"
    )
    cache_read_cost_per_token: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 10)), description="缓存读单价"
    )
    cache_creation_cost_per_token: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 10)), description="缓存写单价"
    )
    input_cost_per_second: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 10)), description="音频输入按秒计费"
    )
    output_cost_per_second: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 10)), description="音频输出按秒计费"
    )
    image_cost_per_image: Optional[float] = Field(
        default=None, sa_column=Column(Numeric(18, 6)), description="图像输出单价/张"
    )
    pricing_raw: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSONB), description="原始条目整包快照（对账/审计）"
    )
    tpm: Optional[int] = Field(default=None, description="每分钟 token 限流")
    rpm: Optional[int] = Field(default=None, description="每分钟请求限流")
    source: str = Field(
        default="litellm_json",
        max_length=32,
        description="来源: litellm_json | manual（自定义模型入快照表）",
    )
    status: str = Field(
        default="active",
        max_length=32,
        description="active | deprecated（源中消失标记，不删行）",
    )


class ModelCatalog(ModelCatalogBase, table=True):
    """模型目录快照表"""

    __tablename__ = "cfg_model_catalog"
    __table_args__ = (Index("ix_cfg_model_catalog_provider_mode", "provider", "mode"),)

    id: Optional[int] = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    synced_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP), description="最近同步命中时间"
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
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )
