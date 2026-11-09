"""厂商管理响应模型（对齐 openapi-draft：ProviderOption）。

厂商只维护基础档案（名称 / 图标 / BaseURL / 官网 / 适用场景）；模型参数与
能力特性不再随厂商下发，由用户在各配置页手动填写。categories 场景标签仅
用于下拉筛选与归类展示，不构成绑定规则。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ProviderOptionItem(BaseModel):
    """厂商选项（轻量档案）：凭据建档 / 配置绑定 / 各配置页厂商下拉的数据源。

    选中后前端只自动填充展示名（label）与 base_url；不再携带能力声明、
    鉴权口径与默认凭据形态。
    """

    value: str = Field(..., description="厂商标识（厂商管理表规范 slug）")
    label: str = Field(..., description="展示名")
    name_zh: str | None = Field(None, description="厂商中文名称")
    name_en: str | None = Field(None, description="厂商英文名称")
    categories: list[str] = Field(
        default_factory=list,
        description="适用场景标签（llm/embedding/rerank/vision/asr/vector/graph/"
        "storage/parsing/websearch；仅用于下拉筛选与归类）",
    )
    base_url: str = Field("", description="默认 API 地址（选厂商后自动带出）")
    website: str = Field("", description="厂商官网地址")
    icon_url: str = Field("", description="图标地址")
    credential_test_supported: bool = Field(
        True, description="是否支持凭据连通性测试（false 时前端屏蔽测试按钮）"
    )
    credential_test_requires_endpoint: bool = Field(
        False, description="测试是否要求凭据已填写接入点地址（Endpoint）"
    )
    credential_test_note: str = Field(
        "", description="不可测试原因 / 补充提示（可测试时可为空）"
    )

    @field_validator("categories", mode="before")
    @classmethod
    def _null_categories_to_empty(cls, v):
        return [] if v is None else v
