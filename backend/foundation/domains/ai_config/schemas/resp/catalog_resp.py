"""模型目录响应模型（对齐 openapi-draft：CatalogModel / CatalogProvider）。

supports_* 布尔直出（D5 口径）：目录快照明确为 true 才是 true，缺失一律 false，
不由厂商名猜测。
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CatalogModelCost(BaseModel):
    """目录计费快照（原币 /1M tokens + 货币标注，用户决策 #5）。

    目录底稿以 /1M 直值为准；``currency`` 标注原币（USD 缺省 / CNY 为
    厂商刊例原币元每百万 tokens，不换算）；读取侧仅保留对疑似 per-token
    小额值的防御性换算。
    """

    input_per_1m: float = Field(..., description="输入单价 /1M tokens（原币）")
    output_per_1m: float = Field(..., description="输出单价 /1M tokens（原币）")
    cache_read_per_1m: float | None = Field(
        None, description="缓存读单价 /1M tokens（原币）"
    )
    currency: str = Field(
        "USD", description="计价货币：USD | CNY（CNY 为厂商刊例原币，不换算）"
    )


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
    dimension: int | None = Field(None, description="输出向量默认维度")
    dimensions: list[int] | None = Field(None, description="输出向量维度列表（从大到小排序；单维度模型仅一个元素）")
    cost: CatalogModelCost | None = Field(None, description="计费快照（$/1M 单源）")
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


class ProviderOptionItem(BaseModel):
    """厂商选项（轻量，不含模型清单）：凭据建档 / 配置绑定凭据的下拉数据源。"""

    value: str = Field(..., description="厂商标识（注册表规范 slug）")
    label: str = Field(..., description="显示名")
    capabilities: list[str] = Field(
        default_factory=list,
        description="能力声明: llm|embedding|rerank|vision|asr|vector|graph|storage|parsing|websearch",
    )
    requires_auth: bool = Field(True, description="是否必须凭据（false=本地/免鉴权服务，绑定可空）")
    default_credential_type: str = Field("", description="默认凭据形态: api_key|ak_sk|basic（缺省 api_key）")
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
