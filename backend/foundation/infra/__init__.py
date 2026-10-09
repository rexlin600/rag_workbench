"""进程级基础设施层（原 `foundation/` 根下的零散支撑模块，≈ 迁移前的 `core/` 层）。

与 `foundation/` 其余部分的分工：

- 本层 = **进程级基础设施**：配置装载、数据库、缓存、日志、供应商并发限流、进程引导。
  与业务领域无关，被 API 与各 worker 共同依赖。
- `engine/` = **能力层**（可插拔算法/后端：loader / chunk / embed / vector / rerank / graph / llm /
  websearch / bm25，以及 `providers/` 厂商目录）。
- `domains/` = **领域层**（有业务语义的 model / schema / service，按 ai_config / pipeline /
  graph / eval / qa 五域组织）。
- `services/` = **跨域服务基座**（`base_service` + `worker_lock`）。
- `utils/` = **跨域工具**（app_context / identity / tokenizer 等）。

检索模式契约在 `domains/qa/schemas/retrieval_mode.py`；RAG 执行链路步骤注册表在
`domains/qa/pipeline_steps.py`；向量库类型目录在 `domains/ai_config/vector_store_registry/`。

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
