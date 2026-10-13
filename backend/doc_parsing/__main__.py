"""DocParsing gRPC 服务进程入口（档 B；PARSING__MODE=grpc 时部署）。

启动方式：python -m doc_parsing  （默认 :50052，PARSING_GRPC_PORT 可覆盖）
"""

from doc_parsing.service import serve

if __name__ == "__main__":
    serve()
