"""凭据库 G2 响应模型（对齐 openapi-draft：Credential / CredentialBindings / ConnectionTestResult）。

密钥一律掩码返回，永不回显明文。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from foundation.domains.ai_config.schemas.common import UtcDatetime


class CredentialItem(BaseModel):
    """凭据（draft: Credential；掩码返回）。"""

    id: int = Field(..., description="凭据 ID")
    name: str = Field(..., description="展示名")
    provider: str = Field(..., description="厂商标识")
    credential_type: str = Field(..., description="凭据类型: api_key | ak_sk")
    api_key_masked: str | None = Field(None, description="api_key 掩码；ak_sk 类型为 null")
    access_key_masked: str | None = Field(None, description="AK 掩码；api_key 类型为 null")
    secret_key_masked: str | None = Field(None, description="SK 掩码；api_key 类型为 null")
    status: str = Field(..., description="状态: active | archived")
    rotated_at: UtcDatetime | None = Field(None, description="最近轮换时间，未轮换为 null")
    created_at: UtcDatetime = Field(..., description="创建时间")
    bound_config_ids: list[int] = Field(
        default_factory=list,
        description="绑定该凭据的配置行 ID 清单（llm/embedding/rerank/web_search）",
    )


class CredentialPage(BaseModel):
    """分页凭据列表（draft: PaginatedCredentialResponse）。"""

    items: list[CredentialItem]
    total: int
    page: int
    size: int


class CredentialBindingItem(BaseModel):
    """单条绑定关系（draft: CredentialBinding）。"""

    config_type: str = Field(..., description="配置表: llm | embedding | rerank | web_search")
    config_id: int = Field(..., description="配置行 ID")
    config_name: str = Field(..., description="配置行展示名")
    credential_id: int | None = Field(None, description="当前绑定的凭据 ID，未绑定为 null")


class CredentialBindingsResp(BaseModel):
    """绑定关系清单（draft: CredentialBindings）。"""

    credential_id: int = Field(..., description="目标凭据 ID")
    items: list[CredentialBindingItem] = Field(default_factory=list)


class ConnectionTestResult(BaseModel):
    """连通性测试结果（draft: ConnectionTestResult）。"""

    ok: bool = Field(..., description="是否连通（端点可达且返回 2xx/4xx 视为可达）")
    message: str = Field(..., description="结果说明")
    latency_ms: int | None = Field(None, description="探测耗时（毫秒）")
