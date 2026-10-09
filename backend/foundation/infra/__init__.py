"""进程级基础设施层（原 `foundation/` 根下的零散支撑模块，≈ 迁移前的 `core/` 层）。

与 `foundation/` 其余部分的分工：

- 本层 = **进程级基础设施**：配置装载、数据库、缓存、日志、供应商并发限流、进程引导。
  与业务领域无关，被 API 与各 worker 共同依赖。
- `engine/` `graph_pipeline/` `provider_registry/` `vector_store_registry/` = 领域能力。
- `models/` `schemas/` `services/` `repository/` `utils/` `pipeline_steps.py` = 共享契约与工具。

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
