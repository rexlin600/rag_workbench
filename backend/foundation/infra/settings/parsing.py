"""解析服务设置（Wave1-C doc_parsing 预留）。

PARSING__* 约定与 GATEWAY__* 同构：``inproc``（默认，进程内调用 engine
processing loader）或 ``grpc``（doc_parsing 服务流式解析回传）。
Wave1-C 落地前仅声明契约默认值，无消费方。
"""

import os

# PARSING__MODE=inproc 默认；grpc 为 doc_parsing 独立服务形态
PARSING_MODE = os.getenv("PARSING__MODE", "inproc").strip().lower()
PARSING_GRPC_TARGET = os.getenv("PARSING__GRPC_TARGET", "localhost:50052").strip()
# 单文档解析回传流的整体超时（秒）
PARSING_STREAM_TIMEOUT_SECONDS = float(os.getenv("PARSING__STREAM_TIMEOUT_SECONDS", "300"))
