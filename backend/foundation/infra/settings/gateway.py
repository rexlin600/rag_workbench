"""网关设置：模型网关形态 / LLM 超时重试 / 供应商限流 / MASTER_KEY / 嵌入参数。

模型调用的治理参数统一收口在这里：
- GATEWAY__MODE：``local``（默认，进程内 dispatch 到 engine providers）或
  ``grpc``（model_gateway 服务客户端，档 B）；
- LLM 超时 / 重试 / 全局限流开关：engine provider transport 与
  model_gateway 共用的缺省口径；
- 嵌入查询参数：检索 / 评测 / 嵌入策略共用（含按 provider 细分）；
- 供应商并发限流（``rate_limit`` 模块的实际执行者读这里）；
- MASTER_KEY：凭据加密单点注入（secrets.py 消费）。

接口约定：大写常量在进程 import 时固化；小写函数每次调用现读环境变量
（测试需要 monkeypatch.setenv 运行时覆盖的参数用函数形态）。
"""

import os

# ─── 网关形态 ────────────────────────────────────────────────────────────────

# GATEWAY__MODE=local 默认进程内；grpc 为档 B（model_gateway 独立服务）
GATEWAY_MODE = os.getenv("GATEWAY__MODE", "local").strip().lower()


def gateway_mode() -> str:
    """网关形态（运行时读 env，测试可 monkeypatch）。"""
    return os.getenv("GATEWAY__MODE", "local").strip().lower()


GATEWAY_GRPC_TARGET = os.getenv("GATEWAY__GRPC_TARGET", "localhost:50051").strip()
# model_gateway gRPC 服务监听端口（python -m model_gateway）
GATEWAY_GRPC_PORT = int(os.getenv("GATEWAY_GRPC_PORT", "50051"))

# ─── LLM 超时 / 重试（engine transport 与网关共用的缺省口径）────────────────

LLM_CONNECT_TIMEOUT_SECONDS = float(os.getenv("LLM_CONNECT_TIMEOUT_SECONDS", "10"))
# 单次请求 90s：实测 judge 长尾 61s，须留足余量
LLM_REQUEST_TIMEOUT_SECONDS = float(os.getenv("LLM_REQUEST_TIMEOUT_SECONDS", "90"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "1"))

# ─── 全局 LLM 供应商限流开关（false 时 rate_limit 直接放行）──────────────────

LLM_GLOBAL_RATE_LIMIT_ENABLED = os.getenv(
    "LLM_GLOBAL_RATE_LIMIT_ENABLED", "true"
).lower() not in ("0", "false", "no", "off")

# ─── 嵌入参数（检索 / 评测 / 嵌入策略共用）───────────────────────────────────

# 在线查询嵌入的执行器线程数（本地查询嵌入池容量；import 时固化）
EMBED_QUERY_EXECUTOR_WORKERS = int(os.getenv("EMBED_QUERY_EXECUTOR_WORKERS", "8"))
# 离线建库请求参数（model_config 未提供时的缺省；import 时固化）
EMBED_REQUEST_TIMEOUT_ZHIPUAI = float(os.getenv("EMBED_REQUEST_TIMEOUT_ZHIPUAI", "30"))
EMBED_MAX_RETRIES_ZHIPUAI = int(os.getenv("EMBED_MAX_RETRIES_ZHIPUAI", "3"))


def embed_query_request_timeout_alibaba() -> float:
    """在线查询嵌入超时（阿里云/DashScope），运行时读 env。"""
    return float(os.getenv("EMBED_QUERY_TIMEOUT_ALIBABA", "30"))


def embed_query_max_retries_alibaba() -> int:
    """在线查询嵌入重试（阿里云/DashScope），运行时读 env。"""
    return int(os.getenv("EMBED_QUERY_MAX_RETRIES_ALIBABA", "1"))


def embed_query_request_timeout_zhipuai() -> float:
    """在线查询嵌入超时（智谱），运行时读 env。"""
    return float(os.getenv("EMBED_QUERY_TIMEOUT_ZHIPUAI", "30"))


def embed_query_max_retries_zhipuai() -> int:
    """在线查询嵌入重试（智谱），运行时读 env。"""
    return int(os.getenv("EMBED_QUERY_MAX_RETRIES_ZHIPUAI", "1"))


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
