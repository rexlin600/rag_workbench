# RAG Workbench 重构详细设计方案

| 属性 | 内容 |
|---|---|
| 版本/状态 | v6.1 · 2026-10-05 · 详细设计评审通过 / 实施基线 |
| 适用代码基线 | 当前工作树（含 `collection_names` 多集合问答改动）；实施前固定提交号并重跑契约快照 |
| 目标 | 保持现有能力与公开问答契约，完成可恢复加工、可替换组件、集群部署和可测的 10W/100W 日问答容量 |
| 决策权 | 架构师与后端工程师共同确认跨进程、数据一致性、索引发布和 Provider 边界；前端/测试复核契约与门禁 |

## 0. 阅读约定与交付边界

本文是**实现规范**。标记为“现状”的行为来自当前代码；标记为“目标”的内容必须在对应 Phase 实现并由验收用例证明。`MUST` 是上线门禁，`SHOULD` 是推荐默认，偏离需记录 ADR。示例 SQL/JSON 中的名字是新接口的规范名字；旧接口在兼容期仍可用。没有写明可变更的字段和状态一律视为不可随意变更。性能数字是待压测的规划场景，并非当前承载能力。

本期覆盖：配置与 Provider、知识库/集合、文档与加工、向量/图索引、无状态问答、评测、现有编排配置、Web、任务运行、迁移、部署和可观测。Agent/MCP、服务端托管聊天会话、任意第三方上传插件、微服务拆分属于独立产品项目。现有 GraphRAG、评测、编排入口必须继续可用；其改造随领域纵切迁移，不允许因不在首批切片而消失。

每个切片完成需要同时提交：迁移脚本、API/OpenAPI 变更、向后兼容层、前端消费、单元/契约/集成测试、故障演练、指标面板、回滚步骤。旧表/旧路由删除只能在对应双读验证与兼容窗口结束后进行。

### 0.1 现状基线

| 主题 | 当前代码证据 | 设计约束 |
|---|---|---|
| 问答 | `rag/routers/chat/document_qa_router.py` 的 `POST /api/v1/document-qa/search` 与 `/stream` 无状态；`schemas/chat/req/document_qa_req.py` 的主集合 `collection_name`、可选最多 10 个 `collection_names`，历史由调用方传；引用已透传 `collection_name` | v1 请求/响应和单/多集合语义必须兼容；不能默认建服务端会话或续传 |
| 加工 | `studio/services/pipeline/pipeline_job_manager.py` 的 load/chunk/embed/store 仍在 API 内 `ThreadPoolExecutor`；graph 可由独立 worker claim | 先迁执行位置，再统一状态与幂等；不能将现有 DB 状态误称阶段恢复 |
| 评测 | `eval_worker/__main__.py` 和 `rag/services/eval/eval_worker_claim.py` 已独立进程，PG `SKIP LOCKED` 领取，过期运行直接失败 | 迁入统一租约/恢复协议，不重写指标算法 |
| 数据 | `sql/schema.sql` 中 `studio_collection_metadata`、`studio_pipeline_artifacts`、`studio_pipeline_jobs` 为旧模型；产物记录本机绝对路径；`core/database/database.py` 启动 `create_all` | 多副本前必须改共享对象存储和一次性 Alembic 迁移 |
| 策略 | `engine/vector/{store,search,collection}/factory.py` 为多份注册/缓存，能力矩阵部分存在；进程内 Provider 信号量 | 保留具体策略，统一注册信息/生命周期和跨副本额度 |
| Web | `web/src/services/axios.ts` 与 `vite.config.ts` 可将 loopback 地址打入 bundle；`documentQAApi.ts` 忽略坏 SSE 帧；任务 UI 一秒轮询 | 同源 API、typed SSE 状态机、快照回查是交付项 |

### 0.2 一手参照

