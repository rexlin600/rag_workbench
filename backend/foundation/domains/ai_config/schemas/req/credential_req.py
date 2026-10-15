"""凭据库请求模型（对齐 openapi-draft：CredentialCreate/Update/Rotation）。

明文字段（api_key/access_key/secret_key）仅在本层短暂存在，落库前即被
AES-256-GCM 加密（``foundation.infra.secrets.encrypt_secret``）；
明文回显仅经 reveal 端点（编辑页「小眼睛」查看原值）。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

CredentialType = Literal["api_key", "ak_sk", "basic"]


class CredentialCreateReq(BaseModel):
    """创建凭据请求体（draft: CredentialCreate）。"""

    name: str = Field(..., min_length=1, max_length=200, description="展示名（全局唯一）")
    provider: str = Field(..., min_length=1, max_length=64, description="厂商标识（注册表 slug，如 aliyun/zhipu/dashvector）")
    credential_type: CredentialType = Field(..., description="凭据类型")
    endpoint: str | None = Field(None, max_length=512, description="服务接入点地址（明文，非密钥）")
    api_key: str | None = Field(None, description="api_key 明文（仅 api_key 类型必填）")
    access_key: str | None = Field(None, description="AccessKey 明文（仅 ak_sk 类型必填）")
    secret_key: str | None = Field(None, description="SecretKey 明文（仅 ak_sk 类型必填）")
    username: str | None = Field(None, max_length=128, description="用户名明文（仅 basic 类型必填）")
    password: str | None = Field(None, description="密码明文（仅 basic 类型必填）")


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


class CredentialConnectionTestReq(BaseModel):
    """凭据连通性测试请求体（可选）。"""

    timeout_seconds: int = Field(10, ge=1, le=60, description="上游探测超时（秒）")
