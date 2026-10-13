"""RAG Workbench 模型网关服务（gRPC 承载，档 B）。

- ``proto/model_gateway.proto``：Chat/Embed/Rerank/Capabilities/Invoke 契约；
- ``gen/``：protoc 生成产物（入仓，见 gen/README 与 scripts/gen_protos.sh）；
- ``service.py``：gRPC servicer——engine providers 转发 + 治理；
- ``governance/``：密钥解析 / 预算台账 / 审计 / 熔断 / 幂等缓存。

GATEWAY__MODE=local（默认）时本包不部署，进程内 gateway 直接 dispatch。
依赖方向：model_gateway → foundation（架构测试强制）。
"""
