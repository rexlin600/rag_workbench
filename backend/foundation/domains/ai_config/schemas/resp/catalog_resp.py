"""模型目录响应模型（对齐 openapi-draft：CatalogModel / CatalogProvider）。

supports_* 布尔直出（D5 口径）：目录快照明确为 true 才是 true，缺失一律 false，
不由厂商名猜测。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CatalogModelItem(BaseModel):
    """目录条目（draft: CatalogModel；provider/model 归一为 model_key）。"""

    model_key: str = Field(..., description="provider/model 唯一键")
    provider: str = Field(..., description="厂商标识")
    id: str = Field(..., description="模型名（model_key 去厂商前缀）")
    name: str = Field(..., description="展示名")
    type: str = Field(..., description="模型类型: chat / embedding / rerank / …")
    aliases: list[str] = Field(default_factory=list, description="别名")
    reasoning: bool = Field(False, description="是否思考模型")
    input: list[str] = Field(default_factory=lambda: ["text"], description="输入模态")
    context_window: int | None = Field(None, description="上下文窗口")
    max_output_tokens: int | None = Field(None, description="最大输出 tokens")
    dimension: int | None = Field(None, description="输出向量维度")
    cost: dict[str, Any] | None = Field(None, description="计费快照（原始渠道口径）")
    source: str = Field("", description="参数文档出处（缺省为来源标识）")
    capabilities: dict[str, bool] = Field(default_factory=dict, description="能力徽章集合")
    supports_vision: bool = Field(False, description="支持视觉；目录未明确即 false")
    supports_reasoning: bool = Field(False, description="支持思考；目录未明确即 false")


class CatalogModelPage(BaseModel):
    """目录分页（draft: CatalogModelPage）。"""

    items: list[CatalogModelItem]
    total: int
    page: int
    size: int


class CatalogProviderItem(BaseModel):
    """厂商级联项（draft: CatalogProvider）。"""

    value: str = Field(..., description="厂商标识")
    label: str = Field(..., description="显示名")
    description: str = Field("", description="厂商说明")
    website: str = Field("", description="官方平台地址")
    api_base: str = Field("", description="默认 API 地址（选厂商后自动带出）")
    icon_url: str = Field("", description="图标地址")
    model_types: list[str] = Field(default_factory=list, description="支持的模型类型")
    models: list[CatalogModelItem] = Field(default_factory=list, description="目录模型清单")
