# lite_graph_rag 迁移手册

> 版本：v1.0（与三仓拆分路线图 Phase C/D 同步）
> 适用对象：lite_graph_rag 新仓初始化与 Phase C/D 落地实施人员
> 上游依赖：`lite_llm_studio_sdk`、`lite_data_hub_sdk`（两个 SDK 必须先完成 Phase A、Phase B 并发布到内网 PyPI）

---

## 1. 用途与范围

### 1.1 读者与目标

本手册面向：

- 负责从 `rag_workbench`（archived-v1）拆出业务应用层、独立搭建 `lite_graph_rag` 仓库的工程师；
- 参与 Phase C（功能对齐 archived-v1）和 Phase D（D1 Parent-Child / D2 RAPTOR / D3 Graph RAG）实施的研发；
- 后续需要在 lite_graph_rag 内新增 RAG 业务能力（评估、记忆策略、知识库形态）的维护者。

读完手册应能：

- 一次性 `git clone` + `uv sync` + `docker compose up` 即可拉起完整业务栈（含上游 studio、data_hub 整栈）；
- 找到任何一段功能在本仓的"应该放在哪里、引用哪一个 SDK、对应路线图哪条验收"；
- 在不破坏 SDK 契约的前提下，按 D1 → D2 → D3 顺序补齐 Advanced RAG。

### 1.2 与 Phase C / D 验收的映射

| 路线图条目 | 本手册章节 |
|---|---|
| 路线图 §3 Phase C 目录结构 | §3 完整目录树、§5 Models、§8 Services、§9 Controllers |
| 路线图 §3 Phase C "复用 rag_workbench 文件" | §12 迁移映射表（保留并搬迁） |
| 路线图 §3 Phase C "删除" | §12 迁移映射表（明确删除清单） |
| 路线图 §3 Phase C 核心实现要点 | §7 Clients、§8.4 retrieval/similarity_search 改造、§8.5 KnowledgeBase |
| 路线图 §3 Phase C 验收清单 | §15 本地启动 & 验收 checklist |
| 路线图 §3 Phase D 三子阶段 | §13 Phase D 架构预留 |
| 路线图 §4 跨仓数据流 | §11 跨仓数据流（专章） |
| 路线图 §5 鉴权与 Observability | §7 Clients（VK/Token/X-Request-Id）、§9 Controllers（JWT 鉴权） |

### 1.3 与两个上游 SDK 的版本协议

本仓的所有 LLM/Embedding/Rerank 调用走 `lite_llm_studio_sdk`；所有 Loader/Chunker/Collection/Vector 操作走 `lite_data_hub_sdk`。**两个 SDK 都不暴露 langchain 类型**，本仓自己维护 langchain 适配器（见 §7）。

| SDK | 包名 | 本仓 pin | 兼容契约 |
|---|---|---|---|
| LLM Studio SDK | `lite-llm-studio-sdk` | `~=0.1`（minor 兼容） | OpenAI 兼容 chat/embeddings/rerank；VK 鉴权；流式 SSE；reasoning_content |
| Data Hub SDK | `lite-data-hub-sdk` | `~=0.1`（minor 兼容） | `loaders.parse`、`chunkers.chunk`、`collections.search/upsert`、`ingest.upload/get_job`；Service Token 鉴权 |

任意一方破坏 contract（字段重命名、移除 endpoint）时，本仓的 `clients/{studio,data_hub}.py` 内的 wrapper 必须先升级并落 contract test，再合并业务代码。

### 1.4 三个强约束（贯穿全文）

1. **`langchain` / `langgraph` 限定在本仓应用层。** SDK 层永远只有 `httpx + pydantic`。`services/graph/` 用 `langgraph.StateGraph`；`clients/studio.py` 提供 `ChatStudio(BaseChatModel)` / `StudioEmbeddings(Embeddings)`，让 LangGraph 节点 / 现有 chain 零改造接入。**禁止**在 SDK / 上游 infra 仓引入 langchain。
2. **"删除清单"必须执行。** Resource、LLM/Embedding/Rerank/Loader/Chunker/VectorDB 的 service / controller / vue 页面全部不进本仓——已被 studio 和 data_hub 的 admin UI 取代（见 §12）。
3. **Phase D 只到接口与表设计，不实现业务。** D1/D2/D3 在 §13 给出"函数签名 + 表用法 + UI hook"三层骨架，留 docstring；具体业务实现按子阶段独立串行落地。

---

## 2. 仓初始化

### 2.1 git 远程

```bash
# GitHub 占位（用户 rexlin600）
git init lite_graph_rag
cd lite_graph_rag
git remote add origin git@github.com:rexlin600/lite_graph_rag.git
git branch -M main
```

### 2.2 一键创建目录结构（bash 脚本）

将以下脚本保存为 `scripts/setup/scaffold.sh`，首次初始化时执行一次：

```bash
#!/usr/bin/env bash
# scripts/setup/scaffold.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

# Backend
mkdir -p api/src/{core,models,schemas,clients,services,controller,utils}
mkdir -p api/src/clients
mkdir -p api/src/schemas/{auth,common,chat,qa,knowledge_base,evaluation,prompt,config}
mkdir -p api/src/services/{chat,chat/memory,graph,retrieval,ingest,knowledge_base,evaluation,qa_config,prompt,auth,common}
mkdir -p api/src/controller/{auth,chat,qa,knowledge_base,evaluation,prompt,config}
mkdir -p api/tests/{unit,integration,fixtures}
mkdir -p api/migrations/versions

# Frontend
mkdir -p web/src/{components/{layouts,ui,workflow,kb},composables,pages/{auth,chat,evaluation,configuration,knowledge_base},router,services/{chat,evaluation,configuration,knowledge_base,auth},stores,assets,types}

# Deployment & docs
mkdir -p deploy/{postgres,redis,milvus}
mkdir -p docs/{api,arch}
mkdir -p scripts/{setup,start,stop,backup,check}

echo "[scaffold] done."
```

### 2.3 uv init（后端依赖管理）

```bash
cd api
uv init --package
# 然后用 §4 中的 pyproject.toml 完整覆盖 uv 生成的版本
uv sync
```

### 2.4 npm init（前端）

```bash
cd web
npm init -y
# 然后用 §4 的 package.json 覆盖
npm install
```

---

## 3. 完整目录树

> `[NEW]` 表示新建文件；`[FROM …]` 表示从 rag_workbench 搬迁；`[D 预留]` 表示 Phase D 才有完整实现，Phase C 只需建文件加 docstring。

```
lite_graph_rag/
├── README.md                                                 [NEW]
├── pyproject.toml                                            (root, optional, 可省略)
├── docker-compose.yml                                        [NEW]
├── Dockerfile                                                [NEW]
├── .gitignore                                                [NEW]
├── .env.example                                              [NEW]
│
├── api/
│   ├── pyproject.toml                                        [NEW]
│   ├── .env.example                                          [NEW]
│   ├── alembic.ini                                           [NEW]
│   ├── migrations/                                           [NEW]
│   │   ├── env.py
│   │   └── versions/
│   │       └── 0001_baseline.py
│   ├── src/
│   │   ├── __init__.py
│   │   ├── main.py                                           [FROM api/src/main.py，删除 pipeline/resource/configuration 路由]
│   │   │
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py                                     [FROM api/src/core/config.py，新增 STUDIO_*/DATA_HUB_* env]
│   │   │   ├── database.py                                   [FROM api/src/core/database.py]
│   │   │   ├── logging.py                                    [FROM api/src/core/logging.py]
│   │   │   ├── security.py                                   [FROM api/src/core/security.py]
│   │   │   ├── auth_middleware.py                            [FROM api/src/core/auth_middleware.py]
│   │   │   ├── cache.py                                      [FROM api/src/core/cache.py]
│   │   │   ├── init_data.py                                  [FROM api/src/core/init_data.py，删除 LLM/Embed/Rerank/Loader/Chunker/VectorDB 初始化]
│   │   │   └── runtime_paths.py                              [FROM api/src/core/runtime_paths.py，精简：去掉 LOAD_DIR/CHUNK_DIR/EMBED_DIR]
│   │   │
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── user.py                                       [FROM api/src/models/user.py]
│   │   │   ├── chat_session.py                               [FROM api/src/models/chat_session.py]
│   │   │   ├── message.py                                    [FROM api/src/models/message.py]
│   │   │   ├── message_retrieval_detail.py                   [FROM api/src/models/message_retrieval_detail.py]
│   │   │   ├── prompt_template.py                            [FROM api/src/models/prompt_template.py，仅业务 prompt]
│   │   │   ├── qa_config_defaults.py                         [FROM api/src/models/qa_config_defaults.py]
│   │   │   ├── eval_set.py                                   [FROM api/src/models/eval_set.py]
│   │   │   ├── eval_question.py                              [FROM api/src/models/eval_question.py]
│   │   │   ├── evaluation_run.py                             [FROM api/src/models/evaluation_run.py]
│   │   │   ├── evaluation_result.py                          [FROM api/src/models/evaluation_result.py]
│   │   │   ├── evaluation_task.py                            [FROM api/src/models/evaluation_task.py]
│   │   │   ├── evaluation_baseline.py                        [FROM api/src/models/evaluation_baseline.py]
│   │   │   ├── knowledge_base.py                             [NEW] KB（关联 1+ data_hub collection_id）
│   │   │   ├── pipeline_chunk.py                             [NEW，D 预留] Parent-Child / RAPTOR 父块、摘要树节点
│   │   │   ├── graph_node.py                                 [NEW，D 预留] Graph RAG 节点
│   │   │   └── graph_edge.py                                 [NEW，D 预留] Graph RAG 边
│   │   │
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py                                       [FROM api/src/schemas/auth/]
│   │   │   ├── common/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── page.py                                   [NEW] PaginationParams / PageResult
│   │   │   │   └── error.py                                  [NEW] 统一错误响应
│   │   │   ├── chat/
│   │   │   │   ├── session.py                                [FROM api/src/schemas/chat/req/chat_session_req.py + resp/]
│   │   │   │   ├── message.py                                [FROM api/src/schemas/chat/req/message_req.py + resp/]
│   │   │   │   └── stream_chunk.py                           [FROM api/src/schemas/chat/dto/document_qa_dto.py 中 StreamChunkType 部分]
│   │   │   ├── qa/
│   │   │   │   └── ask.py                                    [FROM api/src/schemas/chat/req/document_qa_req.py + resp/document_qa_resp.py]
│   │   │   ├── knowledge_base/
│   │   │   │   ├── kb.py                                     [NEW]
│   │   │   │   └── kb_collection.py                          [NEW]
│   │   │   ├── evaluation/
│   │   │   │   ├── dataset.py                                [FROM api/src/schemas/evaluation/req/eval_set_req.py]
│   │   │   │   ├── question.py                               [FROM api/src/schemas/evaluation/dto/eval_question_dto.py]
│   │   │   │   ├── run.py                                    [FROM api/src/schemas/evaluation/dto/eval_run_dto.py]
│   │   │   │   └── result.py                                 [FROM api/src/schemas/evaluation/dto/eval_run_dto.py 中 result 部分]
│   │   │   ├── prompt/
│   │   │   │   └── prompt.py                                 [FROM api/src/schemas/configuration/req/prompt_template_*.py]
│   │   │   └── config/
│   │   │       ├── qa_config_defaults.py                     [FROM api/src/schemas/configuration/req/qa_config_defaults_req.py]
│   │   │       ├── memory.py                                 [FROM api/src/schemas/configuration/dto/qa_config_sections_dto.py 中 MemoryConfig]
│   │   │       ├── retrieval.py                              [FROM 同上，RetrievalConfig]
│   │   │       ├── rerank.py                                 [FROM 同上，RerankConfig]
│   │   │       ├── answer.py                                 [FROM 同上，AnswerLLMConfig]
│   │   │       ├── fast_llm.py                               [FROM 同上，FastLLMConfig]
│   │   │       └── query_expansion.py                        [FROM 同上，扩展子段]
│   │   │
│   │   ├── clients/
│   │   │   ├── __init__.py                                   [NEW]
│   │   │   ├── studio.py                                     [NEW] StudioClient 单例 + ChatStudio + StudioEmbeddings
│   │   │   └── data_hub.py                                   [NEW] DataHubClient 单例
│   │   │
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── common/
│   │   │   │   └── base_service.py                           [FROM api/src/services/common/base_service.py]
│   │   │   ├── auth/
│   │   │   │   └── auth_service.py                           [FROM api/src/services/auth/auth_service.py]
│   │   │   ├── chat/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── chat_qa_service.py                        [FROM api/src/services/chat/chat_qa_service.py，删除直连 pipeline 引用]
│   │   │   │   ├── chat_session_service.py                   [FROM api/src/services/chat/chat_session_service.py]
│   │   │   │   ├── chat_task_manager.py                      [FROM api/src/services/chat/chat_task_manager.py]
│   │   │   │   └── memory/
│   │   │   │       ├── __init__.py
│   │   │   │       ├── builder.py                            [FROM api/src/services/chat/memory/builder.py]
│   │   │   │       ├── formatter.py                          [FROM api/src/services/chat/memory/formatter.py]
│   │   │   │       └── summary.py                            [FROM api/src/services/chat/memory/summary.py]
│   │   │   ├── graph/
│   │   │   │   ├── __init__.py                               [FROM api/src/services/graph/__init__.py]
│   │   │   │   ├── state.py                                  [FROM api/src/services/graph/state.py]
│   │   │   │   ├── nodes.py                                  [FROM api/src/services/graph/nodes.py]
│   │   │   │   ├── graph.py                                  [FROM api/src/services/graph/graph.py]
│   │   │   │   └── router.py                                 [FROM api/src/services/graph/router.py]
│   │   │   ├── retrieval/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── similarity_search_service.py              [FROM api/src/services/pipeline/similarity_search_service.py，重写为跨仓编排器]
│   │   │   │   └── graph_expand.py                           [NEW，D3 预留] 图遍历检索
│   │   │   ├── knowledge_base/
│   │   │   │   └── kb_service.py                             [NEW] KB CRUD + saga 跨仓事务
│   │   │   ├── ingest/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── advanced_ingest_service.py                [NEW，D 预留] parent_child / raptor / graph_rag 三入口
│   │   │   │   ├── parent_child.py                           [NEW，D1 预留]
│   │   │   │   ├── raptor.py                                 [NEW，D2 预留]
│   │   │   │   └── graph_rag.py                              [NEW，D3 预留]
│   │   │   ├── evaluation/
│   │   │   │   ├── __init__.py                               [FROM api/src/services/evaluation/__init__.py]
│   │   │   │   ├── evaluation_service.py                     [FROM api/src/services/evaluation/evaluation_service.py]
│   │   │   │   ├── eval_set_service.py                       [FROM api/src/services/evaluation/eval_set_service.py]
│   │   │   │   ├── eval_judge_service.py                     [FROM api/src/services/evaluation/eval_judge_service.py，底层 LLM 改走 studio]
│   │   │   │   └── eval_metrics_service.py                   [FROM api/src/services/evaluation/eval_metrics_service.py]
│   │   │   ├── qa_config/
│   │   │   │   ├── qa_config_defaults_service.py             [FROM api/src/services/configuration/qa_config_defaults_service.py]
│   │   │   │   └── qa_config_resolver.py                     [FROM api/src/services/configuration/qa_config_resolver.py，剔除 LLMConfig/EmbeddingModel ORM 依赖]
│   │   │   └── prompt/
│   │   │       └── prompt_template_service.py                [FROM api/src/services/configuration/prompt_template_manage_service.py，仅业务 prompt]
│   │   │
│   │   ├── controller/
│   │   │   ├── __init__.py
│   │   │   ├── auth/
│   │   │   │   └── auth_api.py                               [FROM api/src/controller/auth/auth_api.py]
│   │   │   ├── chat/
│   │   │   │   ├── sessions_api.py                           [FROM api/src/controller/chat/chat_api.py，会话 + 消息相关 endpoint]
│   │   │   │   └── messages_api.py                           [FROM api/src/controller/chat/document_qa_api.py，SSE 流式]
│   │   │   ├── qa/
│   │   │   │   └── qa_api.py                                 [NEW] 单轮 ask
│   │   │   ├── knowledge_base/
│   │   │   │   └── kb_api.py                                 [NEW]
│   │   │   ├── evaluation/
│   │   │   │   ├── dataset_api.py                            [FROM api/src/controller/evaluation/eval_set_api.py，数据集相关]
│   │   │   │   ├── question_api.py                           [FROM api/src/controller/evaluation/eval_set_api.py，题目相关]
│   │   │   │   ├── run_api.py                                [FROM api/src/controller/evaluation/evaluation_api.py，run + start]
│   │   │   │   └── result_api.py                             [FROM api/src/controller/evaluation/evaluation_api.py，结果相关]
│   │   │   ├── prompt/
│   │   │   │   └── prompt_api.py                             [FROM api/src/controller/configuration/prompt_template_manage_api.py]
│   │   │   └── config/
│   │   │       └── qa_config_defaults_api.py                 [FROM api/src/controller/configuration/qa_config_defaults_api.py]
│   │   │
│   │   └── utils/
│   │       ├── __init__.py
│   │       ├── tokenizer_utils.py                            [FROM api/src/utils/tokenizer_utils.py]
│   │       └── http_retry.py                                 [NEW] 通用重试 + circuit breaker（clients/ 共用）
│   │
│   └── tests/
│       ├── conftest.py                                       [FROM api/tests/conftest.py，删除 pipeline/resource fixture]
│       ├── fixtures/
│       │   ├── studio_mock.py                                [NEW] StudioClient mock fixture
│       │   └── data_hub_mock.py                              [NEW] DataHubClient mock fixture
│       ├── unit/
│       │   ├── test_chat_qa_service.py                       [FROM api/tests/services/chat/]
│       │   ├── test_memory_builder.py                        [FROM api/tests/services/chat/test_memory_builder.py]
│       │   ├── test_graph_nodes.py                           [FROM api/tests/services/graph/]
│       │   ├── test_similarity_search.py                     [NEW，覆盖跨仓编排]
│       │   ├── test_kb_service.py                            [NEW]
│       │   └── test_qa_config_resolver.py                    [FROM api/tests/services/configuration/]
│       └── integration/
│           ├── test_chat_api.py                              [FROM api/tests/controller/chat/]
│           ├── test_qa_stream_api.py                         [FROM api/tests/controller/chat/]
│           ├── test_kb_api.py                                [NEW]
│           └── test_eval_api.py                              [FROM api/tests/controller/evaluation/]
│
├── web/
│   ├── package.json                                          [NEW]
│   ├── vite.config.ts                                        [NEW]
│   ├── tailwind.config.js                                    [NEW]
│   ├── postcss.config.js                                     [NEW]
│   ├── tsconfig.json                                         [NEW]
│   ├── index.html                                            [NEW]
│   ├── public/
│   └── src/
│       ├── main.ts                                           [NEW]
│       ├── App.vue                                           [FROM web/src/App.vue]
│       ├── router/
│       │   └── index.ts                                      [NEW，删除 pipeline / resource / configuration(infra) 路由]
│       ├── services/
│       │   ├── axios.ts                                      [FROM web/src/services/axios.ts]
│       │   ├── chat/
│       │   │   ├── chatApi.ts                                [FROM web/src/services/chat/chatApi.ts]
│       │   │   └── documentQAApi.ts                          [FROM web/src/services/chat/documentQAApi.ts]
│       │   ├── evaluation/
│       │   │   ├── evalSetApi.ts                             [FROM web/src/services/evaluation/evalSetApi.ts]
│       │   │   └── evaluationApi.ts                          [FROM web/src/services/evaluation/evaluationApi.ts]
│       │   ├── configuration/
│       │   │   ├── qaConfigApi.ts                            [FROM web/src/services/configuration/qaConfigApi.ts]
│       │   │   ├── promptTemplateApi.ts                      [FROM web/src/services/configuration/promptTemplateApi.ts]
│       │   │   └── ragGraphApi.ts                            [FROM web/src/services/configuration/ragGraphApi.ts]
│       │   ├── knowledge_base/
│       │   │   └── kbApi.ts                                  [NEW]
│       │   └── auth/
│       │       └── authApi.ts                                [FROM web/src/services/auth/]
│       ├── stores/
│       │   ├── qaSessionStore.ts                             [FROM web/src/stores/qaSessionStore.ts]
│       │   ├── user.ts                                       [FROM web/src/stores/user.ts]
│       │   └── kbStore.ts                                    [NEW] 当前选中 KB
│       ├── composables/
│       │   ├── useDocumentQAConversation.ts                  [FROM web/src/composables/useDocumentQAConversation.ts]
│       │   ├── useIncrementalMarkdown.ts                     [FROM web/src/composables/useIncrementalMarkdown.ts]
│       │   └── useToast.ts                                   [FROM web/src/composables/useToast.ts]
│       ├── components/
│       │   ├── layouts/                                      [FROM web/src/components/layouts/]
│       │   ├── ui/                                           [FROM web/src/components/ui/]
│       │   ├── workflow/
│       │   │   ├── DocumentRetrievalStreamItem.vue           [FROM web/src/components/workflow/]
│       │   │   ├── DocumentRetrievalAnswerItem.vue           [FROM web/src/components/workflow/]
│       │   │   └── ChatMessage.vue                           [FROM web/src/components/workflow/]
│       │   └── kb/
│       │       └── KbSelector.vue                            [NEW] 在 chat 页选 KB（跳转 data_hub admin）
│       └── pages/
│           ├── auth/
│           │   ├── Login.vue                                 [FROM web/src/pages/auth/Login.vue]
│           │   └── Register.vue                              [FROM web/src/pages/auth/Register.vue]
│           ├── chat/
│           │   ├── DocumentRetrieval.vue                     [FROM web/src/pages/chat/DocumentRetrieval.vue，3000+ 行，按 §10 section 整改]
│           │   ├── FeedbackStats.vue                         [FROM web/src/pages/chat/FeedbackStats.vue]
│           │   └── RagFlowPage.vue                           [FROM web/src/pages/chat/RagFlowPage.vue]
│           ├── evaluation/
│           │   ├── EvalHistory.vue                           [FROM web/src/pages/evaluation/EvalHistory.vue]
│           │   └── EvalSetManager.vue                        [FROM web/src/pages/evaluation/EvalSetManager.vue]
│           ├── configuration/
│           │   ├── PromptTemplateManage.vue                  [FROM web/src/pages/configuration/PromptTemplateManage.vue]
│           │   └── QAConfigDefaults.vue                      [FROM web/src/pages/configuration/QAConfigDefaults.vue]
│           └── knowledge_base/
│               └── KnowledgeBaseManage.vue                   [NEW] KB CRUD + collection 选择器
│
├── deploy/
│   ├── postgres/
│   │   └── init.sql                                          [NEW] 创建 rag_db + 用户 + 授权
│   ├── redis/
│   │   └── redis.conf                                        [NEW，可省略]
│   └── milvus/                                               [NEW，可选；通常由 lite_data_hub 仓直接管理]
│
├── docs/
│   ├── api/                                                  [NEW]
│   └── arch/                                                 [NEW，可选放架构图]
│
└── scripts/
    ├── setup/
    │   ├── install.sh                                        [NEW，可选 PyTorch 安装；本仓默认不需要]
    │   └── scaffold.sh                                       [NEW]
    ├── start/
    │   ├── start.sh                                          [NEW]
    │   └── start.bat                                         [NEW]
    ├── stop/
    │   └── stop.sh                                           [NEW]
    ├── backup/
    │   └── backup_db.sh                                      [NEW]
    └── check/
        └── check.sh                                          [NEW]
```

