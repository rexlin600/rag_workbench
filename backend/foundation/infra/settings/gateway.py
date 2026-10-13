"""网关设置：模型网关形态 / LLM 超时重试 / 供应商限流 / MASTER_KEY。

模型调用的治理参数统一收口在这里：
- GATEWAY__MODE：``local``（默认，进程内 dispatch 到 engine providers）或
  ``grpc``（model_gateway 服务客户端，档 B）；
- LLM 超时 / 重试：engine provider transport 与 model_gateway 共用的缺省口径；
- 供应商并发限流（``rate_limit`` 模块的实际执行者读这里）；
- MASTER_KEY：凭据加密单点注入（secrets.py 消费）。
"""

import os

# ─── 网关形态 ────────────────────────────────────────────────────────────────

# GATEWAY__MODE=local 默认进程内；grpc 为档 B（model_gateway 独立服务）
GATEWAY_MODE = os.getenv("GATEWAY__MODE", "local").strip().lower()
GATEWAY_GRPC_TARGET = os.getenv("GATEWAY__GRPC_TARGET", "localhost:50051").strip()

# ─── LLM 超时 / 重试（engine transport 与网关共用的缺省口径）────────────────

LLM_CONNECT_TIMEOUT_SECONDS = float(os.getenv("LLM_CONNECT_TIMEOUT_SECONDS", "10"))
LLM_REQUEST_TIMEOUT_SECONDS = float(os.getenv("LLM_REQUEST_TIMEOUT_SECONDS", "60"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "2"))

# ─── 供应商并发限流（rate_limit.py 的默认表与 env 覆盖键）────────────────────

# env 覆盖键模板：{CALL_TYPE}_CONCURRENCY_{PROVIDER}（如 LLM_CONCURRENCY_ALIBABA）
PROVIDER_CONCURRENCY_ENV_TEMPLATE = "{call_type}_CONCURRENCY_{provider}"
# 未知供应商的全局兜底并发
PROVIDER_CONCURRENCY_FALLBACK = int(os.getenv("PROVIDER_CONCURRENCY_FALLBACK", "8"))


def concurrency_env_key(call_type: str, provider: str) -> str:
    """供应商并发 env 覆盖键（LLM_CONCURRENCY_ZHIPUAI 形式）。"""
    normalized = (provider or "unknown").strip().upper().replace(".", "_").replace("-", "_")
    return PROVIDER_CONCURRENCY_ENV_TEMPLATE.format(
        call_type=(call_type or "").strip().upper(), provider=normalized
    )


# ─── MASTER_KEY（凭据加密；secrets.py 消费）─────────────────────────────────

MASTER_KEY_ENV = "MASTER_KEY"
