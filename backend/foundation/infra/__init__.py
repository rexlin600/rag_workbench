"""进程级基础设施层（原 `foundation/` 根下的零散支撑模块，≈ 迁移前的 `core/` 层）。

与 `foundation/` 其余部分的分工：

- 本层 = **进程级基础设施**：配置装载、数据库、缓存、日志、供应商并发限流、进程引导。
  与业务领域无关，被 API 与各 worker 共同依赖。
- `engine/` = 能力层（含 providers/，原 provider_registry 归入）；
  领域能力见 `domains/`（原 graph_pipeline 归入 domains/graph）。
- `models/` `schemas/` `services/` `repository/` `utils/` = 共享契约与工具。
  其中检索模式契约见 `schemas/retrieval_mode.py`（被 schemas 与 server 共同消费）。

注：RAG 执行链路步骤注册表在 `server/services/pipeline_steps.py`（仅 API 进程消费）；
向量库类型目录在 `server/services/configuration/vector_store_registry/`（同上）。
两者都因「无任何 foundation 消费者」而上移到 server。

子模块：
- `bootstrap.py` 进程引导（sys.path / HF 缓存 / jieba 预热）
- `config.py` 环境变量与运行期常量（由原 `config/config.py` 上提，删除 117 行转出门面）
- `database.py` 异步/同步引擎与会话（原 `database/database.py`）
- `cache.py` Redis 客户端（原 `cache/cache.py`）
- `rate_limit.py` 供应商并发信号量池（原 `rate_limit/provider_concurrency.py`）
- `logger/` 结构化日志与访问日志（3 个模块，保留子包）

注：`utils/` **不属本层** —— 它是跨域共享工具（app_context / identity / tokenizer 等），
语义是「工具」而非「进程基础设施」。
"""