[WeKnora 架构](https://github.com/Tencent/WeKnora/blob/main/website-docs/02-architecture/01-overview.md)与[Worker 池治理](https://github.com/Tencent/WeKnora/blob/main/docs/worker-pool-governance.md)体现解析角色、分阶段池和模型额度独立治理；[LightRAG 存储契约](https://github.com/HKUDS/LightRAG/blob/main/docs/LightRAG-API-Server.md)区分 KV、向量、图与文档状态，且明确默认本地持久化不适合生产。借鉴的是边界与回压机制，**不**把其语言、队列选型或性能结果直接移植。本方案任务数据库语义参考 [PostgreSQL `SKIP LOCKED`](https://www.postgresql.org/docs/current/sql-select.html) 和 [`NOTIFY`](https://www.postgresql.org/docs/current/sql-notify.html) 官方语义；SSE 帧格式参考 [MDN Event Stream](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)。

## 1. 架构、进程与模块边界

```mermaid
flowchart LR
  UI[Web / 调用方] --> GW[同源网关 TLS / 身份 / 准入]
  GW --> API[FastAPI API ×N<br/>无状态问答 + 控制面]
  API --> PG[(PostgreSQL<br/>配置/任务/版本事实源)]
  API --> RD[(Redis<br/>缓存/全局额度)]
  API --> OBJ[(共享对象存储)]
  API --> IDX[(向量/图后端)]
  API --> LLM[模型供应商]
  PG -.->|NOTIFY 唤醒 + 轮询兜底| W[Worker 角色池<br/>parse / ingest / graph / eval]
  W --> PG & OBJ & IDX & LLM
  API -.-> OBS[OTel / 指标 / 日志]
  W -.-> OBS
```

- **部署单元**：`web` 静态资源与反向代理、`api`、同镜像不同 `WORKER_ROLES` 的 `worker`、一次性 `migrate` 作业。角色为 `parse`（CPU/OCR）、`ingest`（切块/Embedding/向量）、`graph`（抽取/索引）、`eval`（评测）、`maintenance`（过期回收/清理）。生产至少两 API 副本；各角色按资源画像单独扩容。本地可单 API + 单多角色 Worker。
- **通信**：API 在 PG 事务中写业务记录和 Job，提交后 `NOTIFY work_jobs`；通知只触发 Worker 再查 PG，丢失时最多 2 秒轮询一次。Worker 与 API 不通过内部 REST 传业务数据；大型输入/输出用对象存储 URI + SHA-256 + size。同步问答仍由 API 执行，不投递 PG Job 队列。前端任务进度读 PG 快照，事件通道仅作提示。
- **状态边界**：PG 是配置、Job、文档、索引激活指针事实源；对象存储保存不可变原件与阶段产物；向量/图是可重建派生索引；Redis 保存可丢缓存和分布式准入租约。任一 API 副本可处理任一问答。API 本地磁盘仅可存临时文件，重启可丢。
- **模块**：`interfaces/http` 仅 DTO/HTTP/SSE；`application/{configuration,knowledge,ingestion,retrieval,chat,graph,evaluation}` 实现用例与 UoW；`domain` 放实体、状态规则与细粒度端口，无 FastAPI/SQLModel/厂商 SDK；`infrastructure/{postgres,redis,object_store,providers,telemetry}` 实现端口；`workers` 仅装配与调用同一 application 用例。依赖方向 `interfaces/workers → application → domain ← infrastructure`，装配层负责注入。旧 `rag/`、`studio/` 路由在兼容期委托新用例，禁止复制业务逻辑。
- **事务**：一个用例一个短 PG 事务；绝不在事务内等待 LLM、解析或向量写入。跨存储没有伪原子事务，靠版本隔离、幂等外部写和发布前验证收敛。配置读取以不可变 connection/binding/Prompt revision ID 快照，Job payload 只含 ID/版本，不含明文密钥或大文件。

### 1.1 逻辑知识库与旧集合映射

新 `kb_collections.id` 是稳定逻辑集合 ID；`(provider_key, vector_db_name, physical_collection_name)` 是旧物理集合定位三元组。迁移时每个旧 `studio_collection_metadata` 活跃行生成一个逻辑集合，写唯一映射；同名不同后端不得合并。旧 v1 问答按 §12.1 resolver 开关运行：`legacy` 走旧路径，`shadow` 返回旧路径结果且只比对新映射，`release` 必须将全部集合解析到已验证的活动 release，缺失即在模型调用前失败。仅 `legacy/shadow` 可标 `legacy_unversioned`，不得宣称版本隔离。新 v2 API 一律传逻辑 ID。未迁移集合的可见性、删除、重名和补建任务按迁移报告逐项处理。

### 1.2 集群不变量

1. 同一逻辑集合同时最多一个可发布 `building` 版本；允许不同集合并行。每个 QA 请求在入口固定各集合活动版本，整个请求不混读同集合两个版本。
2. `work_jobs` 同一时刻最多一个有效 `(owner_id, fence)`；过期 Worker 的心跳、阶段提交、终态提交均被 CAS 拒绝。外部副作用以稳定键 upsert，失败后可安全重做。
3. 任一索引失败不改变活动指针；未发布版本不对 QA 可见。物理向量/图库不承诺跨库事务。
4. 多集合问答去重主集合与附加集合，全部预检调用方权限；实际参与向量检索的集合再预检嵌入模型/维度/距离度量兼容性；图路径只访问主集合。引用必须保留逻辑集合、物理来源、文档版本和 chunk 标识。
5. Redis/通知/遥测不可改变业务结果；全局准入存储不可用时新生成请求 fail closed，已有流可在本地租约到期前完成或按限额策略中断。

## 2. 数据模型与约束

新表由 Alembic 建立，统一 `uuid` 主键（保留旧 eval 整数主键）、`timestamptz` UTC、`created_at/updated_at`。状态文本配 `CHECK`；查询关键字段是物理列，扩展 JSONB 有 `schema_version` 且保存时做 schema 校验。外键默认 `RESTRICT`，删除先 tombstone 后异步 GC。附录 A 是核心约束参考 DDL，迁移脚本必须覆盖下表全部对象。

| 表 | 必需列与语义 | 关键约束 |
|---|---|---|
| `cfg_connections` | 稳定 `id,kind,name,status,active_revision_id` | `UNIQUE(kind,name)`；当前指针只指本连接 revision |
| `cfg_connection_revisions` | 不可变 `id,connection_id,revision,provider_key,endpoint,options_json,secret_ref,secret_version,capabilities_json` | `UNIQUE(connection_id,revision)`；被 Job/release 引用前不得清理 Secret 版本 |
| `cfg_bindings` | 稳定 `id,scope_key,purpose,active,active_revision_id` | `UNIQUE(scope_key,purpose) WHERE active`；scope 为 `global` 或 `kb:<id>` |
| `cfg_binding_revisions` | 不可变 `id,binding_id,revision,connection_revision_id,model_key,parameters_json,prompt_template_id,prompt_version` | `UNIQUE(binding_id,revision)`；引用具体 connection revision |
| `kb_collections` | `id,name,vector_connection_id,graph_connection_id?,embedding_binding_id,dimension,metric,active_release_id?,active_retrieval_config_revision_id,retrieval_config_json,config_revision,content_generation,built_generation,status` | 同名不同旧后端可并存；active pointer 用复合 FK 保证同集合；`content_generation≥built_generation≥0`，dirty 派生为前者大于后者 |
| `kb_retrieval_config_revisions` | 不可变 `id,collection_id,revision,schema_version,config_json,config_sha256` | `(collection_id,revision)` 唯一；release 持有 ID 与 hash，历史正文不可修改 |
| `kb_legacy_collection_map` | `collection_id,provider_key,vector_db_name,physical_name,legacy_row_id,validated_at` | 旧三元组与旧行 ID 分别唯一；未通过校验不激活 legacy release |
| `upload_intents` | `id,collection_id,principal_id,staging_uri,expected_sha256/bytes/mime,expires_at,status,verifier_owner?,verifier_fence,verifier_lease_until?,document_id?,document_version_id?,job_id?` | staging URI 唯一；同 intent 完成事务行锁防并发；状态 `pending/verifying/completed/expired/failed`，verifier owner/fence/lease 用于事务外校验恢复 |
| `kb_documents` | `id,collection_id,source_kind,source_key?,title,latest_version_id?,status,deleted_at?` | `(collection_id,source_kind,source_key)` 非空源键唯一；同内容可为不同文档 |
| `kb_document_versions` | `id,document_id,version_no,source_artifact_id,sha256,mime,bytes,parser_config_revision_id,status` | `(document_id,version_no)` 唯一；原件字段不可变、artifact committed 且 checksum 匹配 |
| `work_jobs` | `id,kind,subject_kind,subject_ref TEXT,payload_version/payload_json/payload_sha256,status,priority,idempotency_scope/key,attempt/max_attempts,available_at,owner_id,fence,lease_until,heartbeat_at,cancel_requested_at,checkpoint_json,result_json,error_code/message,version` | `UNIQUE(kind,scope,key)`、queued/running 局部索引；`subject_ref` 依 kind 校验：doc/collection UUID 字符串、eval 旧整数十进制 |
| `work_stages` | `(job_id,stage_key)` 当前检查点、stage_seq/status/attempt/fence/input_sha/config_revision/output_kind/output_artifact_id/output_sha/result_json` | `output_kind=artifact/state/none`；artifact 成功需 artifact FK+hash；结果 stage 可无文件 |
| `work_stage_attempts` | 每次执行 `job_id,stage_key,attempt,owner,fence,start/end,error` | 历史只追加，不取代当前检查点 |
| `artifact_blobs` | `id,object_uri,object_connection_revision_id,sha256,bytes,media_type,kind,status,retention_until` | URI 唯一；committed 内容不可变 |
| `kb_index_builds` | `id,collection_id,kind,physical_namespace,owner_job_id,owner_fence,based_on_vector_build_id?,source_revision,source_doc_set_sha256,config_sha256,vector_connection_revision_id,graph_connection_revision_id?,embedding_binding_revision_id,embedding_signature,dimension,item_count,verify_json,status` | 物理 namespace 唯一；同集合同 kind 至多一个 building/verifying；租约重领必须创建新 build/namespace |
| `kb_index_documents` | `(vector_build_id,document_version_id)` 冻结目标文档版本集合 | 同 build 同 document 不得出现两个版本；可据成员与 hash 重算 doc-set digest |
| `kb_index_build_dependencies` | `child_build_id,source_build_id,status(pinned/released),created_at,released_at?` | clone/copy 前持久 pin ready 源 build；GC 把 pinned 源 build 当根 |
| `kb_index_chunks` | `(vector_build_id,chunk_key),document_version_id,ordinal,parent_chunk_key?,content_sha256,content_text,metadata_json,source` | `(vector_build_id,document_version_id)` 必须在成员表；向量 ID=build+chunk_key |
| `kb_index_releases` | 不可变 manifest `id,collection_id,generation,vector_build_id,graph_build_id?,graph_policy/status,vector_connection_revision_id,graph_connection_revision_id?,embedding_binding_revision_id/signature,dimension,source_doc_set_sha256,retrieval_config_revision_id,retrieval_config_sha256,graph_schema_revision?,graph_prompt_revision?,manifest_schema_version,manifest_json,manifest_sha256,status,parent_release_id?` | 仅完整校验后创建 `ready`，后仅可变 `ready↔retired`；活动性只由集合指针决定；parent 同集合 |

现有 `eval_sets/eval_set_items/eval_runs/eval_run_items`、`graph_schema_type`、编排配置表原地扩展，不平行复制实体。创建 eval run 的**同一事务**将题目/ground_truth 快照写入 run items（或不可变 dataset-version items），保存 `item_key` 唯一键、各集合 release、模型/Prompt/Judge revision 与预算；Worker 只读冻结快照。`eval_runs.id` 当前是整数，`work_jobs.subject_ref` 存其十进制字符串并在用例验证；run 重试创建新 run 和新 Job，记录 `replay_of_run_id`，原 run/item/结果保持不可变。run 与 Job 的终态在同一 PG 事务提交。旧 `rag_chat_sessions/rag_messages` 若存在只归档，不成为无状态问答依赖。

### 2.1 不可变性与状态规则

- `cfg_*_revisions` 和发布后的 Prompt 版本只追加；PATCH 创建 revision 并 CAS 切 active pointer。同步 QA 持有内存快照，异步 Job 持久引用 revision ID；旧密钥版本保留到所有 Job、release、评测引用释放，提前吊销须使受影响任务显式失败并阻止重试误用新密钥。
- `kb_document_versions` 的原件字段发布后不可变；人工编辑创建新文档版本和新 build。`kb_documents` 删除先 `deleting`，构建目标集排除它，旧 release 按保留窗口继续可读；不能只在在线向量库原地删除。
- `kb_index_releases.active` 是由 `kb_collections.active_release_id` 派生的视图，不存第二份可独立写的布尔值。release 的 manifest JSON 用 RFC 8785 等确定性规范化规则计算 SHA-256，schema_version 固定；任何业务字段在 ready 后禁止 UPDATE。pointer 和 ready/retired 状态在同一事务 CAS 更新。
- 规范错误码 `VALIDATION/UNAUTHORIZED/FORBIDDEN/UNSUPPORTED_CAPABILITY/PROVIDER_RATE_LIMIT/PROVIDER_TIMEOUT/STORAGE_TRANSIENT/CHECKSUM_MISMATCH/CANCELLED/INTERNAL`；响应不含密钥、内部 URI 或堆栈。

## 3. 离线任务系统与进程通信详设

### 3.1 两级加工与 Job 状态机

单文档 `document.process.v1` 只产生可复用原件/IR/chunk/embedding artifacts，**不发布集合索引**。文档版本 ready、删除或编辑生效时，在同一 PG 事务递增集合的 `content_generation`。`collection.build.v1` 在集合级冻结目标文档版本集合，独占该集合一次构建，写完整新 vector namespace 并校验；`graph.build.v1` 依该 vector build/成员集写隔离图；`index.publish.v1` 组装 ready release 并激活。`eval.run.v1` 和 `maintenance.gc.v1` 复用同一 Job 基座。文档处理可并行；集合构建串行。构建进行时新完成的文档递增集合 `content_generation`，不进入已冻结目标集；当前构建记录冻结时 `source_revision`，发布事务若 `content_generation>source_revision` 则排下一 build，保证不因最后写入者覆盖而丢文档。

兼容期旧 `/load`、`/chunk`、`/embed`、`/store` 分别接受各自参数并创建 `compat.load.v1/compat.chunk.v1/compat.embed.v1/compat.store.v1` Job，由同一 PG Worker 执行旧阶段用例；它们不自动合并为 `document.process.v1`。`compat.embed` 保留从 `loaded` 直接启动的旧语义。每个旧阶段返回独立 Job ID，读取前阶段已提交的 artifact；`compat.store` 在目标集合登记/更新文档版本后递增 `content_generation`，进入同一 `collection.build.v1` 发布链。新 v2 上传使用整链 `document.process.v1`。两类入口共享最终文档/索引模型，但按 artifact/document ID 和幂等键隔离执行，不能对同一阶段双派发。

`work_jobs.status` 为 `queued → running → succeeded | failed | cancelled`；运行租约到期可回 `queued` 或超过尝试上限 `failed`。终态不可自动复活；人工 replay 创建新 Job 并记录 `replay_of_job_id`。`cancel_requested_at` 为协作停止标志：queued 可直接 cancelled；running 在阶段安全点取消，禁止任何后续 release 激活。`subject_kind/subject_ref` 在用例中按类型解析，评测旧整数 ID 用十进制字符串。所有 Job payload 有 `payload_version`，只含 ID、对象 URI、配置 **revision ID** 和 hash，不含密钥或文件正文；未知版本永久失败并告警。

| kind/角色 | 阶段与依赖 | 终态后动作 |
|---|---|---|
| `document.process.v1` / parse+ingest | `validate → parse → normalize → chunk → embed_artifact`；阶段产物不可变 | 标文档版本 ready、集合 `content_generation+1`，尝试调度 collection build |
| `compat.load/chunk/embed/store.v1` / parse+ingest | 各旧 POST 的独立参数/前置 artifact/独立 Job；`embed` 可从 loaded 直接进入 | 旧响应投影；store 完成后登记文档版本并触发 collection build |
| `collection.build.v1` / ingest | `freeze_members → acquire_build → populate_vector → verify_vector`；同集合一构建锁 | vector ready 后按 graph policy 创建 graph Job 或 vector-only publish Job |
| `graph.build.v1` / graph | `extract_artifact → populate_graph → verify_graph`，锁定 vector build 与成员 hash | required 等图 ready 才 publish；optional 若 vector-only 已发布，新建含图 release/publish Job |
| `index.publish.v1` / maintenance | `verify_manifest → CAS_activate`；取消/租约检查必须在同事务 | 创建 ready 不可变 release、切 active pointer、旧版 retired |
| `eval.run.v1` / eval | `verify_frozen_items → execute_items → aggregate` | run 与 Job 终态同事务更新，结果不可重复写 |
| `maintenance.gc.v1` / maintenance | `scan → mark → delete → confirm` | 删除游标与失败可重试 |

提交在**同一 PG 事务**写业务状态与 Job；`idempotency_scope` 为认证 principal 或 `internal`，无稳定 caller 的 v1 请求每次生成 UUID，仅内部重试幂等。`Idempotency-Key` + canonical payload hash 相同返原 Job，不同返回 409；Job/键至少保留 30 天。Worker `LISTEN work_jobs` 收到通知后重新查表；丢通知靠 2s 轮询，验收上界设 `poll_interval + P99 调度抖动 ≤5s`。NOTIFY 在提交后送达，只是唤醒，不是事实或 payload 载体。

默认租约 90s、心跳 20s、reaper 30s；按 `lease TTL > 3×heartbeat + P99 抖动` 实测校准。阶段 deadline 独立（初值 parse 20min、Embedding 单批 2min、vector/graph 单批 5min），总 Job 尝试上限默认 3；Provider Gateway 内部最多 2 次额外调用、指数退避基数 0.5s/上限 5s，受阶段总 deadline 限制。`job.attempt` 是**领取次数**，`provider_retry_count` 单独记录。Job 失败退避 `min(300s,2s×2^(attempt-1))×[0.8,1.2]`；429 优先遵守 `Retry-After`，但不越 deadline。可重试：短暂网络/429/5xx/临时存储；永久失败：认证、格式、维度、配置与不可修复 checksum。

### 3.2 领取、续租、阶段提交与回收

原子领取使用 PG `clock_timestamp()`，参数 `:allowed_kinds` 绑定 `text[]`、`:lease_interval` 绑定 `interval`，短事务提交后才执行外部调用：

```sql
WITH candidate AS (
  SELECT id FROM work_jobs
  WHERE status='queued' AND available_at<=clock_timestamp()
    AND attempt<max_attempts AND cancel_requested_at IS NULL
    AND kind=ANY(:allowed_kinds)
  ORDER BY priority DESC,available_at,created_at,id
  FOR UPDATE SKIP LOCKED LIMIT 1
)
UPDATE work_jobs AS j
SET status='running',owner_id=:worker_id,attempt=j.attempt+1,
    fence=j.fence+1,heartbeat_at=clock_timestamp(),
    lease_until=clock_timestamp()+:lease_interval,
    updated_at=clock_timestamp(),version=j.version+1
FROM candidate WHERE j.id=candidate.id RETURNING j.*;
```

心跳 `UPDATE ... WHERE id/owner_id/fence/status='running'/lease_until>clock_timestamp()` CAS，影响 0 行立即停新调用；Job 取消请求保持不被心跳覆盖。**阶段提交事务顺序**：① `SELECT work_jobs WHERE id=:id FOR UPDATE`；② 检查 owner/fence/租约/未取消以及 input hash/config revision；③ 登记 committed artifact、`work_stages` 的 output_kind/result、Job checkpoint 与可选后续子 Job；④ Job version+1，事务内 `pg_notify('work_jobs', job_id)`；⑤ COMMIT 后才对外宣称阶段成功。任何检查失败 ROLLBACK，旧 Worker 不可提交或发布。`output_kind=artifact` 要求 artifact FK+SHA；`state/none` 阶段不要求文件 checksum。仅 validate/parse/normalize/chunk/embed_artifact 等不可变 artifact 阶段在 input hash+revision+对象 HEAD 匹配时可跨 Job attempt 复用。`acquire_build/populate_vector/verify_vector/populate_graph/verify_graph/CAS_activate` 等带外部索引副作用的阶段按 `(job_id,stage_key,attempt)` 保留历史；重领时把旧 attempt 的当前 `work_stages` 状态标 abandoned（或 failed），新 attempt 覆盖其当前检查点并以新 build ID/namespace 执行，不可将旧成功 build 阶段跳过。旧 attempt 历史只追加 `work_stage_attempts`。不同输入创建新 Job/新阶段结果。

Reaper `FOR UPDATE SKIP LOCKED` 锁过期 running Job，先标记其**未完成的 index build** 为 failed/abandoned，若 cancel_requested 则 cancelled；否则 `attempt<max_attempts` 则清 owner/lease、设置退避并 queued；超限 failed。旧 Worker 发出的外部向量/图写无法被 PG fence 撤销：重领后的索引阶段必须创建**新 build ID 和新物理 namespace**，旧 build/namespace 永不进入候选 release；可复用的是已 committed 的原件/IR/Embedding/Graph 抽取 artifact，而不是旧未完成的物理 build。迟到写只会命中旧 namespace，隔离窗口后 GC。若某适配器提供经过契约测试的外部条件写/fencing，可单独 ADR 优化，默认不依赖它。

取消/完成竞态：终态 CAS 只有当前 owner/fence、有效租约、`cancel_requested_at IS NULL` 才能 succeeded；取消请求先于终态提交则成功路径受阻，成功先于取消则 cancel 返回已完成快照。`POST /jobs/{id}/cancel` 对 queued/running 返回 202，对任一终态返回 200 同形快照；replay 只对 failed/cancelled，其他 409。外部 LLM 可能已经计费，不能承诺 exactly-once 费用。`failed` 记录稳定错误码/最后阶段，人工 replay 使用新 key 且保留原记录。

### 3.3 对象/副作用事务界限

Worker 先写 `staging/<job>/<stage>/<attempt>` 对象，校验 size/SHA 后复制为内容寻址键；在阶段提交事务中登记 `artifact_blobs` 和 checkpoint。PG 失败留下孤立对象，由 GC 按 retention 扫描；对象 HEAD 失败不能标成功。向量/图写在独立 build namespace，batch ID 从 `build_id+chunk_key` 派生，upsert/校验数目和来源；即便迟到写在旧 namespace，当前 release 不受影响。发布前在 PG 事务外确认当前 build owner Job/fence 已完成、写者 drain、对象 HEAD/样本检索/向量数量校验通过，持久化带 build ID/hash/时间/签名的不可变 verify 结果并将 namespace seal 为只读；最终发布短事务只读取 verify 结果和 DB 状态，不调用外部服务。高峰 QA 不入 Job 队列。

旧 `/api/v1/pipeline-jobs/*` 继续映射新 Job 的 `queued/running/done/error`，类型切换期间同一任务只允许**一个**执行引擎；旧 API 线程池和新 Worker 不可双派发。现有 eval worker stale 直接失败的行为按新租约协议迁移，但评测指标算法仍复用原用例。

## 4. 文档加工、集合构建与索引发布

### 4.1 上传与文档版本

生产上传先 `POST /api/v2/collections/{id}/documents/upload-intents`：服务端预分配 `upload_id/document_id/document_version_id` 与随机 staging key，`upload_intents` 记录 collection、principal、期望 SHA/大小/MIME、15 分钟过期、pending，返回限定方法/key/大小的预签名 URL。客户端直传；`complete` 先用短事务 `SELECT upload_intents ... FOR UPDATE` 抢占 `pending→verifying`，登记 `verifier_owner/fence/lease_until`，提交后在事务外 HEAD、流式读取校验实际 SHA、大小、格式白名单、压缩炸弹/恶意文件并复制到不可变 `documents/<collection>/<document>/<version>/<sha>` 键；最后在短事务内锁 intent 并核对 verifier fence/租约，登记 committed `artifact_blobs`、文档版本和 `document.process.v1` Job，将 intent 置 completed 并记结果 IDs。verifying 中的重复 complete 先比对声明 SHA/大小与 intent 期望，相同返回 202 与同一 upload_id、不同 409；验证租约过期可由新 verifier 接管，旧 verifier 无权提交。对象写与 PG 非原子，事务失败留下孤立对象供 GC；并发 complete 同 hash/size 读已完成结果，不同内容 409，过期 410。默认单文件上限 200 MiB，可配置；超限 413。旧 `/pipeline-jobs/load` 小文件代理上传在兼容期创建相同 intent 并调用同一完成用例；上传耗时不计“入口接纳 200ms”。

`DocumentBlock` IR 为 `block_id,document_version_id,ordinal,kind(text/table/image/heading),text_or_object_uri,page,bbox?,language?,provenance_json,parser_id/version`。IR 用带 schema_version 的 UTF-8 JSONL/Parquet 对象保存，表格/图片原件及文本化产物均有 provenance；解析/切块策略变更生成新文档或加工版本，绝不覆写旧 artifact。Chunk key 由 `document_version_id+chunker_revision+位置路径+内容 SHA` 确定，编辑生成新版本。Embedding batch 受模型 token/批量额度限制，结果按 `embedding_signature+content SHA` 缓存为不可变 artifact，失败批次只重做该批；维度/空向量/模型签名必须校验。

### 4.2 冻结成员、完整新 build 与并发入库

`collection.build.v1` 领取后锁集合、记录当前 `content_generation` 为 build `source_revision`，并读取所有非 deleting 文档的**最新 ready 版本**（若 latest pending 则保留上一 ready 版本），写 `kb_index_documents` 成员行；排序成员 ID+原件 SHA 得 `source_doc_set_sha256`。此时之后完成的 document.process 递增 `content_generation`，等待下一 build，不修改本次成员集。一个集合同时最多一个 vector build 的 building/verifying；完成后若 `content_generation>source_revision`，在发布事务中排新 Job；以 `(collection_id,source_revision)` 唯一幂等键及 queued/open 唯一约束去重，避免多上传相互覆盖。删除、人工编辑也只改变下一目标成员集，不原地删除活动向量。

完整新 namespace 的填充按顺序：① 适配器支持经过契约测试的 snapshot clone/copy 时先在 PG 登记 `kb_index_build_dependencies` pin，再从旧 ready build 复制未变向量；② 否则从已持久化的 Embedding artifact 读未变 chunk 的向量批量 upsert（无需再次调用模型）；③ 缺失/变化 chunk 才重新嵌入；④ 删除文档不进入目标集。clone/copy 适配器必须把旧向量主键和 provenance 重映射到新 build ID/namespace，并经 IDs 集合校验；不能直接复用旧主键。每个向量 ID 为新 `build_id+chunk_key`，按批写新 namespace。该算法在不支持 clone 的后端仍需 O(目标集合向量数) 的写入，按批次/发布周期合并变更并记录成本；不能假称任意后端都有常数成本增量发布。若其成本无法满足数据规模，再通过 ADR 引入 overlay/compaction，必须同时证明检索去重和回滚正确性。

`verify_vector` 比对冻结成员→chunk 行→向量 count 与 ID 集合，逐条校验维度、Embedding 签名、文档版本与来源，抽样查询回捞。迟到旧 Worker 写只落到 abandoned build namespace；新 owner 使用新 build ID。若发布时 active pointer 与 build 冻结时的 expected pointer 不同（如人工回滚/其他发布），本 build 不覆盖在线状态，返回 409，按最新活动版本重新计划/rebase 构建。新文档积压进入下一轮，不合并到已冻结目标集。

### 4.3 Graph policy 与不可变 release

`kb_index_releases` 只在 vector build ready 且 manifest 完整时创建**ready** 记录，不持久化“building release”；building/verifying/failed 属于 `kb_index_builds` 和 Job。manifest JSON 固定 `schema_version,source_doc_set_sha256,document_version_ids/chunk_set_sha256,vector_build_id,graph_build_id?,vector_connection_revision_id,graph_connection_revision_id?,embedding_binding_revision_id,embedding_signature,dimension,retrieval_config_revision_id,retrieval_config_sha256,graph_schema_revision?,graph_prompt_revision?,graph_policy,graph_status`，用规范化 JSON 算 SHA-256。成员表和 manifest 可重算；ready 后业务字段不可改。物理 namespace `<collection_id>__<build_id>`，legacy build 只有维度、Embedding 签名、来源/样本检索校验通过才能 ready。

| policy | vector ready 后动作 | 图完成后的动作 | 可发布条件 |
|---|---|---|---|
| `disabled` | 直接创建 vector-only ready release + publish Job | 不创建图 Job | vector ready |
| `optional` | 先建 `graph_status=unavailable` 的 vector-only release + publish Job，同时起 graph Job | graph ready 时创建**新 manifest**（可复用 vector build）并 CAS 切 pointer | 任一 manifest 自身校验通过；图缺失需有标识降级 |
| `required` | 起 graph Job，等待 | graph ready 后才建含图 ready release + publish Job | 图 build ready、同 vector build/成员 hash/ontology/Prompt revision |

Graph build 的每次执行也有独立 namespace 与 owner fence；旧活图或配置中的自由 `graph_id/default` 不能被拼入新 manifest。发布 Job 在一个 PG 事务中先 `SELECT work_jobs ... FOR UPDATE` 校验当前 fence/租约/未取消，再锁 `kb_collections`，核对 candidate ready、所有 build sealed/ready 且 owner Job 成功、成员/hash/维度/graph policy、事务外生成的不可变 verify 结果仍与 manifest/hash/namespace 匹配且在有效时间窗内，最后 `UPDATE kb_collections SET active_release_id=:candidate,built_generation=:source_revision WHERE id=:id AND active_release_id IS NOT DISTINCT FROM :expected AND built_generation<=:source_revision`；0 行 409 且保持旧活动版本，成功则更新旧/新 release 保留状态、提交 Job 终态；若 `content_generation>source_revision`，同事务以集合+代次幂等键排下一 collection build。人工 activate/rollback 不带 Job fence，但须权限、ready/完整性校验和相同 pointer CAS。release 活动性只由 pointer 表示；旧 ready 变 retired，回滚时 retired 可变 ready。

旧 release 保留至少 7 天且超过最长 QA 流时长+安全余量（配置取较大值），GC 前重查 active pointer、子 manifest/复用 build 引用、queued/running build 的源 build pin、未结束评测冻结的 release、未完成 QA 安全窗口与对象引用。一个 vector build 可被多个 manifest 复用，不能只看 release 年龄。没有跨 PG/向量/图库分布式事务；失败的 build 未发布、物理残留由 GC 补偿。QA 入口一次性解析多集合各自的 active release、vector/graph connection revision 与 Embedding binding revision 快照，全程只读对应 build，不为每个高流量请求写 PG 引用行。

## 5. Provider、策略模式和配置

端口分别为 `LLM.generate/stream`、`Embedding.embed_documents/embed_query`、`Rerank.rerank`、`Parser.parse`、`VectorIndex.upsert/delete/verify`、`VectorSearch.search/fetch`、`GraphStore.write/search`、`ObjectStore.put/get/head/delete`、`WebSearch.search`。每端口有异步调用、`deadline`、`CancellationToken`、trace context 和标准异常类型；重型同步 SDK 在受控线程/进程池调用，不阻塞 API event loop。应用用例不导入厂商实现。已有 Factory/Strategy 的具体类保留，先合并重复的向量 store/search/collection 注册信息和实例缓存，读写端口仍独立。

`ProviderDescriptor` 包含 `provider_key, implementation_version, supported_capabilities, config_schema, model_schema, limits, health_probe`。能力位至少覆盖 `stream/cancel/batch`, `dimension`, `hybrid/sparse`, `filter`, `namespace`, `upsert`, `delete`, `fetch_by_id`, `score_direction`。配置保存时校验 schema/地址/密钥引用；运行时对**请求所需**能力再校验，不支持时返回 `UNSUPPORTED_CAPABILITY`，只有显式允许的 fallback 才可降级，且响应 trace 记录。Registry 用白名单 `(capability,provider_key,implementation_version)` 解析；新增 OpenAI-compatible 模型连接可只改配置，新增协议实现必须加适配器与契约测试，不能承诺所有全新厂商“零代码”。

实例缓存键为不可变 `cfg_connection_revisions.id` + process；检索从 release manifest 指定 vector/graph connection revision 和不可变 retrieval-config revision，产物读取从 `artifact_blobs.object_connection_revision_id` 指定对象存储 revision，不追随稳定连接的 active pointer，热更新新建实例并在旧引用释放后 `close()`；连接池大小、超时和最大并发可配置。密钥保存 Secret Manager/KMS 引用与版本，开发环境本地加密密钥只作受控 fallback；日志/Job/Trace 绝不输出明文。连接测试走同一 Gateway（DNS/IP SSRF 校验、重定向复检、最小真实调用、超时、标准错误），保存最近一次状态和时间。限额由入口全局准入 + Provider 层本进程保护共同完成，进程内 semaphore 不能被当成跨副本配额。重试只在 Gateway 一层按错误类型、总 deadline 和重试预算实施，避免 HTTP/用例/SDK 各层叠加。

| 配置变化 | 执行规则 |
|---|---|
| LLM/Prompt/Rerank 参数 | 创建不可变 connection/binding/Prompt revision 并切活动指针；新请求读取新快照，运行中的请求/Job 保持旧 revision ID |
| Embedding 模型/维度/归一化 | 新 build/release；旧向量只供旧 release 请求读取，禁止就地修改 |
| Vector/Graph/Object 后端 | 先迁移或由原件重建并验证新 build，人工/自动发布后切指针；不支持热切库 |
| Provider 不可用 | 入口可拒绝或使用显式配置且完成多模型额度预留的降级链；不能把空检索/空图当成完整成功 |

## 6. 无状态问答、检索、SSE 与多集合

### 6.1 请求解析与版本快照

v1 `POST /api/v1/document-qa/search|stream` **保持**当前 `DocumentQARequest` 及响应，包括 `collection_name` 主集合、最多 10 个 `collection_names` 附加集合（去重前最多 11 个总集合）、调用方历史/记忆、检索覆盖、引用与 debug 选项。解析器去重附加集合并保留请求顺序；主集合始终排第一。全部请求集合先做权限检查；v1 图单路模式不实际检索附加集合，这些集合只记录跳过原因，不强制检查其 release/维度。其他模式在 `release` 开关下将每个参与检索的三元组解析到 logical collection 和 active release；所有参与向量融合的集合必须同向量数据库、Embedding 签名（模型、版本、维度、归一化）和距离度量兼容。任何**参与检索**的集合无活动 release、映射歧义、维度不兼容或无权限，**整问在模型调用前失败**。图检索只作用于主集合；允许向量路的模式下额外集合按集合归一后参与加权 RRF。引用带 `collection_id, collection_name, document_id, document_version_id, chunk_key, release_id, score, excerpt`，保持旧 `reference_id/document_id/collection_name/score/excerpt` 字段。新增 `meta` 为 v1 响应 DTO 的可选字段，需显式加入 `DocumentQAResponseData`。

新 v2 `POST /api/v2/qa/search|stream` 以 `primary_collection_id`、`additional_collection_ids[]`（总数 ≤10）、`question`、`conversation_history`、`memory_context`、`response_instructions`、`retrieval_mode`、`include_references`、`trace_level`、`request_id`、`allow_partial_collections=false` 为主，不让调用方指定厂商物理连接或任意分区；缺省模型/Prompt/Embedding 从已发布绑定读取。`release` 模式的 v1 兼容映射调用同一 `AnswerUseCase`，并记录 `legacy_request=true`，以 OpenAPI/真实 SSE 快照验收；`legacy/shadow` 迁移期保留旧执行器。

问答入口处理顺序固定：① 验证请求大小/字段/调用方可访问集合与 debug 权限；② 按请求模式预判图可用性/显式 fallback，在一次短 PG 查询中读取所有实际参与检索的 active release 与不可变配置 revision，形成包含实际模型/凭据/集合的 `RetrievalSnapshot`；③ 以该快照的模型和集合键原子获取跨副本准入租约（估算 RPM/TPM 和在途流）；④ 执行问答；⑤ 完成/错误/断连均释放租约与 DB/SDK 资源。`retrieval_overrides` 只允许已列入 schema 的数值和模式覆盖，服务端再次夹限；`filter_expression/search_params/output_fields/partition_names` 只能由服务端白名单语法/字段映射编译，禁止任意厂商原生表达式穿透。`include_chunk_content` 与 `trace_level=debug` 需更高权限，生产默认关；历史和 memory 不是引用证据。

### 6.2 执行链与失败语义

默认执行链：`query normalize/plan → route → dense || sparse || graph (按模式) → weighted RRF → rerank → context budget → generate → citation projection`。模式路由固定为 `vector=dense`、`hybrid=dense+sparse`、`local=graph_local`、`global=graph_global`、`graph=graph_local+graph_global`、`mix=dense+sparse+graph_local+graph_global`；图路径只主集合。v1 图单路模式的附加集合按现状不参与检索，目标响应可选 `meta.skipped_collections` 标 `MODE_HAS_NO_VECTOR_ROUTE`；v2 按**请求原始模式**先检查：图单路模式带附加集合立即 422，不先计算图降级；只有合法的主集合图请求再检查图可用性与 fallback。`mix` 的附加集合只走 dense+sparse。缺图或 optional graph unavailable 仅按显式策略回落 `hybrid`；v1 若由图单路回落，此时必须**先**补做附加集合 release/兼容性与额度预检，再让附加集合参与 dense+sparse，预检失败在流头发出前返回错误；在 `data.meta.degradations[]`（trace 开启时亦进入 trace）记 `reason/collection/release/from/to`。`query_decompose`、规则路由等当前功能维持配置开关和回归基线，未落地的 topology-only 节点（如 `session_summary`）不写作运行时能力。

检索的 timeout/budget 按阶段共享总 deadline；Provider Gateway 负责重试，聚合层不再次放大请求。某一并行路故障：v1 兼容现有行为，主集合失败使整问失败；副集合运行时异常可跳过，但目标响应新增可选 `data.meta.skipped_collections[]`，即使 `trace_level=none` 也写入集合、release、错误类别且指标计降级，不能悄悄减少召回。v2 默认 strict，任一集合运行时失败返回 `RETRIEVAL_UNAVAILABLE`；调用方可显式选择 `allow_partial_collections=true` 才采用同样的跳过规则。请求前权限/维度/active release 预检失败始终整体失败，不走 fail-open。其他并行路若仍有足量经校验的来源可按已发布策略降级并标识；无证据或 required 路失败不产生伪引用。Rerank 超时可使用融合顺序，必须记录 `rerank_skipped`；模型生成失败不可把部分 token 作为成功。引用只从实际注入上下文映射，额外来源字段不能被生成文本伪造。

### 6.3 SSE wire contract

v1 和 v2 流均为 `POST` + `text/event-stream; charset=utf-8`，采用 `fetch`，每帧 `data: <JSON>\n\n`；不使用浏览器 `EventSource`，无 `id:`、无 `Last-Event-ID` 续传。当前合法 `type` 为 `progress`, `search_result`, `reasoning_chunk`, `answer_chunk`, `done`, `error`；历史后台路径可能发送 `cancelled`，公开无状态问答不承诺该事件；可增加 `heartbeat` 或 SSE 注释帧，客户端应忽略。`search_result` 在未请求引用/trace 时可省略；`done.data` 包含完整 `answer, usage, latency_ms`，按需含 `references, trace`；v2 的 `data.meta.request_id` 必填、`data.meta.trace_id` 可为 null，v1 的 `data.meta` 为可选 additive 扩展，若发生降级则总有 `meta.degradations/skipped_collections`。连接可写且服务端正常获得控制权时流**恰有一个** `done` 或 `error` 终态；断网或进程硬故障允许无终态；生成中途 HTTP 头已发，错误只能以 `error` 帧表示，不能再改状态码。EOF 无终态是 `interrupted`，不算成功。用户断开/Abort 后取消本次调用，释放 Provider/DB/Redis 准入租约；断线重试是新的问答，不自动拼接部分输出。网关禁 SSE buffering，传输心跳约 15s，读超时高于最长生成时长；总生成 deadline/最大 token 由准入策略约束；`MAX_QA_STREAM_SECONDS` 默认 180 秒，网关 read timeout 至少 195 秒，超时以可写 `error` 终态关闭。

```json
{"type":"done","data":{"answer":"...","references":[{"reference_id":"...","collection_name":"docs","document_id":"...","release_id":"...","chunk_key":"...","excerpt":"..."}],"usage":{"input_tokens":1200,"output_tokens":320,"total_tokens":1520},"latency_ms":7230,"meta":{"request_id":"...","trace_id":"...","degradations":[],"skipped_collections":[]},"trace":{"trace_id":"..."}}}
```

FastAPI 路由在创建 `StreamingResponse` **之前**完成参数、授权、活动版本、准入与可预见能力检查，确保这些错误返回 HTTP 4xx/5xx；429/503 带 `Retry-After`。v1/v2 流内 `error` 帧保持**顶层** `error` 字符串（当前 `StreamChunk.error`），扩展字段固定放在 `data.meta.{request_id,trace_id,error_code}`；v2 的 request_id/error_code 必填且 trace_id 可为 null，v1 的 data.meta 可选；不暴露内部堆栈或密钥。v2 请求 ID 在响应头和最终事件中传播；trace ID 未采样时以 null 表示，v1 最终事件 ID 为可选扩展，异常情况前端可据此报障。前端/压测的成功判据是 `done` 终态，**不是** HTTP 200；客户端主动取消单独计数，不混入服务端失败率。

## 7. GraphRAG、评测与现有编排

### 7.1 图谱

Graph build 必须从固定 vector build 的 `kb_index_chunks` 读取，实体/关系写入 `graph_namespace=<collection_id>__<graph_build_id>`，每项带 `document_version_id/chunk_key/source_sha/ontology_revision/extractor_prompt_revision`。抽取、增量合并、图检索向量行按稳定实体/关系 ID upsert；纠偏编辑产生新 graph build/release，不在活动 namespace 原地修改而破坏回滚。当前 Neo4j 按 `collection_name` 直接写活图且图产物落本地 JSONL；`graph_retrieve.resolve_graph_id` 还可能按配置 `graph_id` 或 `default` 回退。迁移时先提供 namespace 隔离和对象存储产物，生产 QA 的图作用域必须由 `RetrievalSnapshot.graph_build_id` 解析，禁用自由 `graph_id/default` 回退；旧值仅经显式映射校验后作兼容别名，再允许多副本 Worker 并发。

`graph_policy=required` 的发布需图 build ready 且与 vector build 同源；`optional` 可 vector-only 发布并固定 `graph_status=unavailable`，运行时明确降级；`disabled` 不触发图任务。图后续完成创建新不可变 release，再 CAS 激活。Graph Schema 仍按逻辑集合管理，ontology revision 入 manifest；图浏览/纠偏 API 在兼容期通过 active release 读取，不能跨版本合并节点。

### 7.2 评测

创建 eval run 的同一 PG 事务复制题目、ground truth、题集版本与 item key 到不可变 run items，并冻结 QA config revision、Prompt/Judge 参数、每集合 release ID、模型与 Embedding 签名、检索模式和预算；拒绝在无活动 release 下启动。Worker 使用与在线问答相同的 `AnswerUseCase`，但隔离并发/Token 配额，`force_rag`/`eval_mode` 选择必须入快照。每题 `(run_id,item_key)` 唯一，得分和输出提交后不重复写；失败题按错误分类和预算重试，run 终态由完成/失败/取消计数明确计算。外部模型调用无法保证 exactly-once 计费；SIGKILL 后可能重复计费，应记录请求 ID 和预计成本，不宣称零重复费用。Golden Set 以冻结语料/模型/Judge/Prompt 版本比较，评测任务不得挤占线上问答准入额度。

### 7.3 问答编排

现有 `rag_qa_config_defaults`/前端编排页继续保存与发布检索配置，迁移时给配置加 revision、schema_version、draft/published、config_hash；运行入口只读 published 快照。静态校验包括节点类型、拓扑无环、能力依赖、参数范围、缺失 Provider、图模式可用性；dry-run 对冻结 collection release 执行且有成本上限。LangGraph 可以作为复杂分支实现，但简单固定链保持普通异步函数；旧配置到新 schema 的转换需 round-trip 测试，不允许 UI 保存后改变默认检索语义。`topology_only` 节点只供展示，不在发布后执行，除非实现、契约和回归均完成。

## 8. HTTP API 与错误契约

所有新端点以 `/api/v2` 为前缀；旧 `/api/v1/document-qa/*`、`/api/v1/pipeline-jobs/*`、现有评测/配置/图接口保留兼容投影，直至迁移窗口结束。列表使用 cursor 或 `page/page_size`（单端点固定一种）、稳定排序 `created_at,id`；时间 RFC3339 UTC。可重试写操作带 `Idempotency-Key`，作用域由服务端身份解析。OpenAPI 描述同步 JSON；SSE 单独提供事件 JSON Schema 并生成 TS 类型。接口响应的 `config_revision/release_id/job_version` 可供前端避免并发覆盖。

| 资源 | 方法与路径 | 请求关键字段 → 响应/状态 | 幂等/错误 |
|---|---|---|---|
| Provider | `GET/POST /provider-connections`, `GET/PATCH/DELETE /provider-connections/{id}`, `POST .../{id}/test` | descriptor/config/secret_ref → connection + revision；测试返回能力/延迟/错误 | POST 键；PATCH `If-Match` 为活动 connection revision；SSRF/能力 422 |
| 绑定 | `GET/PUT /bindings/{scope_key}/{purpose}` | connection/model/params → published revision | `If-Match` 为活动 binding revision；冲突 409 |
| 集合 | `GET/POST /collections`, `GET/PATCH/DELETE /collections/{id}` | name/连接/embedding/graph policy → logical ID | POST 键；删除先 tombstone |
| 上传 | `POST /collections/{id}/documents/upload-intents`, `POST .../uploads/{upload_id}/complete` | 文件元信息/sha → 预签名 URI；完成 → `document_version_id,job_id` (202) | 重复 complete 同对象返同 Job；不匹配 409、超大 413 |
| 文档 | `GET /collections/{id}/documents`, `GET /documents/{id}`, `GET /documents/{id}/versions`, `DELETE /documents/{id}` | 状态/版本/产物摘要 | 删除 202，恢复需新发布 |
| Chunk | `GET /index-releases/{id}/chunks`, `POST /documents/{id}/reprocess` | 分页 provenance；编辑提交新文档/索引版本 | 活动版本不可 PATCH 原地修改 |
| 索引 | `GET /collections/{id}/index-releases`, `GET /index-releases/{id}`, `POST /collections/{id}/index-releases/{id}/activate`, `POST .../rollback` | `If-Match: <kb_collections.config_revision>` 且 body `expected_active_release_id` → 新 active pointer；缺任一前置条件 428，任一不符 409 | 不就绪 422；CAS 冲突 409 |
| 任务 | `GET /jobs/{id}`, `GET /jobs?kind=&status=`, `POST /jobs/{id}/cancel`, `POST .../replay` | 快照/version/阶段/错误；非终态取消 202，已终态取消 200 返回原快照；replay 创建新 Job 202 | 权限 403；非失败/非取消 Job replay 409 |
| 任务事件 | `GET /jobs/{id}/events?after_version=N`（第二阶段可选） | `updated` 提示/快照；断线后必须 GET 快照 | 事件非事实源，版本跳跃回查 |
| 检索 | `POST /collections/{id}/retrieve` | query/top_k/mode/debug → chunks/provenance/score/trace | debug 需权限；能力不支持 422 |
| 问答 | `POST /qa/search`, `POST /qa/stream` | §6.1 v2 请求 → JSON/SSE | 准入 429；依赖 503；流内错误事件 |
| 图 | `GET /collections/{id}/graph/schema|entities|edges`, `POST .../graph/rebuild` | 活动 release 的图视图/构建 Job | 图不可用 409/422、无静默旧图 |
| 评测 | `GET/POST /eval/datasets`, `GET/POST /eval/runs`, `GET /eval/runs/{id}`, `POST /eval/runs/{id}/cancel|retry` | 冻结版本/运行预算 → run/job ID | 重复 item 键幂等，预算超限 429 |
| 系统 | `GET /health`, `/ready`, `/metrics` | 活性、依赖就绪、Prometheus 指标 | health 不查外部；ready 依赖按角色区分 |

统一错误体：`{"error":{"code":"PROVIDER_RATE_LIMIT","message":"...","retryable":true,"request_id":"...","details":{}}}`。HTTP 映射：400 非法语义/旧接口兼容校验、401 缺身份、403 无权限、404 资源不可见、409 幂等/版本冲突、413 文件过大、422 schema/能力/维度不匹配、429 准入/供应商配额、503 依赖不可用；业务错误不得以 200 + `success:false` 包装新 v2 接口。v1 原响应 envelope 保持原样。流已发送头后的错误只能走 §6.3 `error` 事件。

### 8.1 关键 JSON 样例与字段语义

新 v2 问答请求只表达逻辑资源，数组去重后总集合数不超过 10；`allow_partial_collections` 缺省 `false`。服务端负责从发布配置解析 Provider。v1 字段与默认值不变。

```json
{"primary_collection_id":"6c086db0-2f70-4e22-aa1b-6f09272847b4","additional_collection_ids":[],"question":"示例问题","conversation_history":[],"retrieval_mode":"hybrid","include_references":true,"trace_level":"summary","allow_partial_collections":false}
```

`GET /api/v2/jobs/{id}` 返回的 `version` 是 PG 状态每次提交后的单调序号；`progress.total` 可为 null，百分比只能在非空且 >0 时计算。旧 API 的 `queued/running/done/error` 状态映射在响应投影层完成。

```json
{"id":"8f9a78fb-0dbc-4b53-a2cc-139ed38d8c72","kind":"document.process.v1","status":"running","stage":"embed_artifact","version":9,"attempt":2,"max_attempts":3,"progress":{"completed":120,"total":300,"unit":"chunks","message":"embedding"},"result":null,"error":null,"created_at":"2026-10-05T02:00:00Z","updated_at":"2026-10-05T02:00:12Z"}
```

`POST .../upload-intents` 请求 `{file_name,mime,bytes,sha256}`，响应 `{upload_id,method,url,required_headers,expires_at,max_bytes}`；URL 不写入 Job/日志。`complete` 请求 `{sha256,bytes}`，返回 202 `{document_id,document_version_id,job_id,job_url}`。同一 upload_id 最多产生一套结果，重复同 hash/size 返回同结果，不同内容 409。签名 15 分钟过期；过期 staging 对象由 GC 清理。

### 8.2 旧新状态与错误映射

| 旧入口状态 | 新 Job 状态 | 旧响应投影 | 新 v2 行为 |
|---|---|---|---|
| `queued` | `queued` | 原样 | 尚未领取/退避等待；`available_at` 可查 |
| `running` | `running` | 原样 | 带 stage/progress/attempt |
| `done` | `succeeded` | 仍返回 `done` | 结果不可变 |
| `error` | `failed` | 仍返回 `error` | error code/retryable；人工 replay 新 Job |
| 无旧值 | `cancelled` | 对旧页面投影 `error` + `error="任务已取消"`，附 `cancelled=true` 扩展字段 | 明确 `cancelled` 终态 |

旧 `success:false` 包装、旧错误字符串和 v1 SSE data 帧保持兼容；新 v2 错误使用统一 error 体。所有新增可选响应字段（如 `meta.skipped_collections`）需在 OpenAPI/SSE schema 与前端解析器同时落地，不能只在文档声明。新 API 的 `Idempotency-Key` 长度 1–128 字节、每 scope+kind 唯一；缺失时对非幂等创建返回 400。`If-Match` 对集合激活使用 `kb_collections.config_revision`，并同时要求 body 中的 `expected_active_release_id`；缺任一前置条件返回 428；冲突返回 409。

## 9. Web 详细交互与兼容

Web 保持 Vue 3/Vite/Pinia。生产 API 基址为同源相对路径 `/api/v1`/`/api/v2`，dev server proxy target 才从后端本地 `.env` 读取；构建时不向 `VITE_API_URL` 注入 `127.0.0.1`。网关 `/api/*` 先匹配 API，不得由 SPA history fallback 吞掉 404；SSE 关闭代理缓冲并设置读超时。前端部署与 API 多副本无粘性会话。

**问答状态机**：`idle → connecting → retrieving → generating`，其中任一非终态均可直接进入 `succeeded | failed | cancelled | interrupted`（例如无引用流可直接 done）。HTTP 成功头不代表问答成功；`progress` 的检索阶段或 `search_result` 可进入 retrieving，首个 answer/reasoning token 进入 generating；`done` 唯一成功，`error`/HTTP 错误为 failed；用户 Abort 为 cancelled；EOF 无终态为 interrupted，保留 partial 文本并标“未完成”，不能显示完整答案。重复终态忽略、未知扩展事件只记诊断；合法 heartbeat 忽略。离开页面/unmount 必须 Abort，并释放 stream reader；取消只停止本次问答，不调用任务取消 API。流开始后不自动重试。429/503 显示 `Retry-After` 和请求 ID。

typed SSE client 使用 `fetch + AbortSignal + TextDecoder(stream=true) + eventsource-parser`；先检查 status/content-type，再按 `StreamChunk` JSON Schema 验证判别联合，坏 JSON 记录协议错误并终止（不静默丢帧）；reader 在 `finally` 中 `cancel()`/`releaseLock()`。后端/前端共同测试 UTF-8 跨帧、多个帧同块、断裂 JSON、heartbeat、EOF、Abort、错误终态。OpenAPI 生成普通 JSON DTO；SSE 事件另提供 schema 并生成 TS 类型，不能以 `string` 兜底绕过类型检查。后端允许 `system` 历史而前端只发送 `user|assistant` 是有意子集，变更需契约评审。

**任务页**：新 `GET /api/v2/jobs/{id}` 快照为事实源；`version` 单调递增。轮询初始 1s、再 2/4/8s 上限并加 jitter；页面隐藏暂停或降频，重新聚焦立即回查。可选 `events?after_version=N` 的事件只触发快照拉取，断线/版本跳跃必回查，暂时网络错误显示“状态暂不可用”而非任务 failed。AbortSignal 传到 HTTP 请求和 sleep。`localStorage` 只保存最近 job ID 的 UI 提示，键按逻辑集合+任务类型隔离；展示前仍查 API 授权，不作为任务状态来源。旧 `/pipeline-jobs` 投影继续满足原页面 `progress/done/error` 事件形状。

**页面迁移顺序**：先修同源 API 与 SSE client；再在现有 `/workbench/qna`、文档加工页完成建集合→上传→任务→检索→问答旅程；再加入索引版本与 Provider 设置、图/评测与编排页。保留旧 `/pipeline/*`、`/resource/*`、`/configuration/*` 的路由重定向及 URL 查询参数（筛选/分页/选中集合）；数据写入只调用一个版本的用例。前端 `KnowledgeChat.vue` 拆成请求组装 composable、流状态 composable、引用/Trace/答案视图；巨型页面按职责拆分，不以文件行数为唯一质量门槛。

## 10. 安全、准入、容量与 SLO

### 10.1 身份与权限边界

当前代码无完整租户/认证域；本期**不**向所有表强加 `tenant_id`。生产由同源网关完成 TLS 与身份验证，API 验证签名令牌或可信 mTLS 身份，获取稳定 `principal_id` 与允许的 collection/config/action 范围。网关必须剥离客户端伪造的身份头，API 不信任裸 `X-Principal`；本地开发匿名模式仅绑定 loopback 并显式配置。v1 旧接口在兼容期仅经受控网关/内网暴露，跨集合查询逐个授权；无稳定 principal 的调用不能获得跨请求幂等承诺。配置/删除/连接测试/原文与 debug trace 属管理动作，需要独立权限。用户问题、历史、密钥、对象 URI 和检索原文的日志/Trace 默认脱敏，保留期按部署策略明确。

权限动作矩阵：`qa.read` 允许检索/问答且逐个集合检查；`kb.read` 允许列表/版本/摘要；`kb.write` 允许上传、删除与重建；`config.manage` 允许连接/绑定/Prompt 发布和连接测试；`graph.edit` 允许图纠偏；`eval.run` 允许评测运行；`job.manage` 允许取消/replay；`debug.trace` 允许完整 Trace；`chunk.read_full` 允许原文。身份令牌必须列出动作与资源范围，API 每个路由与子资源检查；未知或不可见集合统一 404，已可见资源但无动作权限 403，防止枚举。已授权 v1 老调用方由网关映射最小权限，不可自动获得 debug/config 权限。

自定义 Provider endpoint、文档 URL 和搜索结果抓取做 scheme/主机/IP 白名单、DNS rebinding 与重定向复检，阻止访问 metadata/loopback/内网非授权地址。上传做类型、大小、压缩炸弹、恶意文件检查；对象存储只发短时、限定 key/方法/大小的预签名 URL。过滤表达式采用 AST 白名单并参数化，不能拼接原生 Cypher/SQL。错误响应不回显敏感配置。

### 10.2 跨副本准入与压力模型

规划口径：10W/日平均 1.16 RPS，100W/日平均 11.57 RPS。10 倍峰值 12/116 RPS 持续 15 分钟为稳态目标；50 倍峰值 58/579 RPS 持续 1 分钟为冲击/有界拒绝与恢复目标，**不默认全量接纳**。若平均生成占用 30 秒，四档活动流估算约 360/3480/1740/17370；估算不含长尾、重试、连接重建。116 RPS × 2000 token/问约 232,000 token/s，须以供应商实际 RPM/TPM、模型输出速度和费用预算重新核算，不能只扩 API 副本。

网关/API 在开始检索前对**供应商凭据+模型全局池**、principal、请求涉及的每个 collection、后台 Worker 保留份额同时预留 RPM、预计 TPM、活动流与成本额度。所有这些键在同一 Redis 主分片由一个 Lua 脚本原子检查并扣减，任一不足则全不扣减；Redis Cluster 部署须使用统一 hash tag/专用准入主分片，不能跨槽假装原子。多模型降级链逐模型按固定顺序预留，后续预留失败须回滚此前全部租约。预计 token 按输入+最大输出估算，完成后按真实 usage 结算并释放未用余额；无 usage 按保守上限计。流中实际预算耗尽发 `error` 终态并停止 Provider。每层租约有 TTL/心跳，`done/error/Abort` 释放；异常断连由 TTL 回收，续租失败中断生成。排队上限和等待时间固定为配置（初值最多 1 秒），超额 429 + `Retry-After`；依赖不可用 503 + `Retry-After`。Redis 不可用时拒绝新生成（fail closed），已有流可按本地已授予租约完成；不静默放开额度。Provider 内部限额再约束供应商真实额度，并预留后台加工/评测独立预算。缓存仅用于权限/配置与明确可缓存的检索结果，回答缓存必须将身份、历史、配置和 release 纳入 key 或禁用。

压测数据必须冻结：语料量/分片、索引版本、主/附加集合占比、检索模式、问题长度与 input/output token 分布、Prompt/模型、供应商额度、缓存命中率、机器规格、副本数、地域、到达过程和费用。分别报告到达/接纳/拒绝/服务端失败/客户端取消/完成 RPS、活动 SSE、入口接纳 P95（网关收到请求到非流式接受响应或 SSE 首个头，仅已接纳请求）、TTFT/完成 P95/P99、模型 token/s、CPU/内存、PG 连接池等待、Redis 内存和每问费用。成功率口径为 `done`/完整 JSON 数 ÷（已接纳数－客户端主动取消数），服务端 EOF/硬故障均计失败。10 倍档已接纳成功率初始门槛 ≥99.9%；50 倍档验证 429/503 在 1 秒内返回、系统无 OOM 且回落后 5 分钟内恢复稳态。HTTP 200 后 SSE `error` 计服务端失败，客户端主动取消独立计数。发布门槛须再由实测基线和业务 SLO 正式冻结。

### 10.3 可观测与告警

W3C trace context 从网关→API→Job payload→Worker→Provider 传播。结构化日志包含 request_id/job_id/fence/collection_id/release_id/trace_id，但不含正文/密钥；指标标签保持低基数，不把 job_id/document_id/principal_id 放 label。固定指标：`api_requests_total{route,outcome}`、`qa_admission_total{decision,reason}`、`qa_active_streams`、`qa_ttft_seconds`、`qa_completion_seconds`、`qa_stream_terminal_total{terminal}`、`provider_requests_total{provider,operation,outcome}`、`provider_tokens_total{provider,model,direction}`、`job_queue_age_seconds{kind}`、`job_lease_reclaimed_total{kind}`、`job_attempts_total{kind,outcome}`、`index_publish_total{outcome}`、`db_pool_wait_seconds{pool}`。Trace 后端可选 Langfuse/OTel Collector，采集故障不阻断业务。

初始告警规则：可用性 SLO 5 分钟错误预算消耗 >14 倍或 1 小时 >6 倍触发值班；最老 Job 等待 >5 分钟持续 10 分钟触发对应 Worker 扩容/Provider 限额检查；租约回收 >0 且连续 5 分钟触发故障排查；index publish 失败任一次告警但不自动覆盖活动版本；Provider 429 比例 >5% 持续 5 分钟触发降额/额度核对；PG 池等待 P95 >100ms 持续 10 分钟触发连接池与副本预算检查。这些阈值在 Phase 0 基线后校准，runbook 指明面板、Job 查询、是否暂停发布、重跑/回滚和联系人；不能只定义指标不写处置。

## 11. 部署拓扑与配置

开发 Compose 可继续用当前 PG18/Redis6/Neo4j/Milvus standalone；它是集成环境，**不**是集群容量证明。生产基线需：PG HA+备份/PITR、共享 S3 兼容对象存储、Redis HA/故障策略、可水平扩的向量后端、按需要部署图后端、网关 TLS/鉴权、API/Worker Deployment、一次性 Alembic migrate Job、Prometheus/OTel。Milvus standalone 不能作为 100W 目标的容量预设；选择 pgvector/Milvus cluster/托管服务由同一负载与恢复测试决策。对象存储不可用时拒绝新上传/加工，已发布问答若不依赖对象读取可继续服务。

| 配置组 | 必需值与语义 |
|---|---|
| API | `API_WORKERS`, `MAX_ACTIVE_STREAMS_PER_REPLICA`, `QA_TOTAL_DEADLINE`, `QA_MAX_OUTPUT_TOKENS`, `GATEWAY_TRUST_MODE`；所有副本同配置版本 |
| PG | DSN、连接池 `pool_size/max_overflow/timeout`；总连接预算 = API+Worker 副本数乘各自峰值池，不超过 PG 可用连接的 70% 初始预算 |
| Worker | `WORKER_ROLES`, 每角色并发、`JOB_LEASE_TTL`, `JOB_HEARTBEAT`, `JOB_POLL_INTERVAL`, `JOB_MAX_ATTEMPTS`, 各阶段 deadline |
| 存储 | `OBJECT_BUCKET`, `OBJECT_ENDPOINT`, `OBJECT_SECRET_REF`, `MAX_DOCUMENT_BYTES`, staging/retention 配置 |
| Redis/Provider | `REDIS_URL`, admission Lua 版本、每模型 RPM/TPM/流额度、Provider deadline/重试预算/密钥版本 |
| 发布 | `INDEX_ROLLBACK_DAYS` 默认 7、`MAX_QA_STREAM_SECONDS`、graph policy、清理安全窗口；全部进入发布记录 |

滚动发布顺序：先执行向前兼容 DB expand 迁移→新 Worker/适配器→新 API→新 Web→流量切换；回滚先关新写入/发布，再回滚 API/Worker/Web，DB 不做破坏性 down。`/health` 仅进程活性，`/ready` 检查角色所需 PG、Redis 准入和已加载配置；外部模型故障通过降级/告警反映，不把所有 API 副本一齐摘除。Worker draining 停领新 Job、给在跑阶段完成/检查点时间，强退由租约恢复。备份演练包括 PG、对象存储、密钥版本与向量/图重建清单；恢复后校验 active release 与产物 checksum。

## 12. 迁移实施与回滚

1. **Phase 0 契约基线**：冻结当前 OpenAPI、v1 SSE 原始帧、旧 Job 响应、检索 Golden Set 和当前负载；搭建只读 CI。记录当前工作树与提交号，避免把并行开发当成重构缺陷。建立新目录空骨架但不整体搬仓。
2. **Phase 1 数据 expand**：引入 Alembic baseline，从真实旧库快照验证；先导入稳定连接/绑定及其不可变 revision，再创建新表/索引、`kb_legacy_collection_map`、`work_jobs`，旧表不删。先从旧库配置/样本确认 naive `TIMESTAMP` 的实际写入时区（不得默认本机时区），按该记录的时区转换 UTC，逐表抽样比对。关闭生产 `create_all`，migrate Job 独占执行。
3. **Phase 2 旧集合 backfill**：按唯一三元组生成 stable logical ID，校验 Embedding 签名/维度/样本检索后建立 legacy vector build/release，记录不能迁移的行和人工处理步骤。从所有旧 Worker/API 节点、本机盘挂载和备份清单枚举本机 JSONL，再复制到共享对象存储，对每个文件比较大小/SHA 与 artifact 行；无文件的行标失败不伪造 completed。graph 旧 `graph_id` 映射受控 logical scope，生产 QA 禁 `default` 图回退。
4. **Phase 3 执行切换**：旧 `load/chunk/embed/store` 四个 POST 分别提供参数，故按**旧阶段类型**依次切换到 `compat.*.v1` PG Worker Job；每类切换前先 drain 该类已排队/运行的旧线程池 Job 并记录旧 ID 归属。旧 endpoint 继续创建独立 Job、保留阶段参数与前置状态/错误语义，`embed` 从 loaded 直接启动仍可用；`store` 成功后接统一集合构建。新 v2 上传独立创建 `document.process.v1` 整链 Job，不接管旧四个 POST。`graph`、`eval` 分别独立切换。每个旧阶段类型同一时刻只有一个执行源，旧 GET 对旧 Job 保留旧事实源读取，对新 Job 作兼容投影。shadow read 只比较状态和结果，不双派发。故障演练后逐类型开启新写。
5. **Phase 4 发布与问答**：新 build 隔离写与 release CAS 发布先在一个集合/小流量启用，v1 请求经 resolver 与 v2 同用例；前端同源 API、SSE 状态机和任务快照切换。比较新旧检索引用、质量、TTFT、错误及费用；差异超门禁停止新写/发布并回切旧路由；如已有新数据，必须保留新 resolver 的兼容读或提供经验证的反向投影，不能直接让旧路由读取不了新 release。
6. **Phase 5 收缩与集群**：多副本、容量/混沌/恢复验收；兼容窗口结束后才停止旧写，删除旧表/本地绝对路径及兼容代码必须有独立迁移和备份。历史 eval/run、图谱/编排入口通过回归后才关闭旧读。

回滚原则：每 Phase 可在不丢新业务数据前提下回退流量；新数据无法由旧版本解释时必须保持新读兼容层或停止该 Phase 发布，不做破坏性数据库 down。索引回滚是 active release CAS，不是直接删除/覆盖新 namespace。任何切换都保留迁移计数、checksum、失败清单和操作者/时间审计。

### 12.1 旧表/代码迁移对照与开关

| 旧事实源/入口 | 新归属 | 切换条件 |
|---|---|---|
| `studio_collection_metadata` 唯一三元组 | `kb_collections` + `kb_legacy_collection_map` + legacy build/release | 维度/Embedding 签名/样本检索核验后逐行登记；旧查询 resolver 仍可用 |
| `studio_pipeline_jobs` 与 API 内 `submit()` | `work_jobs/work_stages` + 独立 Worker | 按旧阶段类型单独开关；每个旧 POST 创建独立 compat Job，旧 GET 按新旧 ID 查对应事实源；禁止双执行 |
| `studio_pipeline_artifacts.file_path` 本机绝对路径 | `artifact_blobs.object_uri` + stage 关联 | 文件复制、checksum/计数核对后才标 committed；丢文件列失败清单 |
| `eval_runs` + 独立 eval worker | `eval_runs.work_job_id` + 同一 eval 用例 | 样本级幂等/预算/重试通过后切换；旧 run 状态不改 |
| `graph_build_state`/`graph_id`/活图 | graph build namespace + release manifest | 旧图只可经校验登记；生产 QA 不回退 `default` graph_id |
| `cfg_llm_config` 等分散配置 | `cfg_connections/cfg_bindings` 运行时快照 | dry-run 导入、Secret ref、连接/能力测试、旧配置 round-trip |
| `rag_qa_config_defaults` | 带 revision 的已发布编排配置 | 旧配置加载/保存 round-trip、Golden Set 对照 |

切换标志（所有副本同一配置源，变更留审计）：`JOB_ENGINE_load|chunk|embed|store|graph|eval=legacy|pg_worker`、`COLLECTION_RESOLVER=legacy|shadow|release`、`QA_USE_RELEASE_SNAPSHOT=false|true`、`GRAPH_USE_RELEASE_SCOPE=false|true`、`WEB_API_BASE_MODE=legacy|same_origin`。初值保持旧行为；每个标志只能在其门禁通过后按集合/任务类型灰度。`legacy` 使用旧查询/无 release 保证；`shadow` 返回旧结果，仅旁路解析映射与元数据，不发模型/向量/图第二份调用；`release` 严格要求完整已验证 release 并令 `QA_USE_RELEASE_SNAPSHOT=true`、`GRAPH_USE_RELEASE_SCOPE=true`（有图时）。禁止 `release` 与这两个开关的 false 组合。标志回退前先 drain/停止新写，确认旧版本能解释新数据；不能把开关当成破坏性迁移回滚的替代品。

## 13. 测试策略、故障矩阵与交付证据

质量门禁分层：PR 上运行 Ruff/类型/后端单测/架构依赖检查、前端 `eslint` **无 `--fix`**、`vue-tsc --noEmit`、build、OpenAPI+SSE 契约快照；合并前用真实 PG+Redis+对象存储+至少一种向量库运行集成测试（SQLite/FakeRedis 不足以证明 PG 行锁和跨副本限额）；夜间故障注入与迁移/回滚；发布前隔离环境容量和 Golden Set 质量双门禁。当前前端 `web/package.json` 无 test 脚本，需先增加非修改 lint、单测与 E2E 命令。每条测试保存代码提交、环境镜像 digest、seed、命令、SQL 快照、外部产物清单、HTTP/SSE 原始记录、Trace/指标与报告链接。

| 场景/注入点 | 必须观察的结果 | 层级/证据 |
|---|---|---|
| 同 key 并发提交，同/不同 payload | 同 payload 只有一个 Job 且均返回其 ID；不同 payload 409；无第二次派发 | PG 集成；唯一约束/Job 行/HTTP 记录 |
| 两 Worker 同时 claim | 同一 Job 只有一个有效 owner/fence；另一 Worker 可领取别行或空 | 真 PG 多进程；claim 返回、行锁记录 |
| 心跳前/后租约过期与旧 owner 提交 | 旧 fence 所有写回影响 0 行，当前 owner 继续；终态不被旧结果覆盖 | 真 PG + 假时钟/DB 时钟；SQL 快照 |
| 向量 upsert 后、PG stage commit 前 SIGKILL | 新 Worker 创建新 build namespace 并复制/复算完整成员；旧 Worker 的迟到写只落旧 namespace；只有新 fence 的新 build 可发布 | Worker+向量库；IDs/数量/Job trace |
| PG Job 已提交而 NOTIFY 丢失 | 轮询间隔 2s，含调度抖动的领取上界 ≤5s，最终成功；不存在 Redis/通知事实依赖 | PG+Worker；时间线 |
| 对象写后 PG 事务失败 | 未登记对象不被发布；GC 删除孤儿；旧活动版本可用 | 对象存储+PG；object listing/checksum |
| Provider 429/timeout/5xx 与永久配置错误 | 按 Retry-After/预算有界重试；永久错误一次失败；attempt/error_code 正确 | Fake+真实沙盒契约；调用计数 |
| 运行取消与租约到期竞态 | 终态只能 cancelled 或明确 failed，不得先 cancelled 后 succeeded；未完成 release 不激活 | 多进程；状态转移日志 |
| 新 vector/graph build 任一步失败 | active pointer 不变；required graph 阻止发布，optional 仅带 degraded manifest 发布 | PG+两存储；manifest/查询结果 |
| 并发问答中发布/回滚与 GC | 单个请求固定每集合 release；旧 namespace 在最长流+保留期内不删除 | 多副本 SSE；每引用 release ID |
| 多集合重复/维度不兼容/额外集合越权 | 去重后 RRF、图仅主集合；不兼容/越权在调用模型前 422/403 | API+向量/图；Provider 调用为 0 |
| SSE 正常/error/断连/半途 EOF | done 唯一成功；error 计失败；Abort 释放模型/DB/额度；EOF interrupted | 多副本 E2E；帧和资源曲线 |
| 发布切换与准入键竞态 | 准入使用本次冻结快照中的凭据/模型/release/集合；发布后续请求用新键，进行中请求不换键 | PG+Redis 多副本；租约键与 Trace/release 比对 |
| 旧 load/chunk/embed/store 混合版本切换 | 四阶段各自 drain/切换，分别创建 Job；load 后选不同 chunk 策略、从 loaded 直 embed、独立 store 均保留；旧 Job ID 仍可查、无双执行 | 旧新 API/Worker E2E；Job ID、参数与阶段记录 |
| 入口 Redis 故障/多副本竞态 | 新请求 503/429 ≤1s，不越全局限额；已接纳流按策略完成 | 压测+故障；Lua/额度曲线 |
| Alembic 真实旧库快照升级与应用/流量/开关回退 | 行数、时区、checksum、legacy 映射、eval/图/编排结果一致；旧 API 可用 | 快照库迁移、应用版本回退与新旧数据可读性演练；生产不执行破坏性 DDL down，比对报告 |
| 每个 Provider 能力位的支持/不支持 | 正向行为通过；负向显式 `UNSUPPORTED_CAPABILITY`，连接关闭无泄漏 | 契约套件；能力矩阵报告 |
| Web 同源、任务断线回查与旧路由 | bundle 无 loopback；快照恢复正确；旧链接重定向且筛选保留 | 浏览器 E2E、静态扫描 |
| 伪造身份头/debug/原文/filter 注入 | 拒绝跨集合、敏感字段与内部网络访问；日志/Trace 无密钥正文 | 安全集成；请求与审计记录 |

容量测试包括真实供应商额度下 24 小时累计 ≥10W/100W 完成问答验证，并分 12/116 RPS 的 15 分钟稳态和 58/579 RPS 的 1 分钟冲击，两档都做带/不带加工评测干扰；固定 §10.2 工作负载与供应商额度。已接纳成功率 = `done`/JSON 完整成功数 ÷（已接纳总数－客户端主动取消数）；服务端中断/EOF 计失败。服务端 SSE error 计失败，429/503 计拒绝，客户端主动取消单列。性能不过关时保留原始样本并说明实际可承载上限、瓶颈、扩容/降级后的质量变化，不用模拟 Provider 的高吞吐替代真实模型配额验收。

## 14. 关键 ADR 与实施责任

| ADR | 决定 | 排除的方案及重新打开条件 |
|---|---|---|
| A1 任务 | PG Job/Stage 单一调度与事实源，`SKIP LOCKED` + lease/fence + NOTIFY 唤醒/轮询兜底 | Redis arq/RabbitMQ 在 PG 队列年龄/锁争用实测超门槛后另立 ADR；不能双状态重试 |
| A2 问答 | 无状态 v1 兼容，v2 逻辑集合请求；断连取消，无 token 持久化 | 托管会话/Last-Event-ID 在产品需求、权限/保留期/成本明确后新 API 实现 |
| A3 索引 | 逻辑集合 ID；不可变 vector+可选 graph release manifest；PG active pointer CAS，物理蓝绿 namespace | 原地覆盖会破坏回滚/并发快照；不能采用 |
| A4 图 | graph required/optional/disabled 是发布策略；optional 缺图可有标识降级，后补图建新 manifest | 禁止旧图/新向量混读和活动 manifest 原地修改 |
| A5 Provider | 细粒度能力端口 + Registry/配置版本 + 契约测试，逐个迁移现有 Strategy | 不造所有能力的大一统基类；新增协议须写代码与测试 |
| A6 身份 | 当前无租户表；生产网关 principal 作授权/配额/幂等作用域，本期不引入 `tenant_id` | 真正多租户、公网账号/审计需独立安全/数据 ADR 及门禁 |
| A7 容量 | 10W/100W 暂指每日完成问答，10×稳态、50×冲击；性能必须实测 | 若指同时在线/QPS，重新定容量、预算与部署规格 |
| A8 数据迁移 | expand→backfill→shadow read→按类型切新执行→contract；不双派发 | 直接重建所有业务表或生产 `create_all` 不可接受 |

**责任边界**：架构师维护模块/进程/容量 ADR；后端负责 DB 约束、用例、Provider/Job/index 实现与兼容；前端负责 API/SSE 状态机和页面迁移；测试负责契约、故障、迁移与容量证据；运维负责网关/PG/对象存储/监控与恢复演练。任何影响 §1 不变量、§6 公开契约、§4 发布顺序的实现偏差必须先更新 ADR 与验收用例，再改代码。

## 附录 A：迁移 DDL 与事务约束清单

§2 的表格是字段与语义的唯一权威清单。本附录给出关键物理约束和写事务顺序；Alembic 迁移必须为 §2 **每一张**新表建立对应列、外键、索引、CHECK 与状态审计，不能仅执行下列片段。`cfg_connection_revisions`、`cfg_binding_revisions`、`kb_index_releases` 的业务列为不可变数据，UPDATE 只允许所列活动指针或 release 保留状态；应用权限不得直接修改修订表，数据库触发器拒绝业务列 UPDATE/DELETE。旧库字段类型、旧 eval 整数主键在迁移中保留。

| 对象 | 必须由数据库强制的约束 | 必须由用例事务验证的跨行规则 |
|---|---|---|
| `cfg_connections/revisions` | 两表 `id` 主键；`(kind,name)`、`(connection_id,revision)` 唯一；修订外键指稳定 ID；active revision 为同 connection 的复合外键 | PATCH 先插新 revision，再 CAS 活动指针；被 Job/release 引用的 revision 与 Secret 版本不得 GC |
| `cfg_bindings/revisions` | 活跃 `(scope_key,purpose)` 局部唯一；`(binding_id,revision)` 唯一；修订外键指 connection revision；active revision 为同 binding 的复合外键 | 切绑定前能力/模型与集合 Embedding 维度核验 |
| `upload_intents` | `id`、`staging_uri` 唯一；`status` CHECK；结果 ID 外键；`expected_sha256` 长 32 | 短事务抢 verifier lease/fence；事务外 HEAD+流式读取校验/复制；最终短事务提交 artifact+文档版本+Job+completed；同 intent 完成返回同 IDs |
| `kb_documents/versions` | `(collection_id,source_kind,source_key)` 非空源键局部唯一；`(document_id,version_no)` 唯一；latest version 为同 document 复合外键；`source_artifact_id` 外键 | artifact 必须 committed 且 hash/size 相同；软删除只影响下一构建成员 |
| `work_jobs/stages/attempts` | `(kind,idempotency_scope,idempotency_key)` 唯一；job 队列/过期局部索引；`(job_id,stage_key)`、`(job_id,stage_seq)` 唯一；attempt 仅追加 | payload version/hash、subject_ref 类型、租约/fence、取消/成功互斥；stage `artifact` 才要求 artifact FK+SHA |
| `kb_index_builds/documents/chunks` | namespace 唯一；同集合/kind 仅一 `building/verifying`；成员 `(vector_build_id,document_version_id)` 主键及同 document 唯一；chunk 外键须指同 build 的成员 | graph `based_on_vector_build_id` 与 collection、doc set、revision 相同；已发布 build 只读；源 build pin 在 clone 前创建 |
| `kb_index_releases/collections` | `(collection_id,generation)`、`(id,collection_id)` 唯一；vector/graph build、parent release 与 active release 均使用同 collection 复合外键；ready manifest SHA 长 32；存储连接 revision ID 外键 | only ready build；required 图不可缺；optional 可显式 unavailable；manifest hash 复算、活动 pointer CAS、旧版 retention 同事务 |
| `kb_retrieval_config_revisions` | `(collection_id,revision)` 唯一，配置 JSON/hash 长期留存，release 外键指具体 revision | PATCH 先插新 revision 再 CAS 活动配置指针；影响索引的参数触发新 build/release |
| `eval_runs/items` | 旧 run 整数 ID；冻结 `(run_id,item_key)` 唯一；`work_job_id` 唯一，`replay_of_run_id` 自 FK | 创建 run + 复制题目/答案 + Job 同事务；终态/取消和 Job 同事务；retry 新 run+Job |

**关键约束 DDL 形状**（列声明遵循 §2；下列片段在表创建后执行）：

```sql
CREATE UNIQUE INDEX ux_cfg_bindings_active
  ON cfg_bindings(scope_key,purpose) WHERE active;
CREATE UNIQUE INDEX ux_kb_documents_source
  ON kb_documents(collection_id,source_kind,source_key)
  WHERE source_key IS NOT NULL;
CREATE UNIQUE INDEX ux_kb_build_open
  ON kb_index_builds(collection_id,kind)
  WHERE status IN ('building','verifying');
CREATE INDEX ix_work_jobs_queue
  ON work_jobs(priority DESC,available_at,created_at,id)
  WHERE status='queued';
CREATE INDEX ix_work_jobs_expired
  ON work_jobs(lease_until,id) WHERE status='running';
ALTER TABLE cfg_connection_revisions
  ADD CONSTRAINT uq_connection_revision_owner UNIQUE(id,connection_id);
ALTER TABLE cfg_connections
  ADD CONSTRAINT fk_connection_active_revision
  FOREIGN KEY(active_revision_id,id)
  REFERENCES cfg_connection_revisions(id,connection_id)
  DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE cfg_binding_revisions
  ADD CONSTRAINT uq_binding_revision_owner UNIQUE(id,binding_id);
ALTER TABLE cfg_bindings
  ADD CONSTRAINT fk_binding_active_revision
  FOREIGN KEY(active_revision_id,id)
  REFERENCES cfg_binding_revisions(id,binding_id)
  DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE kb_index_releases
  ADD CONSTRAINT uq_release_owner UNIQUE(id,collection_id);
ALTER TABLE kb_collections
  ADD CONSTRAINT fk_collection_active_release
  FOREIGN KEY(active_release_id,id)
  REFERENCES kb_index_releases(id,collection_id)
  DEFERRABLE INITIALLY DEFERRED;
```

`cfg_connections` 与 revisions、`cfg_bindings` 与 revisions、`kb_collections` 与 releases 的循环外键靠迁移先建表再加约束、同事务插入与 `DEFERRABLE` 解决。复合外键还要求被引用表显式 `UNIQUE(id,collection_id)`；`kb_index_builds` 与文档版本分别建立同集合/同文档复合唯一键。`kb_index_chunks` 存 `document_version_id` 时由 `(vector_build_id,document_version_id)` 外键连到成员表，防止 chunk 越过冻结集合。`work_stages` 用 `output_kind IN ('artifact','state','none')` CHECK；`artifact` 成功需非空 `output_artifact_id/output_sha256`，其余成功仅需 `result_json` 或显式无输出；不能让 `verify_manifest/CAS_activate` 因无文件而违反约束。

**领取与提交 SQL** 以 §3.2 的 `SKIP LOCKED` 语句为规范：含 `attempt<max_attempts`、`cancel_requested_at IS NULL`、`available_at` 条件；续租/阶段提交/终态提交均需 `owner_id+fence+lease_until` CAS。回收时先将旧 build 标 failed 并撤销可发布资格，清 owner/lease 后重新排队。PG fence 无法阻止旧进程继续写外部库，因此新领取创建新 build namespace。发布事务先锁 Job 与 collection，校验 ready manifest 与期望活动指针，再 CAS pointer 并终结 Job。DB 约束是最后防线，不能以应用层预检代替。

**GC 根集合**：active release；保留期内 ready/retired release；queued/running build 的 `source_build_id`/parent dependency pin；未结束 eval run 冻结的 release；QA 在途最长时长+安全窗口内可能持有的 release；尚未过期的 upload intent 和 Job/artifact 引用。clone/copy 前在 PG 事务中登记 `kb_index_build_dependencies(child_build_id,source_build_id,status='pinned')`，源 build 必须 ready；完成、失败、drain 后将 pin 置 released。GC 标记与删除前均重查根集合/版本，禁止删除仍被 clone 的 namespace 或复用的 Embedding artifact。向量/图对象实际删除使用 tombstone 与可重试 GC Job，不在发布事务中执行。

## 附录 B：实现追踪矩阵

| 需求/不变量 | 设计位置 | 证明它的验收证据 |
|---|---|---|
| 独立 Worker、故障恢复 | §1、§3 | 多 Worker claim/旧 fence/SIGKILL/通知丢失集成测试 |
| 对象与索引一致性 | §2、§4、附录 A | SHA/数量/抽样检索、CAS/回滚/GC 演练 |
| 可插拔 Provider/策略模式 | §5 | Registry/生命周期/每能力正负契约 |
| 无状态单/多集合问答 | §6、§8 | v1 OpenAPI+SSE 快照、RRF/引用/图作用域/兼容回归 |
| GraphRAG/评测/编排保留 | §7 | 图 release 隔离、同链评测、旧配置 round-trip |
| 前端无歧义状态机 | §9 | SSE EOF/Abort/坏帧/任务回查 E2E |
| 安全与全局准入 | §10 | 伪造头/越权/SSRF、Redis 故障与多副本限额测试 |
| 10W/100W 每日完成量可测容量 | §10.2、§13 | 真实额度下 24h 完成量、12/116 稳态、58/579 冲击原始报告和供应商额度/成本 |
| 集群与迁移 | §11、§12 | 真实旧库快照 Alembic 升级、应用/流量回退、跨副本/备份恢复演练 |

## 附录 C：评审记录与未定外部输入

**第一轮**：架构、后端、前端和测试分别核查当前代码、旧 v5 评审稿及上游项目，提出实现级字段、状态、接口、异常和门禁。**第二轮联合拍板**：架构师与后端确认逻辑集合的旧三元组映射、不可变 vector+可选 graph release、PG Job 单一调度、无状态问答、多集合请求快照和不引入 `tenant_id`。**最终闭环**：架构与后端复核配置/存储修订快照、代次/构建、租约重领、短事务验证、GC pin；前端复核 v1/v2 SSE 字段与状态机；测试复核准入顺序、旧链切换与生产回退语义。发现的阻断项均已修订，四方评审无剩余阻断；实施阶段仍须以 §13 的真 PG/对象库/向量库和真实额度压测证据证明。

仍需产品/运维提供的**外部数值输入**：10W/100W 的最终单位、目标供应商 RPM/TPM/模型价格、语料规模与地域、正式 TTFT/完成 SLO、保留期/隐私政策、网关身份来源、生产向量/对象存储采购选型。缺少这些数值不妨碍按本文接口/状态机实现，但不得据此宣布容量验收通过；若“100W”实际指并发或 QPS，必须另立容量 ADR 和预算。所有其他实现选择以本文默认值和 ADR 为准，偏离先更新文档/测试。
