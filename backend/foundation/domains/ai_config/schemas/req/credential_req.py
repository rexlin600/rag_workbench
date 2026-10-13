"""凭据库 G2 请求模型（对齐 openapi-draft：CredentialCreate/Update/Rotation/BindingsUpdate）。

明文字段（api_key/access_key/secret_key）仅在本层短暂存在，落库前即被
AES-256-GCM 加密（``foundation.infra.secrets.encrypt_secret``），永不回显。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

CredentialType = Literal["api_key", "ak_sk"]
ConfigType = Literal["llm", "embedding", "rerank", "web_search"]


class CredentialCreateReq(BaseModel):
    """创建凭据请求体（draft: CredentialCreate）。"""

    name: str = Field(..., min_length=1, max_length=200, description="展示名")
    provider: str = Field(..., min_length=1, max_length=64, description="厂商标识")
    credential_type: CredentialType = Field(..., description="凭据类型")
    api_key: str | None = Field(None, description="api_key 明文（仅 api_key 类型必填）")
    access_key: str | None = Field(None, description="AccessKey 明文（仅 ak_sk 类型必填）")
    secret_key: str | None = Field(None, description="SecretKey 明文（仅 ak_sk 类型必填）")


class CredentialUpdateReq(CredentialCreateReq):
    """全量更新凭据请求体（draft: CredentialUpdate；密钥留空 = 不变）。"""


class CredentialRotationReq(BaseModel):
    """密钥轮换请求体（draft: CredentialRotation；至少一项，路由层校验）。

    「至少一项」不在 pydantic 校验器抛：自定义 ValueError 会进入
    RequestValidationError.ctx，全局 422 处理器无法 JSON 序列化原始异常对象。
    """

    api_key: str | None = Field(None, description="新 api_key（api_key 类型）")
    access_key: str | None = Field(None, description="新 AccessKey（ak_sk 类型）")
    secret_key: str | None = Field(None, description="新 SecretKey（ak_sk 类型）")


class CredentialBindingOp(BaseModel):
    """整体变更绑定关系中的单个槽位操作。"""

    config_type: ConfigType = Field(..., description="配置表")
    config_id: int = Field(..., ge=1, description="配置行 ID")
    credential_id: int | None = Field(
        None, ge=1, description="切换到的凭据 ID；null = 解绑"
    )


class CredentialBindingsUpdateReq(BaseModel):
    """整体变更绑定关系请求体（draft: CredentialBindingsUpdate）。"""

    items: list[CredentialBindingOp] = Field(default_factory=list, description="槽位清单")


class CredentialConnectionTestReq(BaseModel):
    """凭据连通性测试请求体（可选）。"""

    timeout_seconds: int = Field(10, ge=1, le=60, description="上游探测超时（秒）")
