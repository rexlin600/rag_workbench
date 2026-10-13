"""gateway 层：ModelGateway 契约（foundation.contracts.gateway）的承载实现。

- ``local``：进程内分发到 provider 适配器（默认形态，GATEWAY__MODE=local）
- ``grpc_client``：独立 model_gateway 服务的客户端（档 B，Wave1-C 补全，当前为桩）

经 :func:`get_model_gateway` 按环境变量取形态；调用方（server/ingest/domains）
只依赖 contracts 里的协议签名，不感知承载差异。
"""
from __future__ import annotations

import os
from typing import Any

from foundation.contracts.gateway import ModelGateway

#: 网关承载形态的环境开关（GATEWAY__MODE=local | grpc）
GATEWAY_MODE_ENV = "GATEWAY__MODE"


def get_model_gateway() -> Any:
    """按 GATEWAY__MODE 返回网关形态（local 默认；grpc 当前为桩）。"""
    from foundation.engine.gateway.grpc_client import GrpcModelGateway
    from foundation.engine.gateway.local import get_local_model_gateway

    mode = (os.getenv(GATEWAY_MODE_ENV) or "local").strip().lower()
    if mode == "grpc":
        return GrpcModelGateway()
    return get_local_model_gateway()


__all__ = ["GATEWAY_MODE_ENV", "ModelGateway", "get_model_gateway"]
