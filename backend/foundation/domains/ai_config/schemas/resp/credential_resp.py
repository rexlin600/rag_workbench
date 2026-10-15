"""凭据库响应模型（对齐 openapi-draft：Credential / CredentialReveal / ConnectionTestResult）。

列表/更新/轮换一律掩码返回；唯一可回显明文的入口是 CredentialReveal
（编辑页「小眼睛」解码查看原值）。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from foundation.domains.ai_config.schemas.common import UtcDatetime


class CredentialItem(BaseModel):
    """凭据（draft: Credential；掩码返回）。"""

    id: int = Field(..., description="凭据 ID")
    name: str = Field(..., description="展示名")
    provider: str = Field(..., description="厂商标识")
    credential_type: str = Field(..., description="凭据类型: api_key | ak_sk | basic")
    endpoint: str | None = Field(None, description="服务接入点地址（明文，非密钥）")
    api_key_masked: str | None = Field(None, description="api_key 掩码；ak_sk/basic 类型为 null")
    access_key_masked: str | None = Field(None, description="AK 掩码；api_key/basic 类型为 null")
    secret_key_masked: str | None = Field(None, description="SK 掩码；api_key/basic 类型为 null")
    username_masked: str | None = Field(None, description="用户名掩码；仅 basic 类型")
    status: str = Field(..., description="状态: active | archived")
    rotated_at: UtcDatetime | None = Field(None, description="最近轮换时间，未轮换为 null")
    created_at: UtcDatetime = Field(..., description="创建时间")


class CredentialPage(BaseModel):
    """分页凭据列表（draft: PaginatedCredentialResponse）。"""

    items: list[CredentialItem]
    total: int
    page: int
    size: int


class CredentialRevealResp(BaseModel):
    """凭据明文（draft: CredentialReveal；编辑页「小眼睛」解码查看原值）。

    按凭据类型只填充对应字段：api_key 类型仅 api_key；ak_sk 类型仅
    access_key + secret_key；basic 类型仅 username + password。
    """

    credential_id: int = Field(..., description="凭据 ID")
    credential_type: str = Field(..., description="凭据类型: api_key | ak_sk | basic")
    endpoint: str | None = Field(None, description="服务接入点地址（明文，非密钥）")
    api_key: str | None = Field(None, description="api_key 明文（仅 api_key 类型）")
    access_key: str | None = Field(None, description="AccessKey 明文（仅 ak_sk 类型）")
    secret_key: str | None = Field(None, description="SecretKey 明文（仅 ak_sk 类型）")
    username: str | None = Field(None, description="用户名明文（仅 basic 类型）")
    password: str | None = Field(None, description="密码明文（仅 basic 类型）")


class ConnectionTestResult(BaseModel):
    """连通性测试结果（draft: ConnectionTestResult）。"""

    ok: bool = Field(..., description="是否连通（端点可达且返回 2xx/4xx 视为可达）")
    message: str = Field(..., description="结果说明")
    latency_ms: int | None = Field(None, description="探测耗时（毫秒）")


class CredentialUsageItem(BaseModel):
    """凭据引用明细项（跨配置表反查）。"""

    kind: str = Field(..., description="配置类型: llm | embedding | rerank | websearch | vector")
    kind_label: str = Field(..., description="配置类型中文名（大模型/嵌入模型/…）")
    config_id: int = Field(..., description="引用方的配置 ID")
    name: str = Field(..., description="引用方配置名")


class CredentialUsage(BaseModel):
    """凭据引用反查结果（删除保护提示与凭据库引用展示共用）。"""

    total: int = Field(..., description="引用总数")
    items: list[CredentialUsageItem] = Field(default_factory=list, description="引用明细")
