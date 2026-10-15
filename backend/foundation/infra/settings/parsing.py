"""解析服务设置（doc_parsing：gRPC 承载与对象存储）。

PARSING__* 约定与 GATEWAY__* 同构：``inproc``（默认，进程内调用 engine
processing loader）或 ``grpc``（doc_parsing 服务流式解析回传）。
doc_parsing 服务本体与 compose 的存储段（MinIO）从这里取连接参数。
"""

import os

# PARSING__MODE=inproc 默认；grpc 为 doc_parsing 独立服务形态
PARSING_MODE = os.getenv("PARSING__MODE", "inproc").strip().lower()
PARSING_GRPC_TARGET = os.getenv("PARSING__GRPC_TARGET", "localhost:50052").strip()
# 单文档解析回传流的整体超时（秒）
PARSING_STREAM_TIMEOUT_SECONDS = float(os.getenv("PARSING__STREAM_TIMEOUT_SECONDS", "300"))

# ─── gRPC 服务承载（python -m doc_parsing）──────────────────────────────────

PARSING_GRPC_PORT = int(os.getenv("PARSING_GRPC_PORT", "50052"))
# 批次回传大小（chunks/批）：平衡流式时延与消息体积
PARSING_GRPC_BATCH_SIZE = int(os.getenv("PARSING_GRPC_BATCH_SIZE", "16"))

# ─── 文档对象存储（MinIO；compose 的 PARSING__STORAGE_* 同名内置默认）──────

PARSING_STORAGE_ENDPOINT = os.getenv(
    "PARSING__STORAGE_ENDPOINT", "http://127.0.0.1:9000"
)
PARSING_STORAGE_ACCESS_KEY = os.getenv("PARSING__STORAGE_ACCESS_KEY", "minioadmin")
PARSING_STORAGE_SECRET_KEY = os.getenv("PARSING__STORAGE_SECRET_KEY", "minioadmin")
PARSING_STORAGE_BUCKET = os.getenv("PARSING__STORAGE_BUCKET", "ragwb-documents")