---

## 4. 基线文件完整可粘贴内容

### 4.1 `api/pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=61.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "lite-graph-rag-api"
version = "0.1.0"
description = "lite_graph_rag — RAG 业务应用层（chat / KB / eval / Advanced RAG）"
readme = "README.md"
requires-python = ">=3.10,<3.13"
license = { text = "MIT" }
authors = [{ name = "lite_graph_rag Team" }]

dependencies = [
    # Web
    "fastapi==0.104.1",
    "uvicorn[standard]==0.24.0",
    "python-multipart==0.0.6",
    "pydantic>=2.7.0",
    "python-dotenv>=1.0.1",
    "email-validator>=2.1.0",

    # DB
    "sqlmodel>=0.0.14",
    "sqlalchemy>=2.0.0",
    "asyncpg>=0.28.0",
    "psycopg2-binary>=2.9.0",
    "alembic>=1.13.0",

    # Auth
    "passlib[bcrypt]>=1.7.4",
    "python-jose[cryptography]>=3.3.0",
    "redis>=5.0.0",

    # HTTP / 序列化
    "httpx>=0.27.0",
    "orjson>=3.9.15",

    # 编排（应用层独占）
    "langchain-core>=0.3.0,<1.0.0",
    "langgraph>=1.2.0,<2.0.0",
    "langchain-text-splitters>=0.3.0",   # D1 / D2 文本切分工具

    # 评估
    "ragas>=0.4.3,<0.5",
    "rouge-chinese>=1.0.3",
    "nltk>=3.8.0",

    # 上游 SDK（pin minor 兼容版本）
    "lite-llm-studio-sdk~=0.1",
    "lite-data-hub-sdk~=0.1",
]

[project.optional-dependencies]
graph-rag = [
    # D2 RAPTOR：聚类
    "scikit-learn>=1.4.0,<2.0",
    "numpy>=1.24.0,<2.0",
    # D3 Graph RAG：可选 Neo4j driver
    "neo4j>=5.20.0",
]

dev = [
    "pytest>=7.0.0",
    "pytest-asyncio>=0.21.0",
    "pytest-cov>=4.1.0",
    "anyio>=3.7.1",
    "httpx>=0.24.0,<0.28.0",
    "respx>=0.21.0",           # 用于 mock httpx 调用（SDK 单测）
    "black>=23.0.0",
    "ruff>=0.4.0",
    "mypy>=1.0.0",
]

[tool.setuptools]
packages = ["src"]

[tool.black]
line-length = 100
target-version = ["py310", "py311", "py312"]

[tool.ruff]
line-length = 100
target-version = "py310"
select = ["E", "W", "F", "I", "B", "C4"]
ignore = ["E501", "B008"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
python_files = "test_*.py"
```

### 4.2 `.gitignore`

```gitignore
# Python
__pycache__/
*.py[cod]
*.egg-info/
.venv/
.uv/
.mypy_cache/
.pytest_cache/
.ruff_cache/
.coverage
htmlcov/

# Env
.env
.env.*
!.env.example

# Logs / runtime
logs/
*.log
runtime/
data/

# Frontend
node_modules/
dist/
.vite/
*.local

# IDE
.idea/
.vscode/
.DS_Store

# Docker
docker-compose.override.yml
```

### 4.3 `.env.example`（**含 §7 两个 SDK 必备变量**）

```env
# ── 基础 ────────────────────────────────────────────────────────
APP_NAME=lite_graph_rag                           # 应用名（日志/响应中展示）
DEBUG=false                                       # true=uvicorn reload + DEBUG 日志
LOG_LEVEL=INFO                                    # DEBUG/INFO/WARNING/ERROR
HOST=0.0.0.0
PORT=8000

# ── PostgreSQL（独立 database：rag_db）────────────────────────
DB_HOST=localhost                                 # PG 主机
DB_PORT=5432                                      # PG 端口
DB_USER=rag_user                                  # rag_db 专属用户（最小权限）
DB_PASSWORD=                                      # rag_user 密码；本地可空
DB_NAME=rag_db                                    # 三仓共用 PG 实例，本仓只能访问 rag_db
DB_POOL_SIZE=5                                    # 连接池大小
DB_MAX_OVERFLOW=10                                # 溢出连接上限
DB_POOL_TIMEOUT=30                                # 等待连接超时（秒）
DB_POOL_RECYCLE=3600                              # 连接回收周期（秒）
DB_ECHO=false                                     # 是否打印 SQL（仅 debug）

# ── Redis（auth token 黑名单 + 限流）───────────────────────────
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=                                   # 可空
REDIS_MAX_CONNECTIONS=200

# ── JWT ─────────────────────────────────────────────────────────
JWT_SECRET_KEY=                                   # 必填；缺失会启动失败（沿用 rag_workbench 行为）
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=120
JWT_REFRESH_THRESHOLD_MINUTES=5

# ── 鉴权白名单（沿用 rag_workbench 模式）──────────────────────
AUTH_EXEMPT_PATHS=/health,/docs,/openapi.json,/api/v1/auth/login,/api/v1/auth/register
ROLE_USER_API_WHITELIST=/api/v1/chat/*,/api/v1/qa/*,/api/v1/knowledge-bases/*,/api/v1/prompts,/api/v1/config/qa-defaults

# ── lite_llm_studio SDK ────────────────────────────────────────
STUDIO_BASE_URL=http://localhost:8200             # studio HTTP 入口
STUDIO_VK=                                        # 必填；rag 持有的 Virtual Key（studio admin 颁发）
STUDIO_TIMEOUT_SEC=60                             # 单次调用超时
STUDIO_MAX_RETRIES=3                              # 网络失败重试次数
STUDIO_CIRCUIT_FAILURE_THRESHOLD=5                # circuit breaker 触发阈值（连续失败数）
STUDIO_CIRCUIT_RESET_SEC=30                       # circuit breaker 半开恢复间隔（秒）

# ── lite_data_hub SDK ──────────────────────────────────────────
DATA_HUB_BASE_URL=http://localhost:8100           # data_hub HTTP 入口
DATA_HUB_SERVICE_TOKEN=                           # 必填；rag 进程访问 data_hub 的 Service Token
DATA_HUB_TIMEOUT_SEC=120                          # 含 ingest 大文件场景，给宽松超时
DATA_HUB_MAX_RETRIES=3
DATA_HUB_CIRCUIT_FAILURE_THRESHOLD=5
DATA_HUB_CIRCUIT_RESET_SEC=30

# ── QA 配置缓存 ─────────────────────────────────────────────────
QA_CONFIG_CACHE_TTL=30                            # ResolvedQAConfig TTL 缓存秒数（沿用）

# ── 记忆模块 ─────────────────────────────────────────────────────
MEMORY_EMBED_TIMEOUT=30                           # 记忆相关性向量化超时

# ── CORS ────────────────────────────────────────────────────────
CORS_ORIGINS=http://localhost:9999,http://127.0.0.1:9999
```

### 4.4 `README.md`

```markdown
# lite_graph_rag

RAG 业务应用层（chat / KB / eval / Advanced RAG）。属三仓架构中的"应用线"。

依赖：
- [lite_llm_studio](https://github.com/rexlin600/lite_llm_studio)（提供 LLM / Embedding / Rerank）
- [lite_data_hub](https://github.com/rexlin600/lite_data_hub)（提供 Loader / Chunker / Vector / Collection）

## 快速开始

```bash
git clone git@github.com:rexlin600/lite_graph_rag.git
cd lite_graph_rag
cp .env.example .env  # 至少填 JWT_SECRET_KEY、STUDIO_VK、DATA_HUB_SERVICE_TOKEN
docker compose up -d
```

更多见 `docs/`。
```

### 4.5 `Dockerfile`

```dockerfile
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 安装 uv
RUN pip install --no-cache-dir uv

# 优先复制依赖描述，利用层缓存
COPY api/pyproject.toml api/uv.lock* /app/api/
WORKDIR /app/api
RUN uv sync --frozen --no-dev

# 复制源码
COPY api/src /app/api/src

ENV PYTHONPATH=/app/api
EXPOSE 8000

CMD ["uv", "run", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 4.6 `docker-compose.yml`

```yaml
version: "3.9"

services:
  postgres:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: rag_db
      POSTGRES_USER: rag_user
      POSTGRES_PASSWORD: rag_pwd
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./deploy/postgres/init.sql:/docker-entrypoint-initdb.d/init.sql:ro
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "rag_user", "-d", "rag_db"]
      interval: 5s
      timeout: 3s
      retries: 10

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    ports:
      - "6379:6379"

  api:
    build: .
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
    env_file: .env
    environment:
      DB_HOST: postgres
      REDIS_HOST: redis
    ports:
      - "8000:8000"

  web:
    build:
      context: ./web
      dockerfile: ../deploy/web.Dockerfile
    restart: unless-stopped
    ports:
      - "9999:80"
    depends_on:
      - api

volumes:
  postgres_data:
```

> 生产环境需要把 studio (8200) 与 data_hub (8100) 也加进同一 compose 网络；本地开发若 studio / data_hub 独立启动则保留对应 BASE_URL 即可。

### 4.7 `api/src/main.py`

```python
"""
lite_graph_rag 后端入口
"""
from __future__ import annotations

import json
import os
import uuid
import warnings
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask as _BackgroundTask

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
warnings.filterwarnings("ignore", category=UserWarning)

from src.core.auth_middleware import AuthMiddleware
from src.core.config import (
    API_V1_PREFIX,
    APP_NAME,
    APP_VERSION,
    CORS_ORIGINS,
    DEBUG,
    HOST,
    PORT,
)
from src.core.database import check_db_connection, close_database, init_db
from src.core.logging import configure_third_party_loggers, request_id_var, setup_logger

# 触发所有 model 注册，确保 init_db 能 create_all
import src.models  # noqa: F401

logger = setup_logger(__name__)


class CustomJSONResponse(JSONResponse):
    """允许 NaN/Infinity；中文不转义。"""

    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=True,
            separators=(",", ":"),
        ).encode("utf-8")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_third_party_loggers()

    if os.getenv("TESTING") != "true":
        try:
            if await check_db_connection(retry=2, timeout=5.0):
                await init_db()
                logger.info("[启动] 数据库连接 + 表校验完成")
            else:
                logger.warning("[启动] 数据库连接失败 部分功能不可用")
        except Exception as exc:
            logger.error("[启动] 启动过程异常 错误=%s", exc, exc_info=True)

        # 初始化 client 单例（提前打通连接，便于早发现配置错误）
        from src.clients.studio import get_studio_client
        from src.clients.data_hub import get_data_hub_client
        get_studio_client()
        get_data_hub_client()
        logger.info("[启动] StudioClient / DataHubClient 单例已就绪")

    yield

    try:
        await close_database()
    except Exception as exc:
        logger.error("[关闭] 关闭数据库连接池失败 错误=%s", exc)

    try:
        from src.core.cache import get_redis
        await get_redis().aclose()
        logger.info("[关闭] Redis 连接已关闭")
    except Exception as exc:
        logger.error("[关闭] 关闭 Redis 失败 错误=%s", exc)


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="lite_graph_rag — RAG 业务应用层",
    default_response_class=CustomJSONResponse,
    lifespan=lifespan,
)


@app.middleware("http")
async def _request_id_middleware(request: Request, call_next):
    """生成 8-char hex request_id，注入 contextvar；响应头回写 X-Request-ID。"""
    incoming = request.headers.get("X-Request-ID")
    req_id = incoming or str(uuid.uuid4())[:8]
    token = request_id_var.set(req_id)

    try:
        response = await call_next(request)
    except Exception:
        request_id_var.reset(token)
        raise

    response.headers["X-Request-ID"] = req_id
    existing_bg = response.background

    async def _cleanup():
        request_id_var.reset(token)
        if existing_bg is not None:
            await existing_bg()

    response.background = _BackgroundTask(_cleanup)
    return response


app.add_middleware(AuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Access-Token", "X-Request-ID"],
)

# ── 路由注册 ──────────────────────────────────────────────────
from src.controller.auth import auth_api
from src.controller.chat import sessions_api, messages_api
from src.controller.qa import qa_api
from src.controller.knowledge_base import kb_api
from src.controller.evaluation import dataset_api, question_api, run_api, result_api
from src.controller.prompt import prompt_api
from src.controller.config import qa_config_defaults_api

app.include_router(auth_api.router, prefix=API_V1_PREFIX)
app.include_router(sessions_api.router, prefix=API_V1_PREFIX)
app.include_router(messages_api.router, prefix=API_V1_PREFIX)
app.include_router(qa_api.router, prefix=API_V1_PREFIX)
app.include_router(kb_api.router, prefix=API_V1_PREFIX)
app.include_router(dataset_api.router, prefix=API_V1_PREFIX)
app.include_router(question_api.router, prefix=API_V1_PREFIX)
app.include_router(run_api.router, prefix=API_V1_PREFIX)
app.include_router(result_api.router, prefix=API_V1_PREFIX)
app.include_router(prompt_api.router, prefix=API_V1_PREFIX)
app.include_router(qa_config_defaults_api.router, prefix=API_V1_PREFIX)


@app.get("/")
async def root():
    return {"app": APP_NAME, "version": APP_VERSION, "docs": "/docs", "api_prefix": API_V1_PREFIX}


@app.get("/health")
async def health():
    ok = await check_db_connection()
    return {"status": "healthy" if ok else "unhealthy", "database": "connected" if ok else "disconnected"}


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, reload=DEBUG)
```

### 4.8 `api/src/core/config.py`（Pydantic-friendly，env-driven）

```python
"""
应用配置（从 .env 读取，启动期严格校验关键变量缺失即拒绝运行）。
"""
from __future__ import annotations

import logging as _logging
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

API_DIR = Path(__file__).resolve().parent.parent.parent
BASE_DIR = API_DIR.parent

env_file = API_DIR / ".env"
if env_file.exists():
    load_dotenv(env_file)
else:
    _logging.warning("未找到环境变量文件 %s，请从 .env.example 复制", env_file)


def _split(value: str) -> List[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


# ── 基础 ─────────────────────────────────────────────────
APP_NAME = os.getenv("APP_NAME", "lite_graph_rag")
APP_VERSION = "0.1.0"
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
API_V1_PREFIX = "/api/v1"
CORS_ORIGINS = _split(os.getenv("CORS_ORIGINS", "http://localhost:9999"))

# ── DB ───────────────────────────────────────────────────
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_USER = os.getenv("DB_USER", "rag_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "rag_db")

if DB_PASSWORD:
    DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
else:
    DATABASE_URL = f"postgresql+asyncpg://{DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", "30"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "3600"))
DB_ECHO = os.getenv("DB_ECHO", "false").lower() == "true"

# ── Redis ────────────────────────────────────────────────
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", "200"))

# ── JWT（缺失直接拒启）─────────────────────────────────
_jwt = os.getenv("JWT_SECRET_KEY")
if not _jwt:
    raise RuntimeError("Missing JWT_SECRET_KEY in .env")
JWT_SECRET_KEY = _jwt
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "120"))
JWT_REFRESH_THRESHOLD_MINUTES = int(os.getenv("JWT_REFRESH_THRESHOLD_MINUTES", "5"))

# ── 鉴权白名单 ──────────────────────────────────────────
_auth_exempt = os.getenv("AUTH_EXEMPT_PATHS")
_user_whitelist = os.getenv("ROLE_USER_API_WHITELIST")
if not _auth_exempt or not _user_whitelist:
    raise RuntimeError("Missing AUTH_EXEMPT_PATHS / ROLE_USER_API_WHITELIST in .env")
AUTH_EXEMPT_PATHS = _split(_auth_exempt)
ROLE_USER_API_WHITELIST = _split(_user_whitelist)

# ── Studio SDK ──────────────────────────────────────────
STUDIO_BASE_URL = os.getenv("STUDIO_BASE_URL", "http://localhost:8200")
STUDIO_VK = os.getenv("STUDIO_VK")
if not STUDIO_VK:
    raise RuntimeError("Missing STUDIO_VK in .env — refusing to start without LLM Studio Virtual Key")
STUDIO_TIMEOUT_SEC = float(os.getenv("STUDIO_TIMEOUT_SEC", "60"))
STUDIO_MAX_RETRIES = int(os.getenv("STUDIO_MAX_RETRIES", "3"))
STUDIO_CIRCUIT_FAILURE_THRESHOLD = int(os.getenv("STUDIO_CIRCUIT_FAILURE_THRESHOLD", "5"))
STUDIO_CIRCUIT_RESET_SEC = float(os.getenv("STUDIO_CIRCUIT_RESET_SEC", "30"))

# ── Data Hub SDK ────────────────────────────────────────
DATA_HUB_BASE_URL = os.getenv("DATA_HUB_BASE_URL", "http://localhost:8100")
DATA_HUB_SERVICE_TOKEN = os.getenv("DATA_HUB_SERVICE_TOKEN")
if not DATA_HUB_SERVICE_TOKEN:
    raise RuntimeError("Missing DATA_HUB_SERVICE_TOKEN in .env — refusing to start without Data Hub Service Token")
DATA_HUB_TIMEOUT_SEC = float(os.getenv("DATA_HUB_TIMEOUT_SEC", "120"))
DATA_HUB_MAX_RETRIES = int(os.getenv("DATA_HUB_MAX_RETRIES", "3"))
DATA_HUB_CIRCUIT_FAILURE_THRESHOLD = int(os.getenv("DATA_HUB_CIRCUIT_FAILURE_THRESHOLD", "5"))
DATA_HUB_CIRCUIT_RESET_SEC = float(os.getenv("DATA_HUB_CIRCUIT_RESET_SEC", "30"))

# ── QA / Memory ─────────────────────────────────────────
QA_CONFIG_CACHE_TTL = int(os.getenv("QA_CONFIG_CACHE_TTL", "30"))
MEMORY_EMBED_TIMEOUT = float(os.getenv("MEMORY_EMBED_TIMEOUT", "30"))
```

### 4.9 `api/src/core/database.py`

直接照搬 rag_workbench 的 `api/src/core/database.py`（见 §3 标注 `[FROM …]`）。改动点：删除 `_sync_engine` 相关代码（应用层全异步，sync engine 在 rag_workbench 是给 pipeline 同步服务用的，本仓不再需要）。

### 4.10 `api/src/core/logging.py`

照搬 rag_workbench `core/logging.py`。**保持 `_RequestIdFilter` 和 `request_id_var` 接口签名不变**，clients 出站请求会依赖该 contextvar 自动透传 X-Request-Id。

### 4.11 `api/src/core/security.py`

照搬 rag_workbench `core/security.py`（JWT encode/decode + bcrypt）。

### 4.12 `api/src/core/auth_middleware.py`

照搬 rag_workbench `core/auth_middleware.py`。校验项：

- `Authorization: Bearer <jwt>`
- Redis 黑名单（key `auth:token:{sha256(token)}`）
- 用户存在 + 软删除过滤
- 角色 `user` 仅放行 `ROLE_USER_API_WHITELIST`
- 临期 5 分钟内自动签发新 token，写 `X-Access-Token` 响应头

### 4.13 `api/src/core/cache.py`

照搬 rag_workbench `core/cache.py`（Redis 单例工厂 + `aclose`）。
**遵循 CLAUDE.md 约束**：所有 hash 写入用 `HSET key field value` 单字段形式；不依赖 `redis-py` 多字段 `HSET(mapping=...)`。

### 4.14 `api/src/core/init_data.py`

照搬 rag_workbench `core/init_data.py`，**只保留**：

- 默认 admin 用户（`account=admin`，密码从 env `INIT_ADMIN_PASSWORD` 读取，默认 `admin123` 但启动时强提示需修改）
- 默认 `prompt_template`（业务 prompt，仅 `template_type ∈ {1, 2, 8}` 即 rag/rewrite/qa）
- 默认 `qa_config_defaults`（一行 `is_active=True` 的"默认配置"，answer_llm_config 等 JSONB 字段填空，等用户在 QAConfigDefaults.vue 内绑定 studio 的 model 后再 PATCH）

**删除**：所有 LLMConfig / EmbeddingModel / RerankConfig / DocumentLoader / ChunkingStrategy / VectorDatabase 的种子数据初始化（这些表本仓不存在）。

### 4.15 `api/src/core/runtime_paths.py`

照搬 rag_workbench，**精简**：删除 `LOAD_DIR / CHUNK_DIR / EMBED_DIR / COLLECTION_META_DIR / ORIGINAL_DOCUMENT_DIR / STORE_LOG_DIR / SCRIPT_LOG_DIR / TOKENIZER_CACHE_ROOT` 等只用于 pipeline 的目录；保留 `DATA_ROOT / CACHE_ROOT / LOG_ROOT / LOG_DIR / DB_DIR / TEMP_DIR`。

### 4.16 `web/package.json`

```json
{
  "name": "lite-graph-rag-web",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vue-tsc --noEmit && vite build",
    "preview": "vite preview",
    "lint": "eslint . --ext .vue,.ts,.tsx"
  },
  "dependencies": {
    "vue": "^3.4.0",
    "vue-router": "^4.3.0",
    "pinia": "^2.1.0",
    "axios": "^1.7.0",
    "@codemirror/lang-json": "^6.0.1",
    "codemirror": "^6.0.1",
    "eventsource-parser": "^1.1.2",
    "marked": "^12.0.0",
    "dayjs": "^1.11.10"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.0.4",
    "vite": "^5.2.0",
    "vue-tsc": "^2.0.0",
    "typescript": "^5.4.0",
    "tailwindcss": "^3.4.0",
    "postcss": "^8.4.0",
    "autoprefixer": "^10.4.0",
    "@types/node": "^20.10.0",
    "eslint": "^9.0.0",
    "eslint-plugin-vue": "^9.20.0"
  }
}
```

### 4.17 `web/vite.config.ts`

```typescript
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'node:path'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    plugins: [vue()],
    resolve: {
      alias: { '@': path.resolve(__dirname, 'src') },
    },
    server: {
      host: '0.0.0.0',
      port: 9999,
      proxy: {
        '/api': {
          target: env.VITE_API_BASE || 'http://localhost:8000',
          changeOrigin: true,
        },
      },
    },
  }
})
```

### 4.18 `web/tailwind.config.js`

```javascript
/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './index.html',
    './src/**/*.{vue,js,ts,jsx,tsx}',
  ],
  theme: { extend: {} },
  plugins: [],
}
```

### 4.19 `web/postcss.config.js`

```javascript
export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
}
```

### 4.20 `web/tsconfig.json`

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "strict": true,
    "jsx": "preserve",
    "sourceMap": true,
    "resolveJsonModule": true,
    "esModuleInterop": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "skipLibCheck": true,
    "isolatedModules": true,
    "baseUrl": ".",
    "paths": { "@/*": ["src/*"] }
  },
  "include": ["src/**/*", "src/**/*.vue"]
}
```

