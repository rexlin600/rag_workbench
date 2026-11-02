"""解析服务设置（doc_parsing：gRPC 承载）。

PARSING__* 约定与 GATEWAY__* 同构：``inproc``（默认，进程内调用 engine
processing loader）或 ``grpc``（doc_parsing 服务流式解析回传）。
解析对象存储（MinIO）连接不在此承载：主源为文件存储注册表
（ai_file_storages，「数据存储」页管理），doc_parsing.storage 运行时读取。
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
