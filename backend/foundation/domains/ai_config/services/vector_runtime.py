"""向量库运行时装配：``ai_vector_databases`` 行 → 策略 config 的唯一入口。

业务域（pipeline / graph / qa / eval）构建向量策略前一律经
``build_vector_config`` 取 config，不再各自展开 ``parameters`` 列表——
口径只有一条：非敏感连接参数来自 ``parameters`` 键值，敏感参数
（账号/密码、API Key）不在 config 中出现明文，仅透传 ``credential_id``，
由策略/探针经 ``engine.provider.credentials.resolve_runtime_credential``
在连接时解密（凭据库唯一合法密钥源）。
"""

from __future__ import annotations

from typing import Any


def build_vector_config(vector_db: Any) -> dict[str, Any]:
    """VectorDatabase 行 → 策略 config：parameters 键值 + credential_id。

    兼容 ``parameters`` 两种历史形态（``[{name, value}]`` 列表 / 单键 dict）；
    空值回退条目 ``default``；绑定了凭据时附带 ``credential_id`` 供策略
    运行时解密取钥。config 中不出现任何敏感明文（工厂缓存键安全）。
    """
    config: dict[str, Any] = {}
    parameters = getattr(vector_db, "parameters", None)
    if isinstance(parameters, dict):
        config = dict(parameters)
    elif isinstance(parameters, list):
        for param in parameters:
            if not isinstance(param, dict):
                continue
            name = param.get("name")
            if not name:
                continue
            value = param.get("value")
            if value is None or value == "":
                value = param.get("default")
            config[str(name)] = value
    credential_id = getattr(vector_db, "credential_id", None)
    if credential_id:
        config["credential_id"] = credential_id
    return config