### 4.21 `web/index.html`

```html
<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>lite_graph_rag</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
```

### 4.22 `web/src/main.ts`

```typescript
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './assets/main.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
```

### 4.23 `web/src/router/index.ts`

```typescript
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useUserStore } from '@/stores/user'

const routes: RouteRecordRaw[] = [
  { path: '/login', component: () => import('@/pages/auth/Login.vue'), meta: { public: true } },
  { path: '/register', component: () => import('@/pages/auth/Register.vue'), meta: { public: true } },

  // ── 业务主入口（chat 是首屏）─────────────────────────────
  { path: '/', redirect: '/chat' },
  { path: '/chat', component: () => import('@/pages/chat/DocumentRetrieval.vue') },
  { path: '/chat/feedback', component: () => import('@/pages/chat/FeedbackStats.vue') },

  // ── 知识库（NEW）─────────────────────────────────────────
  { path: '/knowledge-bases', component: () => import('@/pages/knowledge_base/KnowledgeBaseManage.vue') },

  // ── 评估 ─────────────────────────────────────────────────
  { path: '/evaluation/history', component: () => import('@/pages/evaluation/EvalHistory.vue') },
  { path: '/evaluation/sets', component: () => import('@/pages/evaluation/EvalSetManager.vue') },

  // ── 业务配置（只保留 prompt + QA defaults）────────────────
  { path: '/configuration/prompts', component: () => import('@/pages/configuration/PromptTemplateManage.vue') },
  { path: '/configuration/qa-defaults', component: () => import('@/pages/configuration/QAConfigDefaults.vue') },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const store = useUserStore()
  if (to.meta?.public) return true
  if (!store.token) return { path: '/login', query: { redirect: to.fullPath } }
  return true
})

export default router
```

### 4.24 `web/src/services/axios.ts`

照搬 rag_workbench `web/src/services/axios.ts`，保留：

- baseURL `/api/v1`
- 请求拦截器自动注入 `Authorization: Bearer <token>`
- 响应拦截器：401 → 跳 `/login`；读取 `X-Access-Token` 自动更新 store；读取 `X-Request-ID` 写入 store 便于调试面板展示
- 错误统一封装为 `{ code, message, detail }`

---

## 5. Models（完整 SQLModel）

> 所有模型继承 `SoftDeleteMixin`（即包含 `deleted_flag` 字段）；所有 BigInt PK；所有时间戳带 server_default。

### 5.1 搬迁模型（与 rag_workbench 完全一致，无字段改动）

- `user.py` —— `User(id, account, password_hash, role, nickname, avatar_url, email, deleted_flag, created_at, updated_at)`
- `chat_session.py` —— `ChatSession(id, user_id, title, summary, metadata_json JSONB, deleted_flag, ...)`
- `message.py` —— `Message(id, session_id, client_message_id, role, content, thought_content, rating, total_tokens, retrieval_refs JSONB, statistics_data JSONB, deleted_flag, ...)`
- `message_retrieval_detail.py` —— `MessageRetrievalDetail(id, message_id, doc_id, title, raw_content, score, deleted_flag, ...)`
- `prompt_template.py` —— `PromptTemplate(id, template_code, template_name, template_type, language, version, system_prompt, user_prompt_template, variables JSONB, ..., is_enabled, deleted_flag)`
  **本仓只保留业务 prompt**：`template_type ∈ {1 rag查询, 2 查询重写, 5 摘要, 6 查询扩展, 8 问答, 10 答案精炼}`。模型侧 prompt（PromptTemplate type 用于 LLM provider 系统提示）归 studio 仓。
- `qa_config_defaults.py` —— `QAConfigDefaults(id, name, description, answer_llm_config JSONB, evaluation_llm_config JSONB, fast_llm_config JSONB, retrieval_config JSONB, memory_config JSONB, is_active, deleted_flag, ...)`
- `eval_set.py` —— `EvalSet(id, name, description, deleted_flag, ...)`
- `eval_question.py` —— `EvalQuestion(id, eval_set_id, category, question, expected_keywords, reference_answer, dedupe_key, difficulty, source, notes, relevant_doc_ids, deleted_flag, ...)`
- `evaluation_run.py` —— 整段照搬，含 RAGAS avg_* 字段（`avg_answer_relevance`、`avg_faithfulness`、`avg_context_precision`、`avg_context_recall`）。**字段 `collection_name` 含义升级**：原指 vector collection 名，本仓改为指 `KnowledgeBase.id`（或冗余 KB.name），文档侧 ER 图需同步更新。
- `evaluation_result.py` —— 整段照搬，逐题指标。
- `evaluation_task.py` —— 整段照搬（任务编排）。
- `evaluation_baseline.py` —— 整段照搬。

### 5.2 新增模型

#### 5.2.1 `knowledge_base.py`

```python
"""
KnowledgeBase：业务"知识库"概念
一个 KB 关联 1+ 个 data_hub.collection_id，承载业务侧的访问权限 / 名称 / 检索默认参数。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel, Text


class KnowledgeBase(SQLModel, table=True):
    __tablename__ = "knowledge_bases"

    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    name: str = Field(max_length=200, index=True)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    owner_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    # 关联的 data_hub collection id 列表（字符串，因 data_hub 用 UUID/snowflake）
    collection_ids: List[str] = Field(default_factory=list, sa_column=Column(JSONB, nullable=False))
    # KB 级默认配置：retrieval 偏好、是否启用 RAPTOR/Parent-Child 等
    settings: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(),
                         onupdate=func.current_timestamp(), nullable=False),
    )
```

#### 5.2.2 `pipeline_chunk.py`（Phase D 预留）

```python
"""
PipelineChunk：D1 Parent-Child / D2 RAPTOR 共用的本地块表
- level=0 表示叶子（向量库里的子块），parent_chunk_id 指向父块
- level>0 表示聚合摘要节点（RAPTOR 树）
- datahub_chunk_id：data_hub 端对应 chunk 的 ID（叶子节点有；摘要节点可选）
- vector_ref：data_hub collection 中该项的向量索引 ID（便于回查）

Phase C 建表即可，业务方法见 services/ingest/parent_child.py 与 raptor.py（均为 stub）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, Integer, TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel, Text


class PipelineChunk(SQLModel, table=True):
    __tablename__ = "pipeline_chunks"

    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    kb_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    parent_chunk_id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("pipeline_chunks.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    level: int = Field(default=0, sa_column=Column(Integer, nullable=False, index=True))
    text: str = Field(sa_column=Column(Text, nullable=False))
    metadata_json: Dict[str, Any] = Field(default_factory=dict, sa_column=Column("metadata", JSONB, nullable=False))
    datahub_chunk_id: Optional[str] = Field(default=None, max_length=128, index=True)
    vector_ref: Optional[str] = Field(default=None, max_length=128)
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(),
                         onupdate=func.current_timestamp(), nullable=False),
    )
```

#### 5.2.3 `graph_node.py`（Phase D3 预留）

```python
"""
GraphNode：Graph RAG 实体节点
Phase C 建表，Phase D3 才填业务。可选切换 Neo4j 时此表降级为快照/索引。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, String, TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class GraphNode(SQLModel, table=True):
    __tablename__ = "graph_nodes"

    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    kb_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    type: str = Field(sa_column=Column(String(64), nullable=False, index=True))  # e.g. person/org/concept
    name: str = Field(sa_column=Column(String(255), nullable=False, index=True))
    properties: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(),
                         onupdate=func.current_timestamp(), nullable=False),
    )
```

#### 5.2.4 `graph_edge.py`（Phase D3 预留）

```python
"""
GraphEdge：Graph RAG 关系边
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, String, TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class GraphEdge(SQLModel, table=True):
    __tablename__ = "graph_edges"

    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    kb_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    src_node_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    dst_node_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    relation: str = Field(sa_column=Column(String(128), nullable=False, index=True))
    properties: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(),
                         onupdate=func.current_timestamp(), nullable=False),
    )
```

---

## 6. Schemas（Pydantic v2）

> 全部使用 Pydantic v2（`model_validate`、`model_dump`、`ConfigDict`）。命名按"目的"分文件（req/resp/dto 不再单独分目录，而是按业务域聚合）。

### 6.1 `schemas/chat/session.py`

```python
"""会话相关 schema"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ChatSessionCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)


class ChatSessionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    summary: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class ChatSessionInfo(BaseModel):
    id: int
    user_id: int
    title: str
    summary: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ChatSessionListResponse(BaseModel):
    items: List[ChatSessionInfo]
    total: int
```

### 6.2 `schemas/chat/message.py`

```python
"""消息相关 schema（搬迁自 rag_workbench schemas/chat/req|resp/message_*.py）"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class MessageCreate(BaseModel):
    role: str
    content: str
    client_message_id: Optional[str] = Field(default=None, max_length=64)
    thought_content: Optional[str] = None
    total_tokens: int = 0
    retrieval_refs: List[Dict[str, Any]] = Field(default_factory=list)
    statistics_data: Dict[str, Any] = Field(default_factory=dict)


class MessagePairCreate(BaseModel):
    user: MessageCreate
    assistant: MessageCreate


class RatingUpdate(BaseModel):
    rating: Optional[bool] = None


class MessageInfo(BaseModel):
    id: int
    session_id: int
    role: str
    content: str
    thought_content: Optional[str] = None
    rating: Optional[bool] = None
    total_tokens: int = 0
    retrieval_refs: List[Dict[str, Any]] = Field(default_factory=list)
    statistics_data: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class MessageListResponse(BaseModel):
    items: List[MessageInfo]
    total: int
    has_more: bool = False
    next_before_id: Optional[int] = None


class MessageRetrievalDetailInfo(BaseModel):
    id: int
    doc_id: Optional[str] = None
    title: Optional[str] = None
    raw_content: Optional[str] = None
    score: Optional[float] = None
```

### 6.3 `schemas/chat/stream_chunk.py`

```python
"""SSE chunk 协议（搬迁自 rag_workbench schemas/chat/dto/document_qa_dto.py 中 StreamChunkType + StreamChunk）"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel


class StreamChunkType(str, Enum):
    NODE_PROGRESS = "node_progress"   # LangGraph 节点进度
    SEARCH_RESULT = "search_result"
    REASONING_CHUNK = "reasoning_chunk"
    ANSWER_CHUNK = "answer_chunk"
    DONE = "done"
    ERROR = "error"


class StreamChunk(BaseModel):
    type: StreamChunkType | str
    content: Optional[str] = None
    data: Optional[Any] = None
    error: Optional[str] = None
    stats: Optional[Any] = None
```

### 6.4 `schemas/qa/ask.py`

```python
"""
QA 请求 / 响应：包含单轮 ask（无 session）与多轮（带 session_id）。
搬迁自 rag_workbench schemas/chat/req/document_qa_req.py + resp/document_qa_resp.py
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DocumentQARequest(BaseModel):
    # 业务标识
    kb_id: Optional[int] = Field(default=None, description="知识库 id；与 collection_name 二选一")
    collection_name: Optional[str] = Field(default=None, description="直接指定 data_hub collection（高级用法）")

    # 多轮
    session_id: Optional[int] = None

    # 用户输入
    question: str = Field(..., min_length=1)

    # 检索覆盖（可选）
    top_k: Optional[int] = None
    threshold: Optional[float] = None
    filter_expression: Optional[str] = None
    metric_type: Optional[str] = None

    # 模型覆盖（可选）
    embedding_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    dimension: Optional[int] = None

    # 评估场景标记（answer LLM 切换为 evaluation_llm）
    scenario: Optional[str] = Field(default=None, description="evaluation 时使用评估专用 LLM")


class EffectiveContextItem(BaseModel):
    doc_ref: str
    doc_id: Optional[str] = None
    score: Optional[float] = None
    content_preview: Optional[str] = None


class PromptUsed(BaseModel):
    system_prompt: str
    user_prompt: str


class DocumentQAStats(BaseModel):
    search_time: float = 0.0
    rerank_time: Optional[float] = None
    reasoning_time: Optional[float] = None
    generation_time: float = 0.0
    total_time: float = 0.0
    search_tokens: Optional[int] = None
    rerank_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    # 查询重写
    original_query: Optional[str] = None
    retrieval_query: Optional[str] = None
    rewrite_applied: bool = False

    # 查询扩展
    query_expansion_applied: Optional[bool] = None
    expansion_query_count: Optional[int] = None

    # 记忆
    memory_relevance_mode: Optional[str] = None
    memory_related_injected: Optional[int] = None
    memory_summary_preview: Optional[str] = None
    memory_used: Optional[bool] = None
    memory_reason: Optional[str] = None
    memory_recent_turns_preview: Optional[List[Dict[str, Any]]] = None

    # 兜底
    early_reason: Optional[str] = None


class DocumentQAResult(BaseModel):
    search_results: Optional[Any] = None
    answer: str
    effective_contexts: List[EffectiveContextItem] = Field(default_factory=list)
    memory_context_used: Optional[str] = None
    reasoning_content: Optional[str] = None
    prompt_used: PromptUsed
    stats: DocumentQAStats


class DocumentQAResponse(BaseModel):
    success: bool
    message: str
    data: DocumentQAResult
```

### 6.5 `schemas/knowledge_base/kb.py`

```python
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    collection_ids: List[str] = Field(default_factory=list, description="data_hub collection_id 列表")
    settings: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = None
    collection_ids: Optional[List[str]] = None
    settings: Optional[Dict[str, Any]] = None


class KnowledgeBaseInfo(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    owner_id: int
    collection_ids: List[str] = Field(default_factory=list)
    settings: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class KnowledgeBaseListResponse(BaseModel):
    items: List[KnowledgeBaseInfo]
    total: int
```

### 6.6 `schemas/knowledge_base/kb_collection.py`

```python
"""
KB 与 data_hub collection 联动 schema。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class CollectionSummary(BaseModel):
    """从 data_hub list_collections 返回的精简信息（透传给前端选择器使用）"""
    id: str
    name: str
    document_count: int = 0
    chunk_count: int = 0
    embedding_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    dimension: Optional[int] = None


class KbCollectionBindRequest(BaseModel):
    collection_ids: List[str]


class KbCollectionBindResponse(BaseModel):
    kb_id: int
    bound: List[str]
    unbound: List[str]
    failed: List[Dict[str, Any]] = []
```

### 6.7 `schemas/evaluation/{dataset,question,run,result}.py`

直接搬迁 rag_workbench `schemas/evaluation/dto/eval_set_dto.py`、`eval_question_dto.py`、`eval_run_dto.py`，按目的拆四个文件。**保持字段完全一致**（含 RAGAS avg_*、`judge_enabled`、`judge_llm_config_id`），但：

- `EvaluationRunCreate.collection_name` 文档注释改为"KB 名称（保留命名一致性以兼容老数据）"
- 新增可选 `kb_id` 字段

### 6.8 `schemas/prompt/prompt.py`

直接搬迁 `schemas/configuration/req/prompt_template_*.py`，保留 `PromptTemplateCreate / Update / Info` 三件套；过滤 `template_type ∈ {1, 2, 5, 6, 8, 10}` 的业务子集（其他归 studio）。

### 6.9 `schemas/config/qa_config_defaults.py` + 子段

`qa_config_defaults.py`：

```python
"""QA 默认配置请求 / 响应"""
from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from .answer import AnswerLLMConfig
from .fast_llm import FastLLMConfig
from .memory import MemoryConfig
from .retrieval import RetrievalConfig


class QAConfigDefaultsPayload(BaseModel):
    name: str = "默认配置"
    description: Optional[str] = None
    answer_llm_config: AnswerLLMConfig
    evaluation_llm_config: AnswerLLMConfig
    fast_llm_config: FastLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig


class QAConfigDefaultsInfo(QAConfigDefaultsPayload):
    id: int
    is_active: bool
```

`memory.py`：

```python
from __future__ import annotations

from pydantic import BaseModel, Field


class MemoryConfig(BaseModel):
    enabled: bool = True
    recent_turns: int = Field(default=5, ge=1, le=50)
    related_top_n: int = Field(default=3, ge=0, le=20)
    scan_limit_turns: int = Field(default=20, ge=1, le=200)
    denoise_enabled: bool = True
    dedup_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    relevance_min_score: float = Field(default=0.3, ge=0.0, le=1.0)

    # 全 session 扫描（拉满历史）
    session_history_scan_enabled: bool = False
    session_history_max_messages: int = Field(default=10000, ge=1, le=100000)
```

