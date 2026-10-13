"""ModelGateway gRPC 服务进程入口（档 B；GATEWAY__MODE=grpc 时部署）。

启动方式：python -m model_gateway  （默认 :50051，GATEWAY_GRPC_PORT 可覆盖）
"""

from model_gateway.service import serve

if __name__ == "__main__":
    serve()
