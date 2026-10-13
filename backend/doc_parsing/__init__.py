"""RAG Workbench 文档解析服务（gRPC 承载，档 B）。

- ``proto/doc_parsing.proto``：Parse（流式分块回传）+ Capabilities（loader 目录）；
- ``gen/``：protoc 生成产物（入仓）；
- ``service.py``：gRPC servicer——engine loader 转发执行；
- ``registry.py``：Capabilities 视图（loader 目录）；
- ``storage.py``：档 B 对象存储（MinIO）客户端；档 A 不启用。

PARSING__MODE=inproc（默认）时本包不部署，进程内直接调 engine loader。
依赖方向：doc_parsing → foundation（架构测试强制）。
"""