`retrieval.py`：

```python
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class RetrievalConfig(BaseModel):
    top_k: int = Field(default=10, ge=1, le=100)
    retrieve_n: Optional[int] = Field(default=20, description="启用 rerank 时召回上限")
    similarity_threshold: Optional[float] = None
    threshold_type: str = "similarity"
    enable_rerank: bool = False
    enable_bm25: bool = False
    rerank_model_id: Optional[int] = Field(default=None, description="对应 studio /admin/rerank-configs 记录 id")
    rerank_top_n: int = Field(default=10, ge=1, le=100)
    rerank_threshold: Optional[float] = None

    # 查询扩展
    query_expansion_enabled: bool = False
    query_expansion_count: int = Field(default=3, ge=1, le=8)
```

`rerank.py` / `answer.py` / `fast_llm.py` / `query_expansion.py`：照搬 rag_workbench `schemas/configuration/dto/qa_config_sections_dto.py` 中对应 class，注释字段含义即可。`AnswerLLMConfig.llm_config_id` 字段含义改为"对应 studio /admin/llm-configs 记录 id"。

### 6.10 `schemas/auth.py`

照搬 rag_workbench `schemas/auth/req|resp/*`：`LoginRequest`、`RegisterRequest`、`LoginResponse(token, user)`、`UserInfo`。

### 6.11 `schemas/common/page.py` + `error.py`

```python
# page.py
from pydantic import BaseModel, Field

class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=500)

# error.py
from pydantic import BaseModel
from typing import Optional, Any

class ErrorResponse(BaseModel):
    code: str = "INTERNAL_ERROR"
    message: str
    detail: Optional[Any] = None
```

---

## 7. Clients —— 与两个 infra 仓的桥梁

