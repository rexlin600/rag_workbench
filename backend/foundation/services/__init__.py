"""共享服务基座：跨领域复用的服务基础设施。

领域服务已下沉到 ``foundation/domains/*/services/``；本包仅保留被多个领域共同依赖的：

- ``base_service.py``：通用 CRUD 基类（``BaseService`` + ``SoftDeleteMixin``）
- ``worker_lock.py``：进程调度锁（ingest 与 benchmark 各持独立锁键）
"""