> **核心约束**：本仓所有对 LLM / Embedding / Rerank 的调用走 `clients/studio.py`，所有对文档/向量的调用走 `clients/data_hub.py`。**禁止**在 services/* 里直接 import 任何 provider SDK。SDK 调用都从 contextvar 透传 X-Request-Id，所有失败走重试 + circuit breaker（失败次数阈值见 §4.3 env）。

### 7.1 `api/src/utils/http_retry.py`（通用工具）

```python
"""
通用 HTTP 重试 + 简单 circuit breaker。
- retry：指数退避（0.5s → 1s → 2s）；只重试网络错误与 5xx；4xx 直接抛
- circuit：连续失败 N 次后 OPEN，T 秒后 HALF_OPEN（首个调用成功即 CLOSE）
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Awaitable, Callable, TypeVar

import httpx

from src.core.logging import setup_logger

logger = setup_logger(__name__)

T = TypeVar("T")


@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    reset_seconds: float = 30.0
    _failures: int = 0
    _state: str = "CLOSED"  # CLOSED / OPEN / HALF_OPEN
    _opened_at: float = 0.0

    def before_call(self) -> None:
        if self._state == "OPEN":
            if time.monotonic() - self._opened_at >= self.reset_seconds:
                self._state = "HALF_OPEN"
            else:
                raise RuntimeError("circuit breaker OPEN — upstream temporarily disabled")

    def on_success(self) -> None:
        self._failures = 0
        self._state = "CLOSED"

    def on_failure(self) -> None:
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self._state = "OPEN"
            self._opened_at = time.monotonic()
            logger.warning("[circuit] OPEN — failure_count=%d", self._failures)


async def with_retry(
    fn: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 3,
    breaker: CircuitBreaker | None = None,
    label: str = "upstream",
) -> T:
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        if breaker is not None:
            breaker.before_call()
        try:
            result = await fn()
            if breaker is not None:
                breaker.on_success()
            return result
        except httpx.HTTPStatusError as exc:
            # 4xx 不重试，直接抛
            if 400 <= exc.response.status_code < 500:
                raise
            last_exc = exc
        except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as exc:
            last_exc = exc
        except Exception as exc:
            last_exc = exc
            raise
        if breaker is not None:
            breaker.on_failure()
        backoff = 0.5 * (2 ** attempt)
        logger.warning("[%s] 第 %d 次失败，%.1fs 后重试 错误=%s", label, attempt + 1, backoff, last_exc)
        await asyncio.sleep(backoff)
    raise RuntimeError(f"[{label}] 重试 {max_retries} 次后仍失败：{last_exc}") from last_exc
```

### 7.2 `api/src/clients/studio.py`

```python
"""
lite_llm_studio 客户端封装：
- 全局单例 StudioClient（注入 VK + 重试 + circuit breaker）
- LangChain 适配器 ChatStudio / StudioEmbeddings：让 LangGraph 节点零改造接入
- 所有出站请求自动透传 X-Request-Id（从 request_id_var 取）

约束：禁止把 langchain 类型暴露到 SDK 入参（SDK 只接受 dict / pydantic 模型）。
"""
from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any, AsyncIterator, Dict, List, Optional

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from lite_llm_studio_sdk import StudioClient as _SdkStudioClient

from src.core.config import (
    STUDIO_BASE_URL,
    STUDIO_CIRCUIT_FAILURE_THRESHOLD,
    STUDIO_CIRCUIT_RESET_SEC,
    STUDIO_MAX_RETRIES,
    STUDIO_TIMEOUT_SEC,
    STUDIO_VK,
)
from src.core.logging import request_id_var, setup_logger
from src.utils.http_retry import CircuitBreaker, with_retry

logger = setup_logger(__name__)


class StudioClient:
    """对 SDK 的二次封装：重试 + circuit breaker + X-Request-Id 透传。"""

    def __init__(self) -> None:
        self._sdk = _SdkStudioClient(
            base_url=STUDIO_BASE_URL,
            api_key=STUDIO_VK,
            timeout=STUDIO_TIMEOUT_SEC,
        )
        self._breaker = CircuitBreaker(
            failure_threshold=STUDIO_CIRCUIT_FAILURE_THRESHOLD,
            reset_seconds=STUDIO_CIRCUIT_RESET_SEC,
        )

    # ── 私有 helper ──────────────────────────────────────────
    def _extra_headers(self) -> Dict[str, str]:
        rid = request_id_var.get()
        return {"X-Request-Id": rid} if rid and rid != "-" else {}

    # ── Chat ───────────────────────────────────────────────
    async def chat_completion(
        self,
        *,
        model: str,
        messages: List[Dict[str, Any]],
        stream: bool = False,
        **params: Any,
    ) -> Any:
        """非流式 / 流式 chat completion。stream=True 返回 AsyncIterator。"""
        async def _do():
            return await self._sdk.chat.completions.create(
                model=model,
                messages=messages,
                stream=stream,
                extra_headers=self._extra_headers(),
                **params,
            )
        return await with_retry(_do, max_retries=STUDIO_MAX_RETRIES, breaker=self._breaker, label="studio.chat")

    async def chat_completion_stream(
        self,
        *,
        model: str,
        messages: List[Dict[str, Any]],
        **params: Any,
    ) -> AsyncIterator[Dict[str, Any]]:
        """流式 chat completion（包装为 async generator）。"""
        ait = await self.chat_completion(model=model, messages=messages, stream=True, **params)
        async for chunk in ait:
            yield chunk

    # ── Embeddings ─────────────────────────────────────────
    async def embed(self, *, model: str, input: List[str], dimensions: Optional[int] = None) -> List[List[float]]:
        async def _do():
            resp = await self._sdk.embeddings.create(
                model=model,
                input=input,
                dimensions=dimensions,
                extra_headers=self._extra_headers(),
            )
            return [d.embedding for d in resp.data]
        return await with_retry(_do, max_retries=STUDIO_MAX_RETRIES, breaker=self._breaker, label="studio.embed")

    # ── Rerank ─────────────────────────────────────────────
    async def rerank(
        self,
        *,
        model: str,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None,
    ) -> Dict[str, Any]:
        async def _do():
            return await self._sdk.rerank.create(
                model=model,
                query=query,
                documents=documents,
                top_n=top_n,
                extra_headers=self._extra_headers(),
            )
        return await with_retry(_do, max_retries=STUDIO_MAX_RETRIES, breaker=self._breaker, label="studio.rerank")


@lru_cache(maxsize=1)
def get_studio_client() -> StudioClient:
    """全局单例。lifespan 启动时调用一次完成首次连接打通。"""
    return StudioClient()


# ─────────────────────────────────────────────────────────────
# LangChain 适配器：让 LangGraph 节点与现有 chain 零改造接入
# ─────────────────────────────────────────────────────────────
class ChatStudio(BaseChatModel):
    """把 StudioClient 包装成 LangChain BaseChatModel。
    LangGraph 节点直接 `model.ainvoke(messages)` 即可，无需感知 SDK。"""

    model_name: str
    temperature: float = 0.0
    max_tokens: Optional[int] = None
    extra_params: Dict[str, Any] = {}

    @property
    def _llm_type(self) -> str:
        return "studio"

    def _generate(self, *args, **kwargs) -> ChatResult:  # 同步路径不支持（应用层全异步）
        raise NotImplementedError("ChatStudio is async-only; use _agenerate / ainvoke")

    async def _agenerate(self, messages: List[BaseMessage], stop=None, **kwargs) -> ChatResult:
        client = get_studio_client()
        sdk_messages = _to_sdk_messages(messages)
        resp = await client.chat_completion(
            model=self.model_name,
            messages=sdk_messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            **{**self.extra_params, **kwargs},
        )
        # SDK 返回兼容 OpenAI 的 ChatCompletion 对象
        text = resp.choices[0].message.content or ""
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


class StudioEmbeddings(Embeddings):
    """把 StudioClient 包装成 LangChain Embeddings。"""

    def __init__(self, model: str, dimension: Optional[int] = None) -> None:
        self.model = model
        self.dimension = dimension

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return asyncio.run(self.aembed_documents(texts))

    def embed_query(self, text: str) -> List[float]:
        return asyncio.run(self.aembed_query(text))

    async def aembed_documents(self, texts: List[str]) -> List[List[float]]:
        client = get_studio_client()
        return await client.embed(model=self.model, input=texts, dimensions=self.dimension)

    async def aembed_query(self, text: str) -> List[float]:
        vecs = await self.aembed_documents([text])
        return vecs[0]


def _to_sdk_messages(messages: List[BaseMessage]) -> List[Dict[str, Any]]:
    """将 LangChain Message 转为 SDK 期望的 OpenAI 风格 dict。"""
    role_map = {SystemMessage: "system", HumanMessage: "user", AIMessage: "assistant"}
    out: List[Dict[str, Any]] = []
    for m in messages:
        role = role_map.get(type(m), "user")
        out.append({"role": role, "content": m.content})
    return out
```

### 7.3 `api/src/clients/data_hub.py`

```python
"""
lite_data_hub 客户端封装：
- 全局单例 DataHubClient（注入 Service Token + 重试 + circuit breaker）
- 所有出站请求自动透传 X-Request-Id
- 仅暴露 primitive 操作 + ingest job；不暴露任何 langchain 类型

KB 创建走 saga（在 kb_service.py 内）；本类只提供原子调用。
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, List, Optional

from lite_data_hub_sdk import DataHubClient as _SdkDataHubClient

from src.core.config import (
    DATA_HUB_BASE_URL,
    DATA_HUB_CIRCUIT_FAILURE_THRESHOLD,
    DATA_HUB_CIRCUIT_RESET_SEC,
    DATA_HUB_MAX_RETRIES,
    DATA_HUB_SERVICE_TOKEN,
    DATA_HUB_TIMEOUT_SEC,
)
from src.core.logging import request_id_var, setup_logger
from src.utils.http_retry import CircuitBreaker, with_retry

logger = setup_logger(__name__)


class DataHubClient:
    def __init__(self) -> None:
        self._sdk = _SdkDataHubClient(
            base_url=DATA_HUB_BASE_URL,
            service_token=DATA_HUB_SERVICE_TOKEN,
            timeout=DATA_HUB_TIMEOUT_SEC,
        )
        self._breaker = CircuitBreaker(
            failure_threshold=DATA_HUB_CIRCUIT_FAILURE_THRESHOLD,
            reset_seconds=DATA_HUB_CIRCUIT_RESET_SEC,
        )

    def _headers(self) -> Dict[str, str]:
        rid = request_id_var.get()
        return {"X-Request-Id": rid} if rid and rid != "-" else {}

    # ── Collections ──────────────────────────────────────
    async def list_collections(self) -> List[Dict[str, Any]]:
        async def _do():
            return await self._sdk.collections.list(extra_headers=self._headers())
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.collections.list")

    async def get_collection(self, collection_id: str) -> Dict[str, Any]:
        async def _do():
            return await self._sdk.collections.get(collection_id, extra_headers=self._headers())
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.collections.get")

    async def create_collection(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        async def _do():
            return await self._sdk.collections.create(payload, extra_headers=self._headers())
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.collections.create")

    async def delete_collection(self, collection_id: str) -> Dict[str, Any]:
        """Saga 补偿用。"""
        async def _do():
            return await self._sdk.collections.delete(collection_id, extra_headers=self._headers())
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.collections.delete")

    async def search(
        self,
        *,
        collection_id: str,
        query_vector: List[float],
        top_k: int,
        filter: Optional[str] = None,
        metric_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """data_hub /v1/collections/{id}/search —— 只做 dense + 可选 filter，
        BM25 / RRF / rerank 由本仓 retrieval/similarity_search 编排。"""
        async def _do():
            return await self._sdk.collections.search(
                collection_id=collection_id,
                query_vector=query_vector,
                top_k=top_k,
                filter=filter,
                metric_type=metric_type,
                extra_headers=self._headers(),
            )
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.search")

    async def upsert(self, *, collection_id: str, items: List[Dict[str, Any]], idempotency_key: Optional[str] = None) -> Dict[str, Any]:
        async def _do():
            headers = self._headers()
            if idempotency_key:
                headers["Idempotency-Key"] = idempotency_key
            return await self._sdk.collections.upsert(
                collection_id=collection_id,
                items=items,
                extra_headers=headers,
            )
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.upsert")

    # ── Loaders / Chunkers（primitive，供 advanced_ingest 使用）─
    async def parse(self, *, loader: str, file: Any, file_name: Optional[str] = None) -> Dict[str, Any]:
        async def _do():
            return await self._sdk.loaders.parse(
                loader=loader,
                file=file,
                file_name=file_name,
                extra_headers=self._headers(),
            )
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.parse")

    async def chunk(self, *, chunker: str, text: str, **params: Any) -> List[Dict[str, Any]]:
        async def _do():
            resp = await self._sdk.chunkers.chunk(
                chunker=chunker,
                text=text,
                extra_headers=self._headers(),
                **params,
            )
            return resp.get("chunks", [])
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.chunk")

    # ── Ingest 高层一站式 ─────────────────────────────────
    async def ingest_upload(
        self,
        *,
        file: Any,
        collection_id: str,
        loader: str,
        chunker: str,
        embedder_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        """触发异步 ingest job，返回 {job_id, status}。轮询用 get_ingest_job。"""
        async def _do():
            return await self._sdk.ingest.upload(
                file=file,
                collection_id=collection_id,
                loader=loader,
                chunker=chunker,
                embedder_ref=embedder_ref,
                extra_headers=self._headers(),
            )
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.ingest.upload")

    async def get_ingest_job(self, job_id: str) -> Dict[str, Any]:
        async def _do():
            return await self._sdk.ingest.get_job(job_id, extra_headers=self._headers())
        return await with_retry(_do, max_retries=DATA_HUB_MAX_RETRIES, breaker=self._breaker, label="data_hub.ingest.get_job")


@lru_cache(maxsize=1)
def get_data_hub_client() -> DataHubClient:
    return DataHubClient()
```

---

## 8. Services（接口骨架）

> 全部 `async`；所有跨仓调用必须经过 §7 clients；所有 DB 模型继承 `SoftDeleteMixin`；公共 helper 写在 `services/common/base_service.py`。

### 8.1 `services/common/base_service.py`

照搬 rag_workbench 的 `services/common/base_service.py`：

- `BaseService(session: AsyncSession)`：持 session、统一 logger。
- `SoftDeleteMixin`：`filter_not_deleted(stmt, Model)` 链式过滤；`soft_delete(instance)`。

### 8.2 `services/auth/auth_service.py`

照搬 rag_workbench `services/auth/auth_service.py`，方法 stub：

```python
class AuthService(BaseService):
    async def register(self, payload: RegisterRequest) -> UserInfo: ...
    async def login(self, payload: LoginRequest) -> LoginResponse: ...
    async def logout(self, token: str) -> bool: ...
    async def me(self, user_id: int) -> UserInfo: ...
```

### 8.3 `services/chat/chat_qa_service.py`（核心编排器，搬迁 + 微改造）

```python
"""
知识问答核心编排器：意图分类 → 记忆构建 → 查询重写/扩展 → 检索 → 答案生成（流式 / 非流式）。

与 archived-v1 相比的改造点：
1. LLM 调用全部走 clients/studio.py（不再直接 import services/pipeline/engine/llm/）
2. 检索调用走 services/retrieval/similarity_search_service.py（其内部已重写为编排器）
3. _classify_intent / _rewrite_query / _expand_query / _build_prompts / _call_llm / _call_llm_stream
   方法签名保持不变，body 改为通过 StudioClient 调用 chat / embeddings
4. LangGraph 编排 services/graph/* 不动；只是把 nodes 内部的 LLM 调用换成 StudioClient

迁移来源：api/src/services/chat/chat_qa_service.py（2086 行，整体搬迁）
"""

class DocumentQAService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.search_service = SimilaritySearchService(session)
        self.studio = get_studio_client()

    async def qa(self, request: DocumentQARequest) -> Dict[str, Any]:
        """非流式 RAG 完整流程，返回 {answer, search_results, effective_contexts, stats, ...}"""
        ...

    async def qa_stream(self, request: DocumentQARequest) -> AsyncGenerator[StreamChunk, None]:
        """流式输出，SSE 分块；chunk 类型见 schemas/chat/stream_chunk.py"""
        ...

    # ── 内部 helper（搬迁，body 内 LLM 调用替换为 self.studio.*）──────
    async def _prepare_qa_context_graph(self, request) -> _QAContext: ...
    async def _prepare_qa_context_graph_stream(self, request) -> AsyncGenerator[dict, None]: ...
    async def _classify_intent(self, question, fast_llm, params) -> str: ...
    async def _rewrite_query(self, question, memory_ctx, fast_llm, params, fast_llm_config, user_preferences=None) -> str: ...
    async def _expand_query(self, query, expansion_count, fast_llm, params) -> List[str]: ...
    @staticmethod
    def _merge_expansion_results(all_result_lists, top_k, rrf_k=60) -> List: ...
    def _build_search_request(self, request, retrieval_config, query_text, rerank_model) -> SimilaritySearchRequest: ...
    def _build_prompts(self, question, search_results, prompt_template, llm_config, llm_parameters, memory_ctx, memory_tokens) -> Tuple[str, str, List[EffectiveContextItem], Optional[str]]: ...

    async def _call_llm(self, system_prompt, user_prompt, llm_cfg, params, stream=False, **kwargs):
        """统一非流式 LLM 调用，封装 self.studio.chat_completion；返回值字段对齐原 LLMRunnable 结果。"""
        ...

    async def _call_llm_stream(self, system_prompt, user_prompt, llm_cfg, params, **kwargs):
        """流式 LLM 调用 async generator；yield StreamChunkType.REASONING / TOKEN / USAGE / ERROR"""
        ...

    async def _load_session_preferences(self, session_id: int) -> List[str]: ...
    async def _update_session_preferences(self, session_id: int, question: str) -> None: ...
```

**保留**：4-rule denoise、SequenceMatcher dedup、relevance 选择、session 全扫描、查询扩展去重、RRF 合并、`_is_valid_rewrite` 5 个 guard、`_build_stats` 统一 stats 构造、`_build_prompts` 中 token 预算 + tiktoken 缓存 + 末尾精确裁剪逻辑、`_contains_reasoning_markers` 兜底告警。

**删除**：所有 `from src.services.pipeline.engine.llm import ...`、`from src.services.pipeline.engine.embedding import ...`、`from src.services.pipeline.engine.rerank import ...`。

### 8.4 `services/chat/chat_session_service.py`

```python
"""
会话 + 消息持久化。
迁移来源：api/src/services/chat/chat_session_service.py（754 行）

API 表面（接口签名 100% 保留）：
"""

class ChatService(BaseService):
    async def create_session(self, user_id: int, title: Optional[str] = None) -> ChatSessionInfo: ...
    async def list_sessions(self, user_id: int, page: int, page_size: int) -> Tuple[List[ChatSessionInfo], int]: ...
    async def update_session(self, user_id: int, session_id: int, title=None, summary=None, metadata=None) -> Optional[ChatSessionInfo]: ...
    async def delete_session(self, user_id: int, session_id: int) -> bool:
        """软删，级联软删消息"""
        ...

    async def get_messages(self, user_id, session_id, page, page_size, before_id=None) -> Tuple[List[MessageInfo], int, bool, Optional[int]]:
        """游标分页（before_id 优先）"""
        ...

    async def append_message_pair(self, user_id, session_id, user_msg: Dict, assistant_msg: Dict) -> bool:
        """原子写入 user + assistant 一对消息 + retrieval_details；首次写入触发 auto-title 生成"""
        ...

    async def append_message(self, user_id, session_id, payload: Dict) -> Optional[MessageInfo]: ...
    async def update_message_rating(self, user_id, session_id, message_id, rating: Optional[bool]) -> bool: ...
    async def get_retrieval_details(self, user_id, session_id, message_id) -> List[MessageRetrievalDetailInfo]: ...
    async def list_questions(self, user_id, session_id, page_size, before_id=None) -> Tuple[List[Dict], int, bool, Optional[int]]: ...

    # 内部
    def _persist_retrieval_details(self, message_id: int, assistant_msg: Dict) -> None: ...
    def _build_auto_title(self, question: str) -> str: ...
    async def _maybe_update_summary(self, session_id: int) -> None:
        """触发 memory.summary.generate_summary（异步），更新 ChatSession.summary"""
        ...
```

### 8.5 `services/chat/chat_task_manager.py`

```python
"""
后台 QA 任务管理（用于 archived-v1 的"任务模式"问答，前端可断线重连查进度）。
迁移来源：api/src/services/chat/chat_task_manager.py（241 行）
"""

class QATaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


class QATaskManager:
    async def create_task(self, request: DocumentQARequest) -> str: ...
    async def get_task(self, task_id: str) -> Dict[str, Any]: ...
    async def cancel_task(self, task_id: str) -> bool: ...


def create_bg_task(coro) -> asyncio.Task: ...
async def run_background_qa_task(task_id: str, request: DocumentQARequest) -> None: ...
```

### 8.6 `services/chat/memory/`

#### `builder.py`

```python
"""
记忆构建：4-rule denoise → SequenceMatcher dedup → relevance 选择 → token 计数。
迁移来源：api/src/services/chat/memory/builder.py（593 行）

关键约定（与 archived-v1 一致）：
- 4-rule denoise：低价值词表 + 模式串 + 双短句无实质 + 合并短句无实质
  规则 3/4 使用"总词字符数"（CJK + ASCII word char）≥ 4 判定"有实质"，
  保留 "退款吗？" / "支持" 等短而有意义的中文意图
- dedup：Q 权 0.7 + A 权 0.3，SequenceMatcher 联合相似度 ≥ dedup_threshold 视为重复
- relevance：批量 embed（embed_fn 走 SimilaritySearchService.create_embed_fn）→ numpy 矩阵 cosine；
  embed_fn 不可用时回落 SequenceMatcher.quick_ratio()
- full_scan：跳过 O(n²) dedup（最多 10k 消息），强制走词重叠 Dice
"""

class MemoryBuilder(BaseService):
    async def load_context_for_rewrite(self, session_id, memory_config, current_question="", embed_fn=None) -> Tuple[Optional[str], List[Dict], str]:
        """Phase 1（重写前）：摘要 + 去噪去重轮次，用于查询重写"""
        ...

    async def build(self, session_id, memory_config, answer_llm, current_question="", embed_fn=None, preloaded=None, question_label="当前问题") -> Tuple[str, Dict]:
        """Phase 2（重写后）：用最终 query 做相关性评分，构建注入 LLM 的最终记忆"""
        ...

    # 内部
    async def _load_related_top_n(self, session_id, top_n, scan_limit_turns, dedup_threshold, current_question, full_scan=False) -> Tuple[List[Dict], int, int, str]: ...
    async def _apply_relevance(self, denoised_turns, top_n, current_question, relevance_min_score, dedup_threshold, embed_fn, quiet=False, full_scan=False) -> Tuple[List[Dict], str, Optional[float]]: ...
    async def _apply_summary_relevance(self, summary, current_question, relevance_min_score, embed_fn, quiet=False) -> Tuple[Optional[str], Optional[float], str]: ...

    @staticmethod
    def _is_low_value_turn(q: str, a: str) -> bool: ...
    @staticmethod
    def _turn_similarity(turn_a: Dict, turn_b: Dict) -> float: ...
```

#### `formatter.py`

```python
"""
将摘要 + 历史轮次拼成给 LLM prompt 注入的字符串。
迁移来源：api/src/services/chat/memory/formatter.py（42 行）
"""

def format_memory_context(summary: Optional[str], turns: List[Tuple[str, str]]) -> str:
    """
    输出格式：
        【会话摘要】<summary 或 略>
        【相关历史】
        Q: ...
        A: ... [mem]
        ...
    """
    ...
```

#### `summary.py`

```python
"""
增量会话摘要：调 studio.chat 把 old_summary + 新 turns 压缩为新 summary。
迁移来源：api/src/services/chat/memory/summary.py（151 行）

底层 LLM 由直接调用 langchain 改为调 clients.studio.chat_completion。
"""

async def generate_summary(
    session_id: int,
    old_summary: Optional[str],
    new_turns: List[Dict[str, Any]],
    fast_llm_cfg: LLMRuntimeConfig,
    max_tokens: int = 500,
) -> Optional[str]:
    """返回新摘要；任何异常返回 None（不阻塞主流程）。"""
    ...
```

### 8.7 `services/graph/`（LangGraph 编排，全量搬迁）

> **底层 LLM/Embedding 换成 ChatStudio/StudioEmbeddings**；DAG 拓扑与节点函数签名完全不变。

#### `state.py`

照搬 `services/graph/state.py`（`RAGState` TypedDict，32 行）。

#### `nodes.py`

照搬 `services/graph/nodes.py`（268 行）。改造点：

- `build_memory` 内的 `service.search_service.create_embed_fn(...)` 改为返回基于 `StudioEmbeddings` 的 async callable（详见 §8.9 retrieval/similarity_search_service `create_embed_fn`）
- 其它节点完全不动（`resolve_config`、`classify_intent`、`rewrite_query`、`retrieve`、`check_retrieval_hit`）

#### `graph.py`

照搬 `services/graph/graph.py`（232 行），含 `build_rag_graph()`、`get_rag_graph_mermaid()`、`RAG_NODE_META` 节点可视化元数据。

#### `router.py`

照搬 `services/graph/router.py`（13 行），`route_intent` 函数不变。

### 8.8 `services/retrieval/similarity_search_service.py`（**关键改造**）

```python
"""
跨仓检索编排器。
迁移来源：api/src/services/pipeline/similarity_search_service.py（869 行）

【改造要点】
原实现：直接 import VectorStoreStrategyFactory / EmbeddingStrategyFactory / RerankConfig ORM
新实现：完全通过 SDK 调用：
   1. studio.embeddings.create(query) → q_vec
   2. 对 KB.collection_ids 中的每个 cid 并行/顺序调 data_hub.collections.search(cid, q_vec)
      （AsyncSession 不支持并发，沿用 rag_workbench 在 expansion 路径里改回顺序 await 的教训：
       仅当后端可证明并发安全时才用 asyncio.gather）
   3. BM25 + RRF 融合（本地纯计算，复用原 _bm25_scores / _rrf_fuse）
   4. studio.rerank.create(query, candidates) → 精排
   5. 命中 metadata.pipeline_chunk_id 时回查本地 PG 父块（D1 / D2 用）

【保留】
- 分数归一化 _standardize_vector_score / _standardize_rerank_score（与 archived-v1 完全一致）
- 阈值过滤 _check_threshold_pass（"宽进严出"策略 — 启用 rerank 时跳过向量分数过滤）
- BM25 中文分词 _tokenize_bm25（CJK 逐字 + bigram + Latin）
- 缓存层 _cache（OrderedDict LRU + TTL）、_build_cache_key
- L2 距离归一化 MAX_L2_DISTANCE 常量

【删除】
- VectorStoreStrategyFactory / EmbeddingStrategyFactory / RerankStrategyFactory 直接调用
- VectorDatabase / EmbeddingModel / RerankConfig ORM 查询
- _text_to_vector 中本地 strategy 实例 → 替换为 self.studio.embed()
"""

class SimilaritySearchService:
    _cache: OrderedDict[str, Dict] = OrderedDict()
    _cache_ttl_seconds: int = int(os.getenv("RETRIEVAL_CACHE_TTL", "1800"))
    _CACHE_MAX_SIZE: int = int(os.getenv("RETRIEVAL_CACHE_MAX_SIZE", "256"))
    MAX_L2_DISTANCE = 10.0

    def __init__(self, session: AsyncSession):
        self.session = session
        self.studio = get_studio_client()
        self.data_hub = get_data_hub_client()

    async def search(self, request: SimilaritySearchRequest, provided_query_vector: Optional[List[float]] = None) -> SearchResponse:
        """主入口：返回与原 VectorSearchResponse / RerankResponse 形状兼容的对象。"""
        ...

    async def search_kb(self, *, kb_id: int, query_text: str, top_k: int, **kwargs) -> SearchResponse:
        """KB 维度检索：展开 kb.collection_ids → 并行/顺序 search → RRF 合并 → optional rerank → 父块回查"""
        ...

    async def create_embed_fn(self, provider: str, model_name: str, dimension: Optional[int] = None):
        """供 MemoryBuilder 做语义相关性评分用。
        签名保留不变；body 改为 wrap self.studio.embed() 为 async callable，
        超时 MEMORY_EMBED_TIMEOUT 秒抛 RuntimeError，由调用方降级到 SequenceMatcher。"""
        async def _embed(texts: List[str]) -> List[List[float]]:
            timeout = float(os.getenv("MEMORY_EMBED_TIMEOUT", "30"))
            return await asyncio.wait_for(
                self.studio.embed(model=model_name, input=texts, dimensions=dimension),
                timeout=timeout,
            )
        # 保留与原实现一致的描述性属性（供日志/统计读取）
        _embed._embed_provider = provider
        _embed._embed_model = model_name
        _embed._embed_dimension = dimension
        _embed._embed_source = "SimilaritySearchService.create_embed_fn"
        _embed._embed_display = f"{provider}/{model_name}"
        return _embed

    # ── 局部 helper（搬迁，body 改造为 SDK 调用）─────────────────
    async def _embed_query(self, request: SimilaritySearchRequest) -> List[float]: ...
    async def _vector_search_one(self, *, collection_id: str, q_vec: List[float], top_k: int, request) -> Dict: ...
    async def _rerank_candidates(self, query: str, candidates: List[Dict], rerank_request) -> List[Dict]: ...
    async def _expand_pipeline_parent_chunks(self, results: List[Dict], kb_id: Optional[int]) -> List[Dict]:
        """D1/D2 用：metadata.pipeline_chunk_id 存在时，回查 PipelineChunk 取父块文本"""
        ...

    # 保留原有的纯计算 helper
    def _standardize_vector_score(self, raw_score, metric_type, vector_db_name) -> float: ...
    def _standardize_rerank_score(self, raw_score, score_direction, score_min=0.0, score_max=1.0) -> float: ...
    def _check_threshold_pass(self, raw_score, threshold, threshold_type, metric_type, vector_db_name) -> bool: ...
    @staticmethod
    def _tokenize_bm25(text: str) -> List[str]: ...
    @classmethod
    def _bm25_scores(cls, query_text, texts, k1=1.5, b=0.75) -> List[float]: ...
    @staticmethod
    def _rrf_fuse(results, bm25_scores, rrf_k=60) -> List: ...

    # 缓存
    @classmethod
    def _normalize_query(cls, text: str) -> str: ...
    @classmethod
    def _cache_get(cls, key: str): ...
    @classmethod
    def _cache_set(cls, key: str, data): ...
    @classmethod
    def _build_cache_key(cls, request: SimilaritySearchRequest) -> str: ...
```

> SearchResponse 是 dataclass，字段对齐 archived-v1 的 `VectorSearchResponse` / `RerankResponse`，避免改动 `chat_qa_service.py` 中所有 `getattr(search_results, "execution_time", ...)` 之类的读取代码。

### 8.9 `services/retrieval/graph_expand.py`（Phase D3 预留）

```python
"""
图遍历检索（D3 Graph RAG）。Phase C 留空 stub + docstring；Phase D3 实施。

设计：
- 入参：query, kb_id, seed_chunk_ids（向量检索命中的种子块）
- 步骤：
  1. seed_chunk_ids → 查 metadata.node_ids → 起点 GraphNode 集合
  2. BFS 邻居（depth=1 或 2）→ 命中 GraphEdge → 收集邻居 GraphNode
  3. 反查邻居 node 对应的 data_hub chunk_ids（metadata.node_ids 反向索引）
  4. 与原始 seed 候选合并 → rerank → 返回
- 可选 Neo4j driver（py2neo/neo4j-python）：若启用，BFS 走 Cypher MATCH p=(n)-[*1..2]-(m) RETURN p。
"""

class GraphExpandService(BaseService):
    async def expand(
        self,
        *,
        query: str,
        kb_id: int,
        seed_chunk_ids: List[str],
        depth: int = 1,
        max_neighbors: int = 20,
    ) -> List[Dict[str, Any]]:
        raise NotImplementedError("D3 预留：Graph 扩展未实现")
```

### 8.10 `services/knowledge_base/kb_service.py`（NEW）

```python
"""
KB CRUD + 跨仓 saga 事务。
saga 顺序（防止 rag 表里出现指向不存在 collection 的悬挂 collection_ids）：
  create:
    1. 验证 owner / name 唯一
    2. 对 payload.collection_ids 中的每个 id：data_hub.get_collection(id) 校验存在
    3. (可选) 若 payload 含"自动创建 collection"分支：先 data_hub.create_collection 拿 id
    4. 写 rag.knowledge_bases；写失败 → 补偿 data_hub.delete_collection(...)
  delete:
    1. 软删 rag.knowledge_bases
    2. (策略) 不级联删 data_hub collection（避免误删共享数据）；
       前端 UI 显式提示用户去 data_hub admin 手动清理
"""

class KbService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.data_hub = get_data_hub_client()

    async def create(self, owner_id: int, payload: KnowledgeBaseCreate) -> KnowledgeBaseInfo: ...
    async def list(self, owner_id: int, page: int, page_size: int) -> Tuple[List[KnowledgeBaseInfo], int]: ...
    async def get(self, owner_id: int, kb_id: int) -> Optional[KnowledgeBaseInfo]: ...
    async def update(self, owner_id: int, kb_id: int, payload: KnowledgeBaseUpdate) -> Optional[KnowledgeBaseInfo]: ...
    async def delete(self, owner_id: int, kb_id: int) -> bool: ...

    # 用于 UI 的下拉选择器：列 data_hub 全部 collection（透传精简字段）
    async def list_collections_for_picker(self) -> List[CollectionSummary]: ...

    # 用于 chat_qa_service：把 kb_id 展开为 collection_ids
    async def resolve_collection_ids(self, kb_id: int) -> List[str]: ...

    # 内部
    async def _validate_collections_exist(self, collection_ids: List[str]) -> None:
        """逐个调 data_hub.get_collection；失败抛 ValueError，外层负责 saga 回滚"""
        ...
```

### 8.11 `services/qa_config/qa_config_defaults_service.py`

```python
"""
QA 默认配置 CRUD（含失效缓存）。
迁移来源：api/src/services/configuration/qa_config_defaults_service.py（364 行）

不再依赖 LLMConfig / RerankConfig ORM —— 改为：
- payload 内 llm_config_id / rerank_model_id 直接转发给 studio admin（无 FK 校验）
- 校验调 studio.admin.list_llm_configs / list_rerank_configs（可选 lazy check）
"""

class QAConfigDefaultsService(BaseService):
    async def get_active(self) -> QAConfigDefaultsInfo: ...
    async def list(self, page: int, page_size: int) -> Tuple[List[QAConfigDefaultsInfo], int]: ...
    async def create(self, payload: QAConfigDefaultsPayload) -> QAConfigDefaultsInfo: ...
    async def update(self, config_id: int, payload: QAConfigDefaultsPayload) -> Optional[QAConfigDefaultsInfo]: ...
    async def activate(self, config_id: int) -> bool: ...
    async def delete(self, config_id: int) -> bool: ...
```

### 8.12 `services/qa_config/qa_config_resolver.py`（**关键改造**）

```python
"""
JSONB 配置 → 运行时配置解析。
迁移来源：api/src/services/configuration/qa_config_resolver.py（241 行）

【改造要点】
原实现：从 LLMConfig / RerankConfig / PromptTemplate ORM 读取 provider/model_name/参数
新实现：
  - PromptTemplate 仍走本地 ORM（业务 prompt 留在 rag_db）
  - LLM / Rerank / Embedding 改为按 id 调 studio.admin API 拉取（带 30s 缓存）
  - LLMRuntimeConfig 等 dataclass 结构保持不变，下游 DocumentQAService 零改造
"""

@dataclass
class LLMRuntimeConfig:
    id: int
    provider: str
    model_name: str
    model_display_name: str
    base_url: Optional[str]
    api_key_env: Optional[str]
    max_input_tokens: Optional[int]
    max_output_tokens: Optional[int]
    context_window: Optional[int]
    supports_reasoning: bool
    supports_streaming: bool
    supports_vision: bool
    supports_function: bool
    default_parameters: Dict[str, Any]
    provider_extra: Dict[str, Any]
    extra_headers: Optional[Dict[str, str]]


@dataclass
class RerankRuntimeConfig: ...
@dataclass
class PromptTemplateRuntime: ...
@dataclass
class ResolvedQAConfig: ...


class QAConfigResolver(BaseService):
    async def resolve_active(self) -> ResolvedQAConfig:
        """30s TTL 缓存；缓存键固定（活跃配置仅一份）"""
        ...

    async def _load_prompt_template(self, cfg: AnswerLLMConfig) -> Optional[PromptTemplateRuntime]: ...
    async def _load_llm_from_studio(self, llm_config_id: int, label: str) -> LLMRuntimeConfig:
        """调 studio admin /admin/llm-configs/{id}"""
        ...
    async def _load_rerank_from_studio(self, rerank_model_id: int) -> Optional[RerankRuntimeConfig]: ...

def invalidate_qa_config_cache() -> None: ...
```

### 8.13 `services/prompt/prompt_template_service.py`

照搬 rag_workbench `services/configuration/prompt_template_manage_service.py`，**只处理业务 prompt**：

```python
class PromptTemplateService(BaseService):
    BUSINESS_TYPES = {1, 2, 5, 6, 8, 10}  # rag/rewrite/summary/expansion/qa/refine

    async def list(self, page, page_size, template_type=None) -> Tuple[List[PromptTemplateInfo], int]: ...
    async def get(self, template_id: int) -> Optional[PromptTemplateInfo]: ...
    async def create(self, payload: PromptTemplateCreate) -> PromptTemplateInfo: ...
    async def update(self, template_id: int, payload: PromptTemplateUpdate) -> Optional[PromptTemplateInfo]: ...
    async def delete(self, template_id: int) -> bool: ...
    async def render_preview(self, template_id: int, variables: Dict[str, Any]) -> str: ...
```

### 8.14 `services/evaluation/*`

#### `eval_set_service.py`

照搬 `services/evaluation/eval_set_service.py`（670 行），CRUD 数据集 + 题目 + 上传解析（CSV / JSONL）。**不调用任何 LLM**。

```python
class EvalSetService(BaseService):
    async def create_set(self, payload) -> EvalSetInfo: ...
    async def list_sets(self, page, page_size) -> Tuple[List[EvalSetInfo], int]: ...
    async def delete_set(self, set_id) -> bool: ...
    async def import_questions(self, set_id, file: UploadFile, fmt: str) -> int:
        """fmt ∈ {csv, jsonl, ragas_json}"""
        ...
    async def list_questions(self, set_id, page, page_size, category=None) -> Tuple[List[EvalQuestionInfo], int]: ...
    async def update_question(self, question_id, payload) -> Optional[EvalQuestionInfo]: ...
    async def delete_question(self, question_id) -> bool: ...
```

#### `evaluation_service.py`

照搬 `services/evaluation/evaluation_service.py`（469 行）。run + result CRUD + 趋势聚合。

```python
class EvaluationService(BaseService):
    async def create_run(self, payload: EvaluationRunCreate) -> EvaluationRunInfo: ...
    async def list_runs(self, page, page_size, kb_id=None) -> Tuple[List[EvaluationRunInfo], int]: ...
    async def get_run(self, run_id) -> Optional[EvaluationRunDetail]: ...
    async def list_results(self, run_id, page, page_size) -> Tuple[List[EvaluationResultInfo], int]: ...
    async def trend(self, kb_id, metric: str, limit: int = 20) -> List[Dict]: ...
    async def feedback_stats(self, days: int = 30) -> FeedbackStats: ...
    async def set_baseline(self, kb_id, run_id) -> bool: ...
```

#### `eval_runner_service.py`（合并 archived-v1 中 eval_runner.py 的执行器到 service）

```python
"""
评估执行器：编排 RAG pipeline + 指标计算 + RAGAS judge。
"""

class EvalRunnerService(BaseService):
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.studio = get_studio_client()

    async def run(self, task: EvaluationTaskCreate, persist: bool = True) -> EvaluationRunInfo:
        """
        Phase 1：并行（受限）执行 RAG + ROUGE-L 等本地指标
        Phase 2：批量执行 RAGAS（faithfulness / answer_relevancy / context_precision / context_recall）
                 LLM 走 self.studio.chat_completion；embeddings 走 self.studio.embed
        """
        ...
```

#### `eval_judge_service.py`

照搬 `services/evaluation/eval_judge_service.py`（312 行），**底层 LLM/Embedding 改为走 StudioClient**：

```python
class JudgeConfig:
    judge_llm_runtime: LLMRuntimeConfig
    embed_fn: Callable  # 来自 SimilaritySearchService.create_embed_fn


class EvalJudgeService:
    async def judge_batch(self, results: List[Dict], config: JudgeConfig) -> List[Dict]:
        """调用 RAGAS 0.4.x；返回逐题 RAGAS 指标"""
        ...
```

#### `eval_metrics_service.py`

照搬 `services/evaluation/eval_metrics_service.py`（177 行）。纯计算（ROUGE-L / BLEU / F1 / Hit@K / MRR / nDCG / Recall@K / MAP），无外部调用。

### 8.15 `services/ingest/advanced_ingest_service.py`（**Phase D 预留**）

```python
"""
高级 RAG 摄入入口（Hybrid Plugin）。Phase C 只建文件 + stub；具体业务在 Phase D 三子阶段独立实现。

设计原则（路线图 §1.2 Hybrid）：
- data_hub 只暴露 primitive（parse / chunk / upsert / search），不感知应用 plugin
- 本仓在自己进程内组合 primitive + 本地业务逻辑（KMeans、抽取 prompt、图结构）
- 业务元数据（父块原文 / 摘要树 / 图谱）存在本仓 PG（PipelineChunk / GraphNode / GraphEdge）
"""

class AdvancedIngestStrategy(str, Enum):
    PARENT_CHILD = "parent_child"  # D1
    RAPTOR = "raptor"              # D2
    GRAPH_RAG = "graph_rag"        # D3


class AdvancedIngestService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.studio = get_studio_client()
        self.data_hub = get_data_hub_client()

    async def start(
        self,
        *,
        kb_id: int,
        collection_id: str,
        strategy: AdvancedIngestStrategy,
        file: UploadFile,
        loader: str,
        params: Dict[str, Any],
    ) -> str:
        """触发异步任务，返回本仓侧的 ingest_task_id（与 data_hub job_id 不同概念）。"""
        if strategy is AdvancedIngestStrategy.PARENT_CHILD:
            from .parent_child import run_parent_child
            return await run_parent_child(...)
        if strategy is AdvancedIngestStrategy.RAPTOR:
            from .raptor import run_raptor
            return await run_raptor(...)
        if strategy is AdvancedIngestStrategy.GRAPH_RAG:
            from .graph_rag import run_graph_rag
            return await run_graph_rag(...)
        raise ValueError(f"unknown strategy: {strategy}")
```

`parent_child.py` / `raptor.py` / `graph_rag.py` 的函数签名见 §13 Phase D 架构预留。

---

## 9. Controllers

> 路由前缀统一 `/api/v1/...`；除登录注册外全部 JWT 鉴权；Endpoint 命名遵循"动词 + 资源 + 修饰"（参考 archived-v1）。

### 9.1 `controller/auth/auth_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | /auth/register | `RegisterRequest` | `UserInfo` | 201 | 注册 | `controller/auth/auth_api.py` |
| POST | /auth/login | `LoginRequest` | `LoginResponse` | 200 | 登录返回 JWT | 同上 |
| POST | /auth/logout | —（Bearer） | `{success:true}` | 200 | 吊销 token | 同上 |
| GET | /auth/me | —（Bearer） | `UserInfo` | 200 | 当前用户信息 | 同上 |

### 9.2 `controller/chat/sessions_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | /chat/sessions | `ChatSessionCreate` | `ChatSessionInfo` | 201 | 新建会话 | `controller/chat/chat_api.py:18` |
| GET | /chat/sessions | `page,page_size` | `ChatSessionListResponse` | 200 | 分页列表 | 同上:29 |
| PATCH | /chat/sessions/{id} | `ChatSessionUpdate` | `ChatSessionInfo` | 200 | 更新标题/摘要 | 同上:42 |
| DELETE | /chat/sessions/{id} | — | `{success:true}` | 200 | 软删（级联） | 同上:57 |
| GET | /chat/sessions/{id}/messages | `page,page_size,before_id` | `MessageListResponse` | 200 | 游标分页历史 | 同上:71 |
| POST | /chat/sessions/{id}/messages | `MessagePairCreate` | `{success:true}` | 201 | 原子写一对消息 | 同上:88 |
| POST | /chat/sessions/{id}/messages/single | `MessageCreate` | `MessageInfo` | 201 | 写单条消息 | 同上:108 |
| PATCH | /chat/sessions/{id}/messages/{mid}/rating | `RatingUpdate` | `{success:true}` | 200 | 点赞 / 踩 | 同上:138 |
| GET | /chat/sessions/{id}/messages/{mid}/retrieval-details | — | `list[MessageRetrievalDetailInfo]` | 200 | 引用详情 | 同上:123 |
| GET | /chat/sessions/{id}/questions | `page_size,before_id` | `QuestionListResponse` | 200 | 仅用户问题列表（用于"再问一次"） | 同上:154 |

### 9.3 `controller/chat/messages_api.py`（SSE 流式问答）

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | /chat/ask | `DocumentQARequest` | `DocumentQAResponse` | 200 | 非流式 RAG 完整问答（多轮） | `controller/chat/document_qa_api.py:28` |
| POST | /chat/ask/stream | `DocumentQARequest` | `text/event-stream` | 200 | SSE 流式问答；chunk 类型见 §6.3 | 同上:78 |
| POST | /chat/ask/task | `DocumentQASubmitRequest` | `QASubmitResponse{task_id}` | 202 | 后台任务模式（前端可断线重连） | 同上 |
| GET | /chat/ask/task/{task_id} | — | `QASessionStatusResponse` | 200 | 查询任务状态/中间产物 | 同上 |
| DELETE | /chat/ask/task/{task_id} | — | `{success:true}` | 200 | 取消任务 | 同上 |

### 9.4 `controller/qa/qa_api.py`（无 session 单轮）

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | /qa/ask | `DocumentQARequest`（**强制 session_id=None**） | `DocumentQAResponse` | 200 | 一次性问答（不写会话历史） | NEW（业务上从 `document_qa_api.search` 派生） |
| POST | /qa/ask/stream | `DocumentQARequest` | `text/event-stream` | 200 | 一次性流式 | NEW |

> qa 路由与 chat 路由的本质差异：qa 不传 `session_id`、不写 message 表；其他完全一致。

### 9.5 `controller/knowledge_base/kb_api.py`（NEW）

| Method | Path | Request | Response | 状态码 | 说明 |
|---|---|---|---|---|---|
| POST | /knowledge-bases | `KnowledgeBaseCreate` | `KnowledgeBaseInfo` | 201 | 创建 KB（saga：先校验 collection 存在再写表） |
| GET | /knowledge-bases | `page,page_size` | `KnowledgeBaseListResponse` | 200 | 列表（仅 owner 可见） |
| GET | /knowledge-bases/{id} | — | `KnowledgeBaseInfo` | 200 | 详情 |
| PATCH | /knowledge-bases/{id} | `KnowledgeBaseUpdate` | `KnowledgeBaseInfo` | 200 | 修改名称 / 绑定 collection |
| DELETE | /knowledge-bases/{id} | — | `{success:true}` | 200 | 软删（**不**级联删 data_hub collection；前端提示用户去 data_hub admin 清理） |
| GET | /knowledge-bases/{id}/collections | — | `list[CollectionSummary]` | 200 | 透传 data_hub 内对应 collection 元信息 |
| GET | /knowledge-bases/_picker/collections | `q?` | `list[CollectionSummary]` | 200 | 给前端"添加 KB"对话框做下拉选择 |
| POST | /knowledge-bases/{id}/ingest | multipart：`file,loader,chunker,collection_id` | `{job_id}` | 202 | 触发 data_hub 一站式 ingest |
| GET | /knowledge-bases/{id}/ingest/{job_id} | — | `{phase,progress,error,...}` | 200 | 透传 data_hub job 进度 |
| POST | /knowledge-bases/{id}/ingest/advanced | multipart：`file,loader,strategy,params` | `{ingest_task_id}` | 202 | Phase D 入口（Parent-Child / RAPTOR / Graph RAG），Phase C 返 501 |

### 9.6 `controller/evaluation/dataset_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | /eval/datasets | `EvalSetCreate` | `EvalSetInfo` | 201 | 新建数据集 | `controller/evaluation/eval_set_api.py` |
| GET | /eval/datasets | `page,page_size` | list | 200 | 列表 | 同上 |
| DELETE | /eval/datasets/{id} | — | `{success:true}` | 200 | 软删 | 同上 |
| POST | /eval/datasets/{id}/import | multipart：`file,fmt` | `{imported:N}` | 200 | 导入题目（CSV/JSONL/RAGAS-JSON） | 同上 |

### 9.7 `controller/evaluation/question_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | /eval/datasets/{id}/questions | `page,page_size,category?` | list | 200 | 题目列表 | `controller/evaluation/eval_set_api.py` |
| PATCH | /eval/questions/{qid} | `EvalQuestionUpdate` | `EvalQuestionInfo` | 200 | 修改题目 | 同上 |
| DELETE | /eval/questions/{qid} | — | `{success:true}` | 200 | 软删 | 同上 |

### 9.8 `controller/evaluation/run_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | /eval/runs | `EvaluationTaskCreate`（含 `judge_enabled,judge_llm_config_id`） | `EvaluationRunInfo` | 201 | 提交 run（异步触发执行） | `controller/evaluation/evaluation_api.py` |
| GET | /eval/runs | `page,page_size,kb_id?` | list | 200 | run 列表 | 同上 |
| GET | /eval/runs/{rid} | — | `EvaluationRunDetail` | 200 | run 详情 + 指标 | 同上 |
| GET | /eval/runs/trend | `kb_id,metric,limit` | list | 200 | 趋势数据（折线图用） | 同上 |
| POST | /eval/runs/{rid}/baseline | — | `{success:true}` | 200 | 设为 baseline | 同上 |

### 9.9 `controller/evaluation/result_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | /eval/runs/{rid}/results | `page,page_size` | list | 200 | 逐题结果 | `controller/evaluation/evaluation_api.py` |
| GET | /eval/feedback/stats | `days?=30` | `FeedbackStats` | 200 | 用户反馈聚合 | 同上 |

### 9.10 `controller/prompt/prompt_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | /prompts | `page,page_size,template_type?` | list | 200 | 业务 prompt 列表 | `controller/configuration/prompt_template_manage_api.py` |
| POST | /prompts | `PromptTemplateCreate` | `PromptTemplateInfo` | 201 | 新建 | 同上 |
| PATCH | /prompts/{id} | `PromptTemplateUpdate` | `PromptTemplateInfo` | 200 | 更新 | 同上 |
| DELETE | /prompts/{id} | — | `{success:true}` | 200 | 软删（系统 prompt 拒删） | 同上 |
| POST | /prompts/{id}/preview | `{variables: {...}}` | `{rendered:str}` | 200 | 预览渲染效果 | 同上 |

### 9.11 `controller/config/qa_config_defaults_api.py`

| Method | Path | Request | Response | 状态码 | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | /config/qa-defaults/active | — | `QAConfigDefaultsInfo` | 200 | 当前激活配置 | `controller/configuration/qa_config_defaults_api.py` |
| GET | /config/qa-defaults | `page,page_size` | list | 200 | 全部配置列表 | 同上 |
| POST | /config/qa-defaults | `QAConfigDefaultsPayload` | `QAConfigDefaultsInfo` | 201 | 新建 | 同上 |
| PATCH | /config/qa-defaults/{id} | `QAConfigDefaultsPayload` | `QAConfigDefaultsInfo` | 200 | 更新 + 失效缓存 | 同上 |
| POST | /config/qa-defaults/{id}/activate | — | `{success:true}` | 200 | 切换激活 | 同上 |
| DELETE | /config/qa-defaults/{id} | — | `{success:true}` | 200 | 软删 | 同上 |
| GET | /config/qa-defaults/graph/mermaid | — | `{mermaid: str}` | 200 | LangGraph mermaid（用于配置页可视化） | `controller/configuration/rag_graph_api.py` |

### 9.12 **不存在的 controllers**（明确删除清单）

下列路由 / controller 在 lite_graph_rag 中**不存在**，已由两个 infra 仓承担：

| 不存在的 controller / 路由 | 替代方 |
|---|---|
| `/admin/llm-configs/*` | **lite_llm_studio** `/admin/llm-configs` |
| `/admin/embedding-configs/*`、`/admin/embedding-models/*` | **lite_llm_studio** `/admin/embedding-configs` |
| `/admin/rerank-configs/*` | **lite_llm_studio** `/admin/rerank-configs` |
| `/admin/virtual-keys/*`、`/admin/usage/*`、`/admin/playground/*` | **lite_llm_studio** |
| `/admin/document-loaders/*`、`pipeline/load/*` | **lite_data_hub** `/admin/loaders` + `/v1/loaders/parse` |
| `/admin/chunking-strategies/*`、`pipeline/chunk/*` | **lite_data_hub** `/admin/chunkers` + `/v1/chunkers/chunk` |
| `/admin/vector-databases/*`、`pipeline/vector-store/*` | **lite_data_hub** `/admin/vector-databases` |
| `pipeline/collection/*`、`resource/loaded-documents/*`、`resource/chunked-documents/*`、`resource/embedded-documents/*`、`resource/collection-manage/*`、`resource/vector-data-manage/*` | **lite_data_hub** `/v1/collections`、`/v1/collections/{id}/documents`、`/v1/collections/{id}/chunks`、`/v1/documents/{id}` |
| `pipeline/similarity-search/*`（独立调试入口） | 本仓内部 `services/retrieval/similarity_search_service.py`；UI 调试入口由 `chat/ask` 承担 |

任何在 archived-v1 里还残留的对应前端页和后端 controller，**Phase C 完成迁移前必须从代码库彻底删除**（见 §12 删除清单）。

---

## 10. Frontend Pages

> 所有页面统一布局：左侧 `MenuSection`（沿用 `components/layouts/MainLayout.vue`），右侧主区。需要 Bearer Token 的页面统一通过 `router.beforeEach` 守卫。

### 10.1 搬迁页

#### `pages/chat/DocumentRetrieval.vue`（**核心 chat 页，3000+ 行**）

来源：`web/src/pages/chat/DocumentRetrieval.vue`（archived-v1）。这是项目最复杂的单文件组件，按以下 section 整改：

| Section | 行数粗估 | 功能 | 改造点 |
|---|---|---|---|
| 1. 顶栏（KB 选择器 + 模型预览 + 配置按钮） | ~200 | 选 KB（替换原 collection 直选）；显示当前 active QA 配置 | **改造**：用新建的 `KbSelector.vue` 替换原 collection 下拉；从 `qaConfigApi.getActive()` 取模型显示 |
| 2. 会话列表（左侧抽屉） | ~250 | session CRUD + 重命名 + 搜索 | 后端 API 不变（`/chat/sessions`） |
| 3. 消息流主区（虚拟滚动） | ~600 | 渲染 user / assistant 消息泡泡 + reasoning 折叠 + 引用展开 + markdown 增量渲染 | 沿用，但 `useIncrementalMarkdown` 接 `node_progress` chunk 后多一个进度条 |
| 4. 引用面板（`MessageRetrievalDetail`） | ~250 | 点击 `[doc:N]` 高亮 + 抽屉展示原文 | 沿用，引用数据从 `/chat/sessions/{sid}/messages/{mid}/retrieval-details` 拉 |
| 5. 输入框 + 工具栏 | ~300 | 多行输入、上传文件触发 `kb_api.ingest`、清空会话 | **改造**：上传按钮触发 `kb_api.ingest`，进度条接 `kb_api.getIngest(job_id)` 长轮询 |
| 6. SSE 流式订阅（`useDocumentQAConversation`） | ~400 | 解析 SSE chunk（`search_result` / `node_progress` / `reasoning_chunk` / `answer_chunk` / `done` / `error`），落 store | 沿用；**新增** `node_progress` 类型显示节点链路 |
| 7. 思考过程展示（Reasoning Renderer） | ~150 | DeepSeek-R1 等模型的 reasoning_content 流式展示 + 折叠 | 沿用 |
| 8. 引用解析与高亮（`AnswerRenderer`） | ~250 | 解析 `[doc:N]` `[mem]` 标记 → 高亮 → 点击跳转 | 沿用 |
| 9. 统计面板（DocumentQAStats） | ~250 | 展示 token 用量、各阶段耗时、记忆 badge、扩展 badge、重写 badge、memory_summary 折叠卡片 | 沿用（数据由后端 `stats` 字段提供，含 `memory_summary_preview`） |
| 10. RAG 流程图可视化 | ~150 | 调 `/config/qa-defaults/graph/mermaid` 拿 mermaid，弹窗渲染 | 沿用，端点改名（见 §9.11） |
| 11. 工具栏：评估快捷入口 + KB 管理跳转 | ~100 | 跳 `/evaluation/history`、`/knowledge-bases` | **新增**：跳 `/knowledge-bases`；移除原 "VectorStore 管理" 入口 |
| 12. 错误处理 / 重试 / 网络重连 | ~150 | 自动重连 SSE、Token 过期跳登录 | 沿用 |

**对接后端 API**（汇总）：

- `chatApi.ts`：`/chat/sessions/*`、`/chat/sessions/{id}/messages/*`
- `documentQAApi.ts`：`POST /chat/ask/stream`（SSE），用 `eventsource-parser` 拆 SSE
- `qaConfigApi.ts`：`GET /config/qa-defaults/active`、`GET /config/qa-defaults/graph/mermaid`
- `kbApi.ts`（新）：`GET /knowledge-bases`、`POST /knowledge-bases/{id}/ingest`、`GET /knowledge-bases/{id}/ingest/{job_id}`

#### 其他搬迁页

| 页面文件 | 后端 API | 搬迁来源 |
|---|---|---|
| `pages/chat/FeedbackStats.vue` | `GET /eval/feedback/stats` | `web/src/pages/chat/FeedbackStats.vue` |
| `pages/chat/RagFlowPage.vue` | `GET /config/qa-defaults/graph/mermaid` | `web/src/pages/chat/RagFlowPage.vue` |
| `pages/evaluation/EvalHistory.vue` | `GET /eval/runs`、`/eval/runs/{rid}`、`/eval/runs/trend` | `web/src/pages/evaluation/EvalHistory.vue` |
| `pages/evaluation/EvalSetManager.vue` | `GET/POST /eval/datasets`、`POST /eval/datasets/{id}/import` | `web/src/pages/evaluation/EvalSetManager.vue` |
| `pages/configuration/PromptTemplateManage.vue` | `/prompts/*` | `web/src/pages/configuration/PromptTemplateManage.vue`（**改造**：去除 LLM provider 字段；仅业务 prompt） |
| `pages/configuration/QAConfigDefaults.vue` | `/config/qa-defaults/*` | `web/src/pages/configuration/QAConfigDefaults.vue`（**改造**：LLM/Rerank/Embedding 选项调 studio admin 拉清单 → 下拉透传 id；不再走本仓 `/admin/llm-configs`） |
| `pages/auth/Login.vue` / `Register.vue` | `/auth/login` / `/register` | `web/src/pages/auth/*` |

### 10.2 新增页

#### `pages/knowledge_base/KnowledgeBaseManage.vue`（NEW）

职责：

- 列表：`GET /knowledge-bases`（分页 + 搜索）
- 创建对话框：
  - 名称 / 描述
  - "选择 collection" 弹窗：调 `GET /knowledge-bases/_picker/collections`（透传 data_hub `/v1/collections`）；多选；显示 `embedding_model + chunk_count`
  - 右上角 "去 data_hub admin 管理" 按钮（外链 `DATA_HUB_BASE_URL/admin`，新窗打开）
- 详情/编辑：修改 `collection_ids` + KB-level `settings`（如默认 `top_k`、是否启用 BM25）
- 删除：弹窗提示"不会级联删 data_hub 数据"
- 摄入入口：每行点 "上传文档"，触发 `POST /knowledge-bases/{id}/ingest`，轮询 `job_id`

```vue
<!-- 关键模板片段 -->
<template>
  <MainLayout>
    <div class="p-6">
      <!-- 顶部工具栏 -->
      <div class="flex items-center justify-between mb-4">
        <h1 class="text-xl font-bold">知识库</h1>
        <div class="space-x-2">
          <a :href="dataHubAdminUrl" target="_blank" class="text-sm text-cyan-600">
            data_hub admin →
          </a>
          <button @click="showCreate=true" class="btn-primary">新建知识库</button>
        </div>
      </div>

      <!-- KB 表格 -->
      <KbTable :items="kbs" @edit="onEdit" @delete="onDelete" @ingest="onIngest" />

      <!-- 创建/编辑 -->
      <KbFormDialog v-if="showCreate" v-model:open="showCreate" :initial="editingKb" @saved="onSaved" />

      <!-- collection 选择器 -->
      <CollectionPickerDialog v-if="showPicker" v-model:selected="pickedIds" @done="onPicked" />
    </div>
  </MainLayout>
</template>
```

后端 API：

- `GET /knowledge-bases`
- `POST /knowledge-bases`、`PATCH /knowledge-bases/{id}`、`DELETE /knowledge-bases/{id}`
- `GET /knowledge-bases/_picker/collections`
- `POST /knowledge-bases/{id}/ingest`、`GET /knowledge-bases/{id}/ingest/{job_id}`

#### `components/kb/KbSelector.vue`（NEW）

在 `DocumentRetrieval.vue` 顶栏使用：

- props：`v-model:kbId`
- 拉 `/knowledge-bases` 显示当前用户全部 KB；
- 底部 "管理知识库 →" 跳 `/knowledge-bases`

### 10.3 删除前端页（沿用 §12 删除清单）

以下页面**不进**本仓 web：

- `pages/configuration/{LLMConfig,EmbeddingModels,RerankModels,Loaders,ChunkingStrategies,VectorDatabases}.vue`
- `pages/pipeline/{DocumentLoad,DocumentChunk,DocumentEmbed,VectorStore,CollectionFunc,VectorRetrieval}.vue`
- `pages/resource/{LoadedDocuments,ChunkedDocuments,EmbeddedDocuments,CollectionManage,VectorStores}.vue`

---

## 11. 跨仓数据流（专章）

> 引用路线图 §4。本节展开三个高频流的具体 SDK 调用顺序，便于实施时按部就班。

### 11.1 文档摄入（built-in chunker，最常见路径）

**触发**：用户在 `KnowledgeBaseManage.vue` 或 `DocumentRetrieval.vue` 上传按钮选文件。

```
浏览器
  └─ POST /api/v1/knowledge-bases/{id}/ingest  multipart{file, loader, chunker, collection_id}
        ├─ rag/kb_api.ingest
        │     ├─ KbService.get(kb_id) → 校验 owner + collection_id ∈ kb.collection_ids
        │     ├─ DataHubClient.ingest_upload(file=..., collection_id=..., loader="pdf", chunker="layered")
        │     │     └─ data_hub /v1/ingest/documents → 创建 IngestionJob {job_id, status=PENDING}
        │     └─ 返回 {job_id}
        └─ 前端开始轮询 GET /knowledge-bases/{id}/ingest/{job_id}

data_hub worker（异步）
  ├─ MinIO/S3 落原文件
  ├─ loader.parse → structured_text + page metadata
  ├─ chunker.chunk → chunk list
  ├─ embedding_proxy.embed_batch（内部调 lite_llm_studio_sdk，用 data_hub 自己的 Service-side VK）
  │     └─ studio /v1/embeddings → vectors
  ├─ vector_store.upsert → 落向量库
  ├─ 落 DataHubChunk + DataHubDocument
  └─ 更新 IngestionJob.status=DONE
```

**关键约定**：rag 不持有 data_hub 内部使用的 VK；rag 用的 STUDIO_VK 与 data_hub 用的是两把独立 VK，互不感知。

### 11.2 文档摄入（Advanced，以 RAPTOR 为例）

**触发**：用户在 `KnowledgeBaseManage.vue` 选 "RAPTOR" 策略上传。Phase D2 才启用；Phase C 接 501。

```
浏览器
  └─ POST /api/v1/knowledge-bases/{id}/ingest/advanced  multipart{file, loader, strategy="raptor", params}
        └─ rag/kb_api.ingest_advanced
              └─ AdvancedIngestService.start(strategy=RAPTOR, ...)
                    └─ raptor.run_raptor(...)（D2 实现）：
                        1. DataHubClient.parse(loader="pdf", file=...) → structured_text
                        2. 本地切叶子块（langchain-text-splitters，level=0）
                        3. StudioClient.embed(model="bge-m3", input=leaf_texts) → leaf_vectors
                        4. DataHubClient.upsert(collection_id=cid, items=[
                              {vector, text, metadata={level:0, pipeline_chunk_id, kb_id, ...}},
                              ...
                           ], idempotency_key="raptor:{kb_id}:{file_sha}:level0")
                        5. 本地 PG 写 PipelineChunk(level=0, datahub_chunk_id=...)
                        6. 本地 KMeans（scikit-learn，n_clusters=N）on leaf_vectors → 簇划分
                        7. 对每簇 StudioClient.chat_completion(model=fast_llm, ...) → 摘要
                        8. 摘要 embed → DataHubClient.upsert(level=1) → PipelineChunk(level=1, parent_chunk_id=...)
                        9. 重复 6-8 至顶层或阈值
```

**关键约定**：data_hub 不感知 "RAPTOR"，整条编排都在 rag 进程内；每次 upsert 都带 `Idempotency-Key` header 避免重试导致重复写入。

### 11.3 问答（含多轮 / 流式 / 多 collection）

**触发**：用户在 `DocumentRetrieval.vue` 输入问题。

```
浏览器
  └─ POST /api/v1/chat/ask/stream  {kb_id, session_id?, question, ...}
        └─ rag/document_qa_api.stream → DocumentQAService.qa_stream(request)
              ├─ _prepare_qa_context_graph_stream  ←（LangGraph DAG）
              │     ├─ resolve_config  → ResolvedQAConfig（30s 缓存；从 studio admin 拉 LLM/Rerank 元信息）
              │     ├─ classify_intent → StudioClient.chat_completion(fast_llm, stream=False)
              │     │     ├─ chitchat / out_of_scope → 提前 early_return
              │     │     └─ rag → 继续
              │     ├─ build_memory
              │     │     ├─ MemoryBuilder.load_context_for_rewrite （加载摘要 + 去噪去重轮次）
              │     │     ├─ SimilaritySearchService.create_embed_fn → StudioEmbeddings
              │     │     ├─ MemoryBuilder.build（用最终 query 做相关性评分 → 注入 LLM 的 memory text）
              │     │     └─ asyncio.create_task(_bg_update_prefs)（后台累积用户偏好）
              │     ├─ rewrite_query → StudioClient.chat_completion（如已在 build_memory 中重写则跳过）
              │     └─ retrieve
              │           ├─ KbService.resolve_collection_ids(kb_id) → [cid1, cid2, ...]
              │           ├─ StudioClient.embed(query) → q_vec
              │           ├─ 顺序 await: for cid in cids → DataHubClient.search(cid, q_vec, top_k)
              │           ├─ 可选 _expand_query → StudioClient.chat（生成 N 个查询变体）→ 重复检索 + RRF 合并
              │           ├─ 可选 BM25 + RRF（本地纯计算）
              │           ├─ 可选 StudioClient.rerank(query, candidates) → 精排
              │           └─ 命中 metadata.pipeline_chunk_id → 回查本地 PipelineChunk → 取父块 text
              ├─ self.session.close()（释放 DB 连接）
              ├─ _build_prompts → (system, user) prompt + effective_contexts + memory_context_used
              └─ _call_llm_stream → StudioClient.chat_completion_stream(answer_llm, stream=True)
                    └─ async for chunk: yield StreamChunk(type=ANSWER_CHUNK / REASONING_CHUNK / DONE / ERROR)

              （前端 SSE 解析 → 落 store → Markdown 增量渲染）

后置（同步）
  └─ ChatService.append_message_pair(user_msg, assistant_msg)
        └─ 写 messages + message_retrieval_details + 触发 auto-title / 增量摘要
```

**关键约定**：

- 全链路 `X-Request-Id` 在 rag → studio / data_hub 出站请求自动透传（见 §7 clients），可一条 grep 串起三仓日志。
- DB session 在 LLM 流式生成开始前主动 `await self.session.close()`，避免长耗时调用占用连接池。
- 多 collection 顺序 `await`（同一 AsyncSession 在 PG asyncpg 下不可并发）。

---

## 12. 迁移映射表

### 12.1 保留并搬迁

#### Models

| rag_workbench | lite_graph_rag | 改造点 |
|---|---|---|
| `api/src/models/user.py` | `api/src/models/user.py` | 无 |
| `api/src/models/chat_session.py` | `api/src/models/chat_session.py` | 无 |
| `api/src/models/message.py` | `api/src/models/message.py` | 无 |
| `api/src/models/message_retrieval_detail.py` | `api/src/models/message_retrieval_detail.py` | 无 |
| `api/src/models/prompt_template.py` | `api/src/models/prompt_template.py` | 仅业务 prompt（type ∈ {1,2,5,6,8,10}） |
| `api/src/models/qa_config_defaults.py` | `api/src/models/qa_config_defaults.py` | 无（JSONB 内 `llm_config_id` 含义改为 studio admin 记录 id） |
| `api/src/models/eval_set.py` | 同上 | 无 |
| `api/src/models/eval_question.py` | 同上 | 无 |
| `api/src/models/evaluation_run.py` | 同上 | `collection_name` 注释改为 KB 名称 |
| `api/src/models/evaluation_result.py` | 同上 | 无 |
| `api/src/models/evaluation_task.py` | 同上 | 无 |
| `api/src/models/evaluation_baseline.py` | 同上 | 无 |
| — | `api/src/models/knowledge_base.py` | **NEW** |
| — | `api/src/models/pipeline_chunk.py` | **NEW（D 预留）** |
| — | `api/src/models/graph_node.py` | **NEW（D3 预留）** |
| — | `api/src/models/graph_edge.py` | **NEW（D3 预留）** |

#### Schemas

| rag_workbench | lite_graph_rag | 改造点 |
|---|---|---|
| `schemas/chat/req/chat_session_req.py` + `resp/chat_session_resp.py` | `schemas/chat/session.py` | 合并 |
| `schemas/chat/req/message_req.py` + `resp/message_resp.py` | `schemas/chat/message.py` | 合并 |
| `schemas/chat/dto/document_qa_dto.py` | `schemas/chat/stream_chunk.py` + `schemas/qa/ask.py` | 拆分 |
| `schemas/chat/req/document_qa_req.py` + `resp/document_qa_resp.py` | `schemas/qa/ask.py` | 新增 `kb_id` 字段 |
| `schemas/configuration/dto/qa_config_sections_dto.py` | `schemas/config/{memory,retrieval,rerank,answer,fast_llm,query_expansion}.py` | 按段拆文件 |
| `schemas/configuration/req/qa_config_defaults_req.py` | `schemas/config/qa_config_defaults.py` | 无 |
| `schemas/configuration/req/prompt_template_*.py` | `schemas/prompt/prompt.py` | 收敛单文件 |
| `schemas/evaluation/dto/eval_set_dto.py` | `schemas/evaluation/dataset.py` | 无 |
| `schemas/evaluation/dto/eval_question_dto.py` | `schemas/evaluation/question.py` | 无 |
| `schemas/evaluation/dto/eval_run_dto.py` | `schemas/evaluation/run.py` + `result.py` | 拆分 |
| `schemas/auth/req|resp/*` | `schemas/auth.py` | 合并单文件 |
| — | `schemas/knowledge_base/{kb,kb_collection}.py` | **NEW** |
| — | `schemas/common/{page,error}.py` | **NEW** |

#### Services

| rag_workbench | lite_graph_rag | 改造点 |
|---|---|---|
| `services/common/base_service.py` | `services/common/base_service.py` | 无 |
| `services/auth/auth_service.py` | `services/auth/auth_service.py` | 无 |
| `services/chat/chat_qa_service.py` | `services/chat/chat_qa_service.py` | 删除 pipeline.engine 引用；LLM 调用走 StudioClient |
| `services/chat/chat_session_service.py` | `services/chat/chat_session_service.py` | 无 |
| `services/chat/chat_task_manager.py` | `services/chat/chat_task_manager.py` | 无 |
| `services/chat/memory/{builder,formatter,summary}.py` | `services/chat/memory/*` | summary.py 底层 LLM 调用换 StudioClient |
| `services/graph/{state,nodes,graph,router}.py` | `services/graph/*` | nodes.py 内 embed_fn 复用 SimilaritySearchService（已改造） |
| `services/pipeline/similarity_search_service.py` | `services/retrieval/similarity_search_service.py` | **重写为跨仓编排器**（见 §8.8） |
| `services/configuration/qa_config_defaults_service.py` | `services/qa_config/qa_config_defaults_service.py` | 删 LLMConfig/RerankConfig FK 校验 |
| `services/configuration/qa_config_resolver.py` | `services/qa_config/qa_config_resolver.py` | LLM/Rerank 从 studio admin 拉 |
| `services/configuration/prompt_template_manage_service.py` | `services/prompt/prompt_template_service.py` | 限制 `BUSINESS_TYPES` 白名单 |
| `services/evaluation/*` | `services/evaluation/*` | judge_service 内 LLM/embed 换 StudioClient |

#### Controllers

| rag_workbench | lite_graph_rag | 改造点 |
|---|---|---|
| `controller/auth/auth_api.py` | `controller/auth/auth_api.py` | 无 |
| `controller/chat/chat_api.py` | `controller/chat/sessions_api.py` | 路由前缀分组保留 `/chat` |
| `controller/chat/document_qa_api.py` | `controller/chat/messages_api.py` + `controller/qa/qa_api.py` | 拆分：带 session 进 `chat/`，无 session 进 `qa/` |
| `controller/evaluation/eval_set_api.py` | `controller/evaluation/{dataset,question}_api.py` | 拆分 |
| `controller/evaluation/evaluation_api.py` | `controller/evaluation/{run,result}_api.py` | 拆分 |
| `controller/configuration/prompt_template_manage_api.py` | `controller/prompt/prompt_api.py` | 仅业务 prompt |
| `controller/configuration/qa_config_defaults_api.py` | `controller/config/qa_config_defaults_api.py` | 无 |
| `controller/configuration/rag_graph_api.py` | `controller/config/qa_config_defaults_api.py`（合并） | mermaid 端点并入 |

#### Frontend

| rag_workbench | lite_graph_rag | 改造点 |
|---|---|---|
| `web/src/pages/chat/DocumentRetrieval.vue` | 同名 | 12 个 section 改造（见 §10.1） |
| `web/src/pages/chat/FeedbackStats.vue` | 同名 | 无 |
| `web/src/pages/chat/RagFlowPage.vue` | 同名 | 端点改名 |
| `web/src/pages/evaluation/EvalHistory.vue` | 同名 | 无 |
| `web/src/pages/evaluation/EvalSetManager.vue` | 同名 | 无 |
| `web/src/pages/configuration/PromptTemplateManage.vue` | 同名 | 删 LLM provider 字段 |
| `web/src/pages/configuration/QAConfigDefaults.vue` | 同名 | LLM/Rerank/Embedding 下拉调 studio admin |
| `web/src/pages/auth/{Login,Register}.vue` | 同名 | 无 |
| `web/src/composables/useDocumentQAConversation.ts` | 同名 | 新增 `node_progress` chunk 处理 |
| `web/src/composables/useIncrementalMarkdown.ts` | 同名 | 无 |
| `web/src/services/chat/{chatApi,documentQAApi}.ts` | 同名 | 端点路径已对齐，无需改 |
| `web/src/services/evaluation/*.ts` | 同名 | 无 |
| `web/src/services/configuration/{qaConfigApi,promptTemplateApi,ragGraphApi}.ts` | 同名 | 无 |
| `web/src/stores/qaSessionStore.ts` + `user.ts` | 同名 | 无 |
| — | `web/src/pages/knowledge_base/KnowledgeBaseManage.vue` | **NEW** |
| — | `web/src/components/kb/KbSelector.vue` | **NEW** |
| — | `web/src/services/knowledge_base/kbApi.ts` | **NEW** |
| — | `web/src/stores/kbStore.ts` | **NEW** |

#### Tests / 配置 / 文档

| rag_workbench | lite_graph_rag | 改造点 |
|---|---|---|
| `api/tests/conftest.py` | `api/tests/conftest.py` | 删 pipeline / resource fixture；新增 `studio_mock` / `data_hub_mock` |
| `api/tests/services/chat/*` | `api/tests/unit/*` | LLM 调用 mock 改为 `studio_mock` |
| `api/tests/services/graph/*` | `api/tests/unit/test_graph_nodes.py` | 同上 |
| `api/tests/controller/chat/*` | `api/tests/integration/*` | 用 mock 装上游 |
| `api/tests/controller/evaluation/*` | `api/tests/integration/test_eval_api.py` | 同上 |
| `api/.env.example` | `api/.env.example` | 新增 STUDIO_*/DATA_HUB_* 变量 |
| `api/pyproject.toml` | `api/pyproject.toml` | 重写：删 pymilvus/dashvector/transformers/torch/dashscope/zai-sdk 等；新增两个 SDK |
| 各类 `scripts/*` | `scripts/*` | 精简，去掉与 pipeline 启动相关脚本 |
| `docs/` 评估 / 记忆相关 | `docs/` | 选择性搬迁 |

### 12.2 明确删除清单（**不进**本仓）

> 这些文件被 lite_llm_studio / lite_data_hub 取代，**Phase C 完成前必须从代码库中彻底移除，避免后续混淆**。

#### 后端（services / controllers / models）

| 删除路径 | 替代方 |
|---|---|
| `api/src/services/pipeline/engine/llm/**` | lite_llm_studio `services/providers/llm/**` |
| `api/src/services/pipeline/engine/embedding/**` | lite_llm_studio `services/providers/embedding/**` |
| `api/src/services/pipeline/engine/rerank/**` | lite_llm_studio `services/providers/rerank/**` |
| `api/src/services/pipeline/engine/loaders/**` | lite_data_hub `services/loaders/**` |
| `api/src/services/pipeline/engine/chunks/**` | lite_data_hub `services/chunkers/**` |
| `api/src/services/pipeline/engine/vector_store/**` | lite_data_hub `services/vector_stores/**` |
| `api/src/services/pipeline/engine/collection/**` | lite_data_hub `services/collections/**` |
| `api/src/services/pipeline/{chunk_document,collection_func,embedding_document,load_document,vector_store_service}.py` | lite_data_hub 对应 ingest / collection / vector 业务 |
| `api/src/services/resource/**`（全 6 个 service） | lite_data_hub `services/resource/**` |
| `api/src/services/configuration/llm_config_service.py` | lite_llm_studio admin |
| `api/src/services/configuration/embedding_model_service.py` | lite_llm_studio admin |
| `api/src/services/configuration/rerank_config_service.py` | lite_llm_studio admin |
| `api/src/services/configuration/document_loaders_service.py` | lite_data_hub admin |
| `api/src/services/configuration/chunk_strategy_service.py` | lite_data_hub admin |
| `api/src/services/configuration/vector_database_service.py` | lite_data_hub admin |
| `api/src/controller/pipeline/**`（全部） | lite_data_hub 相应路由（primitive + ingest） |
| `api/src/controller/resource/**`（全部） | lite_data_hub `/v1/collections/{id}/documents`、`/chunks`、`/documents/{id}` |
| `api/src/controller/configuration/{llm_config,embedding_model,rerank_config,document_loaders,chunk_strategy,vector_database}_api.py` | 对应 infra 仓 admin |
| `api/src/models/{llm_config,embedding_model,rerank_config,document_loader,chunking_strategy,vector_database,collection_metadata}.py` | 模型迁到对应 infra 仓 |
| `api/src/schemas/pipeline/**`、`api/src/schemas/resource/**` | 同上 |
| `api/src/schemas/configuration/dto/{llm_*,embedding_*,rerank_*,document_loader_*,chunking_strategy_*,vector_database_*}.py` | 同上 |

#### 前端（pages / services）

| 删除路径 | 替代方 |
|---|---|
| `web/src/pages/configuration/{LLMConfig,EmbeddingModels,RerankModels,Loaders,ChunkingStrategies,VectorDatabases}.vue` | studio / data_hub 各自的 admin UI |
| `web/src/pages/pipeline/{DocumentLoad,DocumentChunk,DocumentEmbed,VectorStore,CollectionFunc,VectorRetrieval}.vue` | data_hub admin UI |
| `web/src/pages/resource/**` | data_hub admin UI |
| `web/src/services/configuration/{llmConfigApi,embeddingModelApi,rerankModelApi,documentLoaderApi,chunkStrategyApi,vectorDatabaseApi}.ts` | 调 studio / data_hub admin 时，由各自前端工程承担 |
| `web/src/services/pipeline/**`、`web/src/services/resource/**` | 同上 |

#### 脚本 / 部署

| 删除路径 | 备注 |
|---|---|
| `scripts/setup/install.{sh,bat}`（PyTorch 安装） | 本仓不依赖 torch / transformers |
| `deploy/milvus/`（如果保留） | 由 data_hub 仓维护 |

---

## 13. Phase D 架构预留（专章）

> Phase C 完成时只要求"建文件 + 类 / 函数签名 + docstring"，**不实现业务逻辑**。本节给出三子阶段的"接口签名 + 表用法 + UI hook"三层骨架。

### 13.1 D1 — Parent-Child Chunking

#### 接口签名

`api/src/services/ingest/parent_child.py`：

```python
"""
Parent-Child 切块：父块（大）+ 子块（小）；检索命中子块后回查父块作为 context。
"""

async def run_parent_child(
    *,
    session: AsyncSession,
    kb_id: int,
    collection_id: str,
    file: Any,
    loader: str,
    parent_chunk_size: int = 2000,
    parent_overlap: int = 200,
    child_chunk_size: int = 400,
    child_overlap: int = 50,
) -> str:
    """
    流程：
      1. data_hub.parse(file, loader) → structured_text
      2. 本地按 parent_chunk_size 切父块 → 写 PipelineChunk(level=0 表父; 也可改 level=1，
         约定见 raptor.py：本子策略下 parent_chunk_id=NULL 即为根)
      3. 对每个父块再切子块 → studio.embed → data_hub.upsert(metadata={parent_chunk_id, kb_id, ...})
      4. （可选）父块自身也 embed + upsert（便于父块直接检索）
    返回：rag 侧 ingest_task_id
    """
    raise NotImplementedError("D1 预留")
```

#### 表用法

`PipelineChunk`：

- 父块行：`level=0`, `parent_chunk_id=NULL`, `datahub_chunk_id` 可空（父块不必入向量库；若入则记录）
- 子块行：`level=0`, `parent_chunk_id=<父块 id>`, `datahub_chunk_id=<对应 data_hub chunk id>`

检索阶段在 `SimilaritySearchService._expand_pipeline_parent_chunks`：

```python
# 命中子块（metadata 含 pipeline_chunk_id）→ 回查父块 text
parent_ids = {row["parent_chunk_id"] for row in hits if row.get("parent_chunk_id")}
stmt = select(PipelineChunk).where(PipelineChunk.id.in_(parent_ids))
parents = (await session.execute(stmt)).scalars().all()
# 把 parents.text 替换原 hits.content（保留 score）
```

#### UI hook

- `KnowledgeBaseManage.vue` 创建/编辑 KB 时新增 `settings.advanced_strategy ∈ {parent_child, raptor, graph_rag, off}` 下拉。
- 摄入对话框：若 settings 已选 advanced_strategy，"上传文档"自动调 `/knowledge-bases/{id}/ingest/advanced` 而非 `/ingest`。

#### 验收（路线图 §3 Phase D1）

- 上传长篇小说 PDF，对比 simple vs parent_child 的检索精度与答案完整性。

### 13.2 D2 — RAPTOR（递归摘要树）

#### 接口签名

`api/src/services/ingest/raptor.py`：

```python
"""
RAPTOR：叶子块 → 聚类 → 摘要 → 再聚类 → 再摘要 → ... 形成多 level 树。
检索时 collapsed tree（同 collection 多 level），命中高层节点按需展开下层。
"""

async def run_raptor(
    *,
    session: AsyncSession,
    kb_id: int,
    collection_id: str,
    file: Any,
    loader: str,
    leaf_chunk_size: int = 400,
    leaf_overlap: int = 50,
    cluster_size: int = 5,
    max_levels: int = 3,
    summary_max_tokens: int = 400,
) -> str:
    """
    流程：
      1. parse → 叶子切块（level=0）→ embed → upsert
         PipelineChunk(level=0, parent_chunk_id=NULL, datahub_chunk_id=...)
      2. for level in 1..max_levels:
           leaf_embeddings = 从本仓 PG 或缓存读取上一层向量
           clusters = KMeans(n_clusters=ceil(len(prev)/cluster_size)).fit_predict(leaf_embeddings)
           for cluster_id in clusters:
               cluster_texts = [prev_level.text for prev_level in cluster]
               summary = studio.chat_completion(fast_llm, "请汇总以下文段：" + cluster_texts) → str
               summary_vec = studio.embed(summary)
               data_hub.upsert(collection_id, [{vector:summary_vec, text:summary,
                                                 metadata:{level, parent_chunk_id, pipeline_chunk_id, kb_id}}])
               PipelineChunk(level=k, parent_chunk_id=<上一层中第一个或代表块 id>, datahub_chunk_id=...)
           若 len(clusters) <= 1 → break
      3. 返回 ingest_task_id
    """
    raise NotImplementedError("D2 预留")
```

#### 表用法

`PipelineChunk` 树形：

- `level=0`：叶子（小块）；`parent_chunk_id` 指向 level=1 的代表节点（命中 level>0 时按 BFS 取所有 children）
- `level=k`：摘要块；`parent_chunk_id` 指向 level=k+1 的父
- 全部 level 都 upsert 到同一个 data_hub collection，**靠 metadata.level 区分**
- 检索时 SimilaritySearchService 拿到 hits 后，按 `metadata.level + parent_chunk_id` 决定 collapsed tree 展开策略：
  - 简单策略：保留原 hit text；
  - 复杂策略：命中 level≥1 节点时，BFS 子树拉 top-3 叶子拼接

依赖：`pyproject.toml` 的 `graph-rag` extras 含 `scikit-learn`（KMeans）+ `numpy`。

#### UI hook

- `KnowledgeBaseManage.vue` 高级策略下拉项追加 "raptor"；展开后显示 cluster_size / max_levels / summary_max_tokens 参数表单。
- `DocumentRetrieval.vue` 引用面板显示每个 ref 的 `metadata.level`，便于人工调试"命中是叶子还是摘要节点"。

#### 验收（路线图 §3 Phase D2）

- 宏观问题（"主线剧情"、"主要矛盾"）答案质量优于 D1（人工对比 5 个 query）。

### 13.3 D3 — Graph RAG

#### 接口签名

`api/src/services/ingest/graph_rag.py`：

```python
"""
Graph RAG：每块抽取 (entity, relation, entity) 三元组，写入 GraphNode / GraphEdge。
检索：向量召回 + 图扩展（BFS 邻居）+ rerank。

实体抽取 prompt 模板（中文）：
'''
请从以下文段中抽取实体与关系，输出 JSON 数组，每项形如：
[
  {"src": "实体A", "src_type": "person", "relation": "联系类型", "dst": "实体B", "dst_type": "org"}
]
要求：
1. 实体类型限于 person/org/location/concept/work/time
2. 关系用 2-8 个汉字描述（如 "出生于"、"领导"、"反对"）
3. 不确定时跳过，不要捏造
文段：{chunk_text}
'''
"""

async def run_graph_rag(
    *,
    session: AsyncSession,
    kb_id: int,
    collection_id: str,
    file: Any,
    loader: str,
    chunk_size: int = 600,
    chunk_overlap: int = 100,
    extraction_llm_id: int,
) -> str:
    """
    流程：
      1. parse → chunk → embed → data_hub.upsert（含 metadata.node_ids 占位 [], 抽取完再 PATCH metadata）
      2. for chunk in chunks:
           triples = studio.chat_completion(extraction_llm, EXTRACTION_PROMPT.format(...)) → JSON
           for triple in triples:
               src_node = upsert_graph_node(kb_id, type=src_type, name=src)
               dst_node = upsert_graph_node(kb_id, type=dst_type, name=dst)
               upsert_graph_edge(kb_id, src=src_node.id, dst=dst_node.id, relation=relation,
                                 properties={"chunk_id": chunk.datahub_chunk_id})
               node_ids.add(src_node.id); node_ids.add(dst_node.id)
           # 更新 data_hub chunk metadata，附 node_ids
           data_hub.upsert(collection_id, [{vector:None, text:None, metadata={node_ids:[...]}}],
                           idempotency_key=...)（or update 接口）
    """
    raise NotImplementedError("D3 预留")


async def upsert_graph_node(session, kb_id: int, type: str, name: str) -> GraphNode: ...
async def upsert_graph_edge(session, kb_id: int, src: int, dst: int, relation: str, properties: Dict) -> GraphEdge: ...
```

`api/src/services/retrieval/graph_expand.py`：

```python
class GraphExpandService(BaseService):
    """
    检索：
      1. 向量召回 → seed_chunk_ids
      2. 反查每个 chunk 的 metadata.node_ids → seed_nodes
      3. BFS 1-2 跳邻居 → neighbor_nodes
      4. neighbor_nodes → 反查 chunks（按 GraphEdge.properties.chunk_id 或 metadata.node_ids 反向索引）
      5. 与 seed_chunks 合并 → rerank
    可选 Neo4j：若 .env 有 `NEO4J_URI`，BFS 改走 Cypher `MATCH p=(n)-[*1..2]-(m) RETURN p`。
    """

    async def expand(self, *, query: str, kb_id: int, seed_chunk_ids: List[str], depth: int = 1, max_neighbors: int = 20) -> List[Dict]:
        raise NotImplementedError("D3 预留")
```

#### 表用法

- `GraphNode(id, kb_id, type, name, properties)`：唯一键建议 `(kb_id, type, name)`，便于幂等 upsert
- `GraphEdge(id, kb_id, src_node_id, dst_node_id, relation, properties)`：`properties.chunk_id` 记录来源 chunk，便于反查
- data_hub chunk `metadata.node_ids: List[int]`：本仓侧逻辑写入；data_hub 不感知字段含义

可选 Neo4j：`pyproject.toml` `graph-rag` extras 已含 `neo4j>=5.20`；启用时 `_use_neo4j()` helper 优先 Cypher，回落 PG。

#### UI hook

- `KnowledgeBaseManage.vue` 高级策略下拉追加 "graph_rag"；展开显示抽取 LLM 选择器（调 studio admin 拉 LLM 列表）。
- `DocumentRetrieval.vue` 引用面板：每个 ref 显示 `node_ids` 标签；点击可弹出 "关系图迷你视图"（v0.1 可纯文本 list）。

#### 验收（路线图 §3 Phase D3）

- 人物关系类问题（"宝玉和黛玉的关系"、"林冲投奔梁山"）答案精度优于 D2（人工对比 5 个 query）。

---

## 14. 测试要求

### 14.1 关键 pytest fixture

`api/tests/conftest.py`（关键片段）：

```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from httpx import AsyncClient
from src.main import app

@pytest.fixture
def studio_mock(monkeypatch):
    """全局替换 StudioClient 单例为 mock。"""
    mock = MagicMock()
    mock.chat_completion = AsyncMock(return_value=_FakeChatResp("ok"))
    mock.chat_completion_stream = AsyncMock(return_value=_async_iter([
        _FakeChunk(content="hello"), _FakeChunk(content=" world"),
    ]))
    mock.embed = AsyncMock(return_value=[[0.1] * 768])
    mock.rerank = AsyncMock(return_value=_FakeRerankResp())
    monkeypatch.setattr("src.clients.studio.get_studio_client", lambda: mock)
    return mock

@pytest.fixture
def data_hub_mock(monkeypatch):
    """全局替换 DataHubClient 单例为 mock。"""
    mock = MagicMock()
    mock.search = AsyncMock(return_value={"results": [], "total": 0})
    mock.upsert = AsyncMock(return_value={"upserted": 0})
    mock.parse = AsyncMock(return_value={"text": "fake parsed text", "metadata": {}})
    mock.list_collections = AsyncMock(return_value=[])
    mock.get_collection = AsyncMock(return_value={"id": "col-1", "name": "demo"})
    mock.ingest_upload = AsyncMock(return_value={"job_id": "job-1", "status": "PENDING"})
    mock.get_ingest_job = AsyncMock(return_value={"job_id": "job-1", "phase": "DONE", "progress": 1.0})
    monkeypatch.setattr("src.clients.data_hub.get_data_hub_client", lambda: mock)
    return mock

@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac

@pytest.fixture
def auth_headers(monkeypatch):
    """跳过 JWT 鉴权：直接注入 fake user。"""
    monkeypatch.setattr("src.core.auth_middleware.AuthMiddleware._is_exempt_path", staticmethod(lambda _: True))
    return {"X-Test-User-Id": "1"}
```

### 14.2 必须覆盖的场景

| 模块 | 用例 | 覆盖文件 |
|---|---|---|
| chat 多轮 + 流式 + retrieval detail | 创建 session → 提问 → SSE 拿全部 chunk → 落 message_pair → 拉 retrieval-details | `tests/integration/test_chat_api.py`、`test_qa_stream_api.py` |
| QA 单轮 | `POST /qa/ask`：session_id=None，不写表 | `tests/integration/test_qa_api.py` |
| KB CRUD + saga 补偿 | 创建 KB 时 data_hub.get_collection 抛 404 → KB 写表回滚 | `tests/unit/test_kb_service.py`、`tests/integration/test_kb_api.py` |
| similarity_search 编排正确性 | 多 collection 顺序检索 + RRF 合并 + 命中 pipeline_chunk_id 回查父块 | `tests/unit/test_similarity_search.py` |
| memory 4-rule denoise + dedup + relevance | 喂混合短/长/低价值/重复历史 → 验证保留与剔除集 | `tests/unit/test_memory_builder.py`（搬迁） |
| LangGraph 节点流转 | resolve_config → classify_intent(chitchat) → early_return；resolve → ... → retrieve(empty) → early_return；正常路径全链 | `tests/unit/test_graph_nodes.py` |
| evaluation 含 RAGAS | run 创建 → mock studio.chat / embed → 验证 Phase 1 / Phase 2 指标都写入 | `tests/integration/test_eval_api.py` |
| SDK mock 隔离 | 任何用例不真实调用上游：所有依赖都通过 `studio_mock` / `data_hub_mock` fixture 注入 | 全部 |

### 14.3 `tests/` 目录结构

```
api/tests/
├── conftest.py
├── fixtures/
│   ├── __init__.py
│   ├── studio_mock.py             # 共享 chat / embed / rerank 假数据
│   └── data_hub_mock.py           # 共享 search / upsert / ingest 假数据
├── unit/
│   ├── test_chat_qa_service.py
│   ├── test_chat_session_service.py
│   ├── test_memory_builder.py
│   ├── test_graph_nodes.py
│   ├── test_similarity_search.py
│   ├── test_kb_service.py
│   ├── test_qa_config_resolver.py
│   ├── test_studio_client.py        # circuit breaker / retry / 透传 X-Request-Id
│   └── test_data_hub_client.py
└── integration/
    ├── test_chat_api.py
    ├── test_qa_api.py
    ├── test_qa_stream_api.py
    ├── test_kb_api.py
    ├── test_eval_api.py
    └── test_config_api.py
```

运行：

```bash
cd api
uv sync --extra dev
uv run pytest -q                    # 全部
uv run pytest -q tests/unit         # 仅单测
uv run pytest -q -k "kb"            # 关键字过滤
```

---

## 15. 本地启动 & 验收 checklist

### 15.1 一次性启动步骤

```bash
# 1. clone 三仓
git clone git@github.com:rexlin600/lite_llm_studio.git
git clone git@github.com:rexlin600/lite_data_hub.git
git clone git@github.com:rexlin600/lite_graph_rag.git

# 2. 准备 PostgreSQL：单实例三 database
# 推荐用本仓 deploy/postgres/init.sql；或手工执行：
#   CREATE DATABASE llm_studio_db; CREATE USER llm_user WITH PASSWORD '...';
#   GRANT ALL ON DATABASE llm_studio_db TO llm_user;
#   (data_hub_db / rag_db 同理)

# 3. 启 lite_llm_studio
cd lite_llm_studio && cp .env.example .env  # 填 JWT_SECRET_KEY、PROVIDER_API_KEYS
docker compose up -d
# 管理员登录后台 → 创建 LLM/Embedding/Rerank 配置 → 创建 2 个 VK：
#   - VK_FOR_RAG    （给 lite_graph_rag 用）
#   - VK_FOR_DATAHUB（给 lite_data_hub 用，用于 semantic chunking 内部 embed）

# 4. 启 lite_data_hub
cd ../lite_data_hub && cp .env.example .env
# 填 STUDIO_BASE_URL、STUDIO_VK=VK_FOR_DATAHUB、MILVUS_HOST 等
docker compose up -d
# 管理员后台 → 录入 Milvus/Chroma 连接 → 录入 loader/chunker → 创建 Service Token：
#   - SERVICE_TOKEN_FOR_RAG （给 lite_graph_rag 用）

# 5. 启本仓 lite_graph_rag
cd ../lite_graph_rag && cp .env.example .env
# 填：JWT_SECRET_KEY、STUDIO_VK=VK_FOR_RAG、DATA_HUB_SERVICE_TOKEN=SERVICE_TOKEN_FOR_RAG
#     DB_HOST/DB_PORT/DB_USER/DB_PASSWORD=rag_user/rag_db
docker compose up -d

# 6. 初始化（首次启动 lifespan 会自动跑 init_db + init_data 默认 admin/QA 默认配置）
curl http://localhost:8000/health    # → {"status":"healthy","database":"connected"}

# 7. 浏览器访问 → http://localhost:9999
#    登录 admin/<INIT_ADMIN_PASSWORD> → 修改密码
#    在 "QA 默认配置" 中绑定 studio 已建好的 LLM/Rerank/Embedding
#    在 "知识库" 中创建第一个 KB，绑定 data_hub 的 collection_id
#    上传一个 PDF → 等 data_hub ingest job DONE
#    回到 /chat → 选 KB → 提问 → 看到答案带 [doc:N] 引用 ✓
```

### 15.2 验收 checklist

#### Phase C 核心验收（对齐路线图 §3 / §7）

- [ ] `docker compose up -d` 一键拉起 rag 进程；`health` 返回 healthy
- [ ] 三仓共用 PG 但各自独立 database，rag_user 无权 `SELECT` data_hub_db / llm_studio_db（`pg_hba.conf` + `GRANT` 检查）
- [ ] 启动期缺失 `JWT_SECRET_KEY` / `STUDIO_VK` / `DATA_HUB_SERVICE_TOKEN` 任一变量 → 进程拒绝启动并打印明确错误
- [ ] 注册 + 登录返回 JWT；带 token 访问 `/chat/sessions` 通过；不带 token → 401
- [ ] role=user 的账号访问 `/admin/*`（如有）→ 403
- [ ] 创建 KB → 自动调 `data_hub.get_collection` 校验；故意填不存在的 collection_id → KB 创建失败（不留垃圾数据）
- [ ] 上传 PDF → 异步 ingest job 不阻塞 API；前端轮询 job 状态拿到 DONE
- [ ] 选 KB 提问 → SSE 流正常 → 答案带 `[doc:N]` 引用 → 引用面板能查 raw_content
- [ ] 多轮对话：第二轮带代词 / 省略主语 → 后端日志可见"查询重写=采用"
- [ ] 关闭 fast_llm（移除 fast_llm_config_id）→ 重写自动跳过，不报错
- [ ] 启用 rerank → 后端日志有 `[精排]` 段；启用 query_expansion → 日志有 `[查询扩展] 变体数=N`
- [ ] evaluation 跑 run，开 `judge_enabled` → run 完成后 RAGAS avg_* 字段写入
- [ ] 关掉 data_hub → 触发问答 → 5 次失败后 circuit breaker OPEN，调用直接 503；30s 后半开恢复
- [ ] 关掉 studio → 同上
- [ ] 一次 chat 请求的 `X-Request-Id` 在 rag / data_hub / studio 三仓日志可 grep 到同一 ID
- [ ] `pytest -q` 全绿（含 mock 单测 + 集成测）
- [ ] git tag `v1.0.0-baseline`

#### Phase D 子阶段验收（独立串行）

- [ ] D1：小说 PDF 选 parent_child 上传 → 检索命中子块时回查父块；对比 simple 策略，宏观问题答案质量更优
- [ ] D2：同一文档选 raptor → 多 level upsert 成功（data_hub 内 metadata.level 可查）；宏观问题答案质量优于 D1
- [ ] D3：人物关系类语料选 graph_rag → GraphNode / GraphEdge 正确写入；"宝玉和黛玉的关系"答案精度优于 D2

---

> **结束语**：手册到此覆盖 Phase C 全量 + Phase D 架构预留。任何超出此范围的改动（新 Provider、新 chunker 策略、admin UI 联动）按"先 PR 改路线图 / 再升级 SDK contract / 最后落地代码"的顺序进行，避免本仓与上游 infra 仓出现版本错配。

