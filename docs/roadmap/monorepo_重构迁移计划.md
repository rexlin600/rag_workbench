# Monorepo 重构迁移计划

| 项 | 内容 |
|---|---|
| 版本 | v4.0 |
| 更新日期 | 2026-05-25 |
| 策略 | Monorepo with independent services — 同仓三服务，HTTP 互调，渐进替代 lite_original |
| 参考基线 | `lite_original/`（现有完整实现，迁移期保持可运行）|

---

## 1. 决策背景

当前项目（`lite_original/`）是单体应用：单一 FastAPI 后端 + 单一 Vue 前端。目标是将其拆分为三个**职责独立、可独立部署**的服务，通过 HTTP API 互调，最终完全替代 `lite_original`。

### 核心原则

| 原则 | 说明 |
|---|---|
| 每个服务自成体系 | 各服务有独立的 FastAPI 后端 + Vue 3 前端 + 独立数据库 |
| HTTP 调用替代函数调用 | 服务间通过 HTTP/SSE 通信，不共享代码库（Python import 跨服务） |
| 调用方向单向 | `lite_graph_rag` → `lite_data_hub` → `lite_llm_studio`（不得反向依赖）|
| lite_original 只读基线 | 迁移期间不破坏其可运行状态，作为参考实现 |
| 最终完全替代 | `lite_original` 不长期共存，三服务稳定后彻底废弃 |

---

## 2. 总体架构

```
┌─────────────────────────────────────────────────────────────────┐
│  用户浏览器                                                      │
│  ├── RAG 业务 UI        (lite_graph_rag/web)                    │
│  ├── Data Hub Admin UI  (lite_data_hub/web)                     │
│  └── LLM Studio Admin UI(lite_llm_studio/web)                   │
└──────────┬────────────────────┬────────────────────┬────────────┘
           │                    │                    │
           ▼                    ▼                    ▼
┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
│  lite_graph_rag  │  │  lite_data_hub   │  │  lite_llm_studio │
│  :8000           │─→│  :8100           │─→│  :8200           │
│                  │─────────────────────→  │                  │
└──────────────────┘  └──────────────────┘  └──────────────────┘
           │                    │                    │
           ▼                    ▼                    ▼
┌─────────────────────────────────────────────────────────────────┐
│  PostgreSQL（单实例，三个独立 Database）                          │
│  ├── rag_db          ├── data_hub_db     ├── llm_studio_db      │
└─────────────────────────────────────────────────────────────────┘
                       ┌──────────────────────────────────────────┐
                       │  MinIO / S3（文档原始文件存储）            │
                       │  Milvus / Chroma（向量数据库）             │
                       │  Provider 池（OpenAI / Qwen / ...）       │
                       └──────────────────────────────────────────┘
```

### 服务调用链

```
lite_graph_rag ──→ lite_llm_studio     # LLM 推理 / Rerank
lite_graph_rag ──→ lite_data_hub       # 文档检索 / Collection 查询
lite_data_hub  ──→ lite_llm_studio     # Embedding 生成
```

---

## 3. 各服务定位与职责

### 3.1 `lite_llm_studio`（端口 8200）

**定位：** 类 LiteLLM 的 AI 模型网关，统一管理所有外部 AI 供应商，对上游提供标准 OpenAI 兼容接口。

**后端职责（FastAPI）：**
- 供应商与模型配置管理（LLM / Embedding / Rerank）
- 标准 OpenAI 兼容代理接口（`/v1/chat/completions`、`/v1/embeddings`、`/v1/rerank`）
- API Key 管理与安全脱敏
- 厂商特定参数透传（`provider_extra`、`extra_headers`）
- 模型连通性测试端点
- o-系列模型自动路由（`max_completion_tokens`）

**前端职责（Vue 3）：**
- 供应商列表与模型注册
- API Key 配置与测试
- 请求路由规则管理

**数据库：** `llm_studio_db`

**对外 HTTP API（供 lite_data_hub / lite_graph_rag 调用）：**
```
POST /v1/chat/completions    # OpenAI 兼容 LLM 接口（支持 stream）
POST /v1/embeddings          # OpenAI 兼容 Embedding 接口
POST /v1/rerank              # Rerank 接口
GET  /api/v1/models          # 已注册模型列表
GET  /api/v1/providers       # 已注册供应商列表
```

---

### 3.2 `lite_data_hub`（端口 8100）

**定位：** 文档数据处理平台，负责文档全生命周期管理（加载 → 切块 → 向量化 → 存储 → 检索），embedding 能力通过调用 `lite_llm_studio` 获取。

**后端职责（FastAPI）：**
- 文档上传、解析与格式管理（14+ 格式）
- 切块策略管理与执行（simple / layered / semantic / no_chunk）
- 向量化 pipeline（调用 `lite_llm_studio /v1/embeddings`）
- Collection 与向量库管理（Milvus / Chroma / DashVector）
- 相似性检索 API（semantic / BM25 / hybrid RRF）
- 文档存储与 MinIO/S3 集成

**前端职责（Vue 3）：**
- 文档上传与管理界面
- 切块策略配置
- 向量化状态与进度
- Collection 浏览器与管理

**数据库：** `data_hub_db`

**对外 HTTP API（供 lite_graph_rag 调用）：**
```
POST /api/v1/search                      # 相似性检索（semantic/bm25/hybrid）
GET  /api/v1/collections                 # Collection 列表
GET  /api/v1/collections/{id}            # Collection 详情
POST /api/v1/collections/{id}/search     # 指定 Collection 检索
GET  /api/v1/documents                   # 文档列表
POST /api/v1/pipeline/run                # 触发文档 pipeline（加载→切块→向量化）
```

**依赖：**
- 调用 `lite_llm_studio` 获取 embedding（`POST /v1/embeddings`）

---

### 3.3 `lite_graph_rag`（端口 8000）

**定位：** Advanced RAG 系统，基于 LangGraph 编排完整 RAG 链路（记忆 → 查询重写 → 检索 → 重排 → 生成），依赖 `lite_data_hub` 提供检索能力，依赖 `lite_llm_studio` 提供 LLM 和 Rerank 能力。

**后端职责（FastAPI）：**
- 多轮会话管理（创建、分页查询、软删除）
- LangGraph RAG 主链路（classify_intent → build_memory → rewrite_query → retrieve → rerank → answer）
- 查询扩展（Multi-Query）
- 会话摘要与记忆管线（去噪 / 去重 / 相关性筛选）
- 评估任务管理（RAGAS Judge、ROUGE-L）
- SSE 流式响应推送

**前端职责（Vue 3）：**
- 对话主界面（流式渲染、引用卡片、思维链展示）
- RAG 流程可视化（LangGraph DAG）
- 评估 Dashboard（趋势图、雷达图）
- QA 配置管理（记忆 / 检索 / 答案参数）

**数据库：** `rag_db`

**依赖：**
- 调用 `lite_llm_studio` 进行 LLM 推理（`POST /v1/chat/completions`）
- 调用 `lite_llm_studio` 进行 Rerank（`POST /v1/rerank`）
- 调用 `lite_data_hub` 进行文档检索（`POST /api/v1/collections/{id}/search`）

---

## 4. 数据库划分

### 4.1 原则

PostgreSQL **单实例，三个独立 Database**：逻辑隔离、独立备份、未来可无缝分实例。

| Database | 归属服务 | 包含的表 |
|---|---|---|
| `llm_studio_db` | lite_llm_studio | llm_config, rerank_config, embedding_model, prompt_template（通用）, users（网关层用户）|
| `data_hub_db` | lite_data_hub | document_loaders, chunking_strategies, vector_database, collection_metadata, document（新增）|
| `rag_db` | lite_graph_rag | chat_sessions, messages, message_retrieval_details, qa_config_defaults, eval_sets, eval_questions, evaluation_tasks, evaluation_runs, evaluation_results, evaluation_baselines, users（RAG 层用户）|

### 4.2 跨库数据访问

跨服务数据访问**只通过 HTTP API**，不允许跨 Database 直接 SQL 查询。

| 需求 | 实现方式 |
|---|---|
| `lite_graph_rag` 需要 Collection 信息 | `GET /api/v1/collections/{id}`（调 `lite_data_hub`）|
| `lite_graph_rag` 需要 LLM 模型配置 | `GET /api/v1/models/{id}`（调 `lite_llm_studio`）|
| `lite_data_hub` 需要 Embedding 模型配置 | 本地 `data_hub_db` 存储配置，runtime 调用 `lite_llm_studio /v1/embeddings` |

---

## 5. 目录结构

```
rag_workbench/
├── lite_original/              ← 只读参考基线（迁移完成后废弃）
│   ├── api/
│   └── web/
│
├── lite_llm_studio/            ← LLM 网关服务
│   ├── backend/
│   │   ├── src/lite_llm_studio/
│   │   │   ├── main.py
│   │   │   ├── core/           ← config / database / auth / logging
│   │   │   ├── models/         ← SQLModel ORM（llm_config / rerank_config / embedding_model）
│   │   │   ├── schemas/        ← Pydantic v2 请求/响应
│   │   │   ├── controller/     ← FastAPI 路由
│   │   │   │   ├── proxy/      ← /v1/chat/completions, /v1/embeddings, /v1/rerank
│   │   │   │   └── admin/      ← 供应商/模型/key 管理
│   │   │   └── services/
│   │   │       ├── proxy/      ← 代理转发逻辑（复用 lite_original LLM/Embedding/Rerank 策略）
│   │   │       └── admin/      ← 配置管理服务
│   │   └── pyproject.toml
│   ├── web/                    ← Vue 3 Admin UI
│   │   └── src/
│   │       ├── pages/          ← 供应商管理、模型配置、连通性测试
│   │       ├── components/
│   │       └── services/       ← axios + adminApi.ts
│   └── package.json
│
├── lite_data_hub/              ← 数据处理平台服务
│   ├── backend/
│   │   ├── src/lite_data_hub/
│   │   │   ├── main.py
│   │   │   ├── core/
│   │   │   ├── models/         ← document_loader / chunking_strategy / collection_metadata / vector_database
│   │   │   ├── schemas/
│   │   │   ├── controller/
│   │   │   │   ├── document/   ← 文档上传/管理
│   │   │   │   ├── pipeline/   ← 加载/切块/向量化 pipeline
│   │   │   │   ├── collection/ ← Collection 管理
│   │   │   │   └── search/     ← 检索 API
│   │   │   └── services/
│   │   │       ├── engine/     ← loaders / chunks / vectorstore（策略工厂）
│   │   │       ├── pipeline/   ← pipeline 编排
│   │   │       ├── search/     ← SimilaritySearchService
│   │   │       └── llm_studio_client.py  ← 调用 lite_llm_studio 的 HTTP client
│   │   └── pyproject.toml
│   ├── web/                    ← Vue 3 Admin UI
│   │   └── src/
│   │       ├── pages/          ← 文档管理、切块策略、Collection 浏览器
│   │       ├── components/
│   │       └── services/
│   └── package.json
│
├── lite_graph_rag/             ← Advanced RAG 系统服务
│   ├── backend/
│   │   ├── src/lite_graph_rag/
│   │   │   ├── main.py
│   │   │   ├── core/
│   │   │   ├── models/         ← chat_session / message / eval_* / qa_config_defaults
│   │   │   ├── schemas/
│   │   │   ├── controller/
│   │   │   │   ├── chat/       ← 会话/消息 CRUD
│   │   │   │   ├── rag/        ← document-qa SSE 端点
│   │   │   │   └── eval/       ← 评估任务管理
│   │   │   └── services/
│   │   │       ├── graph/      ← LangGraph: state / nodes / graph / router
│   │   │       ├── memory/     ← builder / formatter / summary
│   │   │       ├── chat/       ← 会话管理
│   │   │       ├── eval/       ← eval_judge / eval_metrics
│   │   │       ├── config/     ← QAConfigResolver
│   │   │       ├── data_hub_client.py     ← 调用 lite_data_hub 的 HTTP client
│   │   │       └── llm_studio_client.py   ← 调用 lite_llm_studio 的 HTTP client
│   │   └── pyproject.toml
│   ├── web/                    ← Vue 3 RAG 业务 UI
│   │   └── src/
│   │       ├── pages/          ← 对话界面、RAG 可视化、评估 Dashboard、QA 配置
│   │       ├── components/     ← 聊天组件、流式渲染、引用卡片
│   │       └── services/
│   └── package.json
│
├── docs/
│   ├── roadmap/
│   │   └── monorepo_重构迁移计划.md
│   └── sql/
│       ├── migrate.sql         ← lite_original schema 迁移（历史，仅参考）
│       └── migrate_down.sql
├── 功能迭代计划.md
└── CLAUDE.md
```

---

## 6. 服务间 HTTP Client 设计

每个服务通过专用 client 模块调用上游服务，不共享 Python 代码。

### 6.1 `llm_studio_client.py`（在 lite_data_hub 和 lite_graph_rag 中各有一份）

```python
# 示例：lite_graph_rag/backend/src/lite_graph_rag/services/llm_studio_client.py
import httpx
from typing import AsyncIterator, List

class LLMStudioClient:
    def __init__(self, base_url: str, timeout: float = 60.0):
        self._base_url = base_url
        self._timeout = timeout

    async def chat_completions(
        self, model: str, messages: list, stream: bool = False, **kwargs
    ) -> dict | AsyncIterator[str]:
        """调用 lite_llm_studio 的 OpenAI 兼容接口"""
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
            response = await client.post("/v1/chat/completions", json={
                "model": model,
                "messages": messages,
                "stream": stream,
                **kwargs,
            })
            response.raise_for_status()
            return response.json()

    async def embeddings(self, model: str, input: List[str]) -> List[List[float]]:
        """调用 lite_llm_studio 的 Embedding 接口"""
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
            response = await client.post("/v1/embeddings", json={"model": model, "input": input})
            response.raise_for_status()
            return [item["embedding"] for item in response.json()["data"]]

    async def rerank(self, model: str, query: str, documents: List[str], top_n: int) -> list:
        """调用 lite_llm_studio 的 Rerank 接口"""
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
            response = await client.post("/v1/rerank", json={
                "model": model, "query": query, "documents": documents, "top_n": top_n,
            })
            response.raise_for_status()
            return response.json()["results"]
```

### 6.2 `data_hub_client.py`（在 lite_graph_rag 中）

```python
# lite_graph_rag/backend/src/lite_graph_rag/services/data_hub_client.py
import httpx
from typing import List, Dict, Any

class DataHubClient:
    def __init__(self, base_url: str, timeout: float = 30.0):
        self._base_url = base_url
        self._timeout = timeout

    async def search(
        self,
        collection_id: str,
        query: str,
        top_k: int,
        mode: str = "hybrid",
        **kwargs,
    ) -> List[Dict[str, Any]]:
        """调用 lite_data_hub 的检索接口"""
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
            response = await client.post(f"/api/v1/collections/{collection_id}/search", json={
                "query": query, "top_k": top_k, "mode": mode, **kwargs,
            })
            response.raise_for_status()
            return response.json()["hits"]

    async def get_collection(self, collection_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
            response = await client.get(f"/api/v1/collections/{collection_id}")
            response.raise_for_status()
            return response.json()
```

### 6.3 环境变量配置

```bash
# lite_data_hub/.env
LLM_STUDIO_BASE_URL=http://localhost:8200
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/data_hub_db

# lite_graph_rag/.env
LLM_STUDIO_BASE_URL=http://localhost:8200
DATA_HUB_BASE_URL=http://localhost:8100
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/rag_db

# lite_llm_studio/.env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/llm_studio_db
```

---

## 7. 迁移阶段规划

### Phase 0 — 脚手架确认 ✅ 已完成

- [x] `lite_llm_studio/`：目录已建立，`package.json` 就位
- [x] `lite_data_hub/`：目录已建立，`pyproject.toml` 就位
- [x] `lite_graph_rag/`：目录已建立，`pyproject.toml` 就位

---

### Phase 1 — `lite_llm_studio` 后端 MVP

**目标：** 能独立运行，对外提供 OpenAI 兼容代理接口 + 供应商管理 API。

**实施要点：**

1. 建立 `lite_llm_studio/backend/` FastAPI 项目骨架
2. 从 `lite_original/api/src/services/pipeline/engine/llm/` 复制并适配 LLM 策略工厂（`ChatOpenAIExtended`、`LLMRunnable`、`LLMFactory`）
3. 从 `lite_original/api/src/services/pipeline/engine/embedding/` 复制 Embedding 策略工厂
4. 从 `lite_original/api/src/services/pipeline/engine/rerank/` 复制 Rerank 策略工厂
5. 从 `lite_original/api/src/models/llm_config.py`、`embedding_model.py`、`rerank_config.py` 复制并适配模型（指向 `llm_studio_db`）
6. 新建 `proxy/` controller：`/v1/chat/completions`（支持 stream）、`/v1/embeddings`、`/v1/rerank`
7. 新建 `admin/` controller：供应商/模型 CRUD、连通性测试
8. 建立 `llm_studio_db` 及对应表

**验收标准：**
```bash
cd lite_llm_studio/backend
uv sync && uv run uvicorn src.lite_llm_studio.main:app --port 8200
# ✅ POST /v1/chat/completions 可正常代理到 OpenAI/DeepSeek 等
# ✅ POST /v1/embeddings 可返回向量
# ✅ GET /api/v1/models 返回已注册模型列表
```

---

### Phase 2 — `lite_data_hub` 后端 MVP

**目标：** 能独立运行，提供文档 pipeline（加载→切块→向量化）和检索 API，embedding 通过调用 `lite_llm_studio` 获取。

**实施要点：**

1. 建立 `lite_data_hub/backend/` FastAPI 项目骨架
2. 从 `lite_original/api/src/services/pipeline/engine/` 复制 Loader / Chunk / VectorStore 策略工厂
3. 从 `lite_original/api/src/services/pipeline/similarity_search_service.py` 复制并改造检索服务：
   - 原：`__init__(self, session: AsyncSession)` 从 DB 查 embedding 配置
   - 新：embedding 操作改为调用 `LLMStudioClient.embeddings()`
4. 新建 `llm_studio_client.py`（调用 Phase 1 完成的 `lite_llm_studio`）
5. 新建 controller：document / pipeline / collection / search
6. 建立 `data_hub_db` 及对应表

**验收标准：**
```bash
cd lite_data_hub/backend
uv sync && uv run uvicorn src.lite_data_hub.main:app --port 8100
# ✅ 文档上传 → 切块 → 向量化 pipeline 跑通（调用 lite_llm_studio 的 embedding 接口）
# ✅ POST /api/v1/collections/{id}/search 返回检索结果
```

---

### Phase 3 — `lite_graph_rag` 后端 MVP

**目标：** 能独立运行，提供完整 RAG 对话能力（LangGraph 主链路 + 流式 SSE），调用 `lite_data_hub` 检索和 `lite_llm_studio` LLM。

**实施要点：**

1. 建立 `lite_graph_rag/backend/` FastAPI 项目骨架
2. 从 `lite_original/api/src/services/graph/` 复制 LangGraph state / nodes / graph / router
3. 改造 `nodes.py`：
   - `retrieve` 节点：原调用本地 `SimilaritySearchService`，改为调用 `DataHubClient.search()`
   - `answer` 节点：原调用本地 `LLMRunnable`，改为调用 `LLMStudioClient.chat_completions()`
   - `rerank` 节点：改为调用 `LLMStudioClient.rerank()`
4. 从 `lite_original/api/src/services/chat/memory/` 复制记忆管线（builder / formatter / summary）：
   - `builder.py` 中 embedding 相关调用改为 `LLMStudioClient.embeddings()`
5. 新建 `data_hub_client.py` 和 `llm_studio_client.py`
6. 从 `lite_original/api/src/controller/workflow/` 复制并适配 chat_api / document_qa_api
7. 建立 `rag_db` 及对应表

**验收标准：**
```bash
cd lite_graph_rag/backend
uv sync && uv run uvicorn src.lite_graph_rag.main:app --port 8000
# ✅ POST /api/v1/chat/sessions 创建会话
# ✅ POST /api/v1/document-qa 触发 RAG 流程，SSE 正常推送
# ✅ LangGraph astream_events 推送 node_progress 事件
```

---

### Phase 4 — 三服务前端

**目标：** 三个服务各建立 Vue 3 前端，对应功能从 `lite_original/web/` 迁移。

**分配：**

| 前端 | 从 `lite_original/web/src/` 迁移 | 新增 |
|---|---|---|
| `lite_llm_studio/web` | `pages/config/LLMConfig.vue`、`EmbeddingModel.vue`、`RerankConfig.vue`；LLMParametersEditor 组件 | 供应商管理页、连通性测试 UI |
| `lite_data_hub/web` | `pages/workflow/{Load,Chunk,Embed,VectorStore}.vue`；资源管理页（DocumentLoader、ChunkingStrategy 等）| Collection 浏览器、pipeline 进度 |
| `lite_graph_rag/web` | `pages/workflow/DocumentRetrieval.vue`（对话主界面）；`RagFlowPage.vue`；`pages/evaluation/`；`pages/config/QAConfigDefaults.vue`；全部 chat 组件 | — |

---

### Phase 5 — 集成验证与 lite_original 废弃

**目标：** 三服务联调通过，`lite_original` 退出。

**步骤：**
1. 端到端测试：上传文档 → 向量化（经 `lite_llm_studio`）→ 发起 RAG 问答（经 `lite_data_hub` 检索 + `lite_llm_studio` LLM）→ 对话历史正确保存
2. 性能基准对比（对照 `lite_original`）
3. `lite_original` 标记废弃，停止迭代
4. 后续可按需将三个服务提取为独立 repo（`git subtree split`）

---

## 8. 各服务 `pyproject.toml` 依赖规划

### 8.1 `lite_llm_studio/backend/pyproject.toml`

```toml
[project]
name = "lite-llm-studio"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "fastapi>=0.110",
    "uvicorn>=0.29",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "python-jose>=3.3",          # JWT
    "passlib>=1.7",
    "httpx>=0.27",               # 代理转发
    "langchain-openai>=0.2",     # ChatOpenAI / OpenAIEmbeddings
    "langchain-core>=0.3",
    "tiktoken>=0.7",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "ruff>=0.4", "black>=24.0"]
```

### 8.2 `lite_data_hub/backend/pyproject.toml`

```toml
[project]
name = "lite-data-hub"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "fastapi>=0.110",
    "uvicorn>=0.29",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "httpx>=0.27",               # 调用 lite_llm_studio
    "langchain-community>=0.3",
    "langchain-text-splitters>=0.3",
    "langchain-experimental>=0.3",
    "langchain-milvus>=0.1",
    "langchain-chroma>=0.1",
    "pymilvus>=2.4",
    "chromadb>=0.5",
    "rank-bm25>=0.2",
    "numpy<2.0",
    "pymupdf>=1.23",
    "pymupdf4llm>=0.0.5",
    "python-docx>=1.0",
    "python-pptx>=0.6",
    "openpyxl>=3.1",
    "boto3>=1.34",               # MinIO / S3
]

[project.optional-dependencies]
torch = ["torch>=2.6.0"]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "ruff>=0.4", "black>=24.0"]
```

### 8.3 `lite_graph_rag/backend/pyproject.toml`

```toml
[project]
name = "lite-graph-rag"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "fastapi>=0.110",
    "uvicorn>=0.29",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "httpx>=0.27",               # 调用 lite_llm_studio + lite_data_hub
    "langgraph>=0.4",
    "langchain-openai>=0.2",
    "langchain-core>=0.3",
    "tiktoken>=0.7",
    "numpy<2.0",
]

[project.optional-dependencies]
eval = ["ragas>=0.4.3", "rouge-score>=0.1.2"]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "ruff>=0.4", "black>=24.0"]
```

---

## 9. 开发启动命令

```bash
# 启动 lite_llm_studio（先启动，其他服务依赖它）
cd lite_llm_studio/backend
uv sync && uv run uvicorn src.lite_llm_studio.main:app --host 0.0.0.0 --port 8200 --reload

# 启动 lite_data_hub
cd lite_data_hub/backend
uv sync && uv run uvicorn src.lite_data_hub.main:app --host 0.0.0.0 --port 8100 --reload

# 启动 lite_graph_rag
cd lite_graph_rag/backend
uv sync && uv run uvicorn src.lite_graph_rag.main:app --host 0.0.0.0 --port 8000 --reload

# 前端（各服务独立）
cd lite_llm_studio/web && npm install && npm run dev    # 默认 :5173
cd lite_data_hub/web   && npm install && npm run dev    # 默认 :5174
cd lite_graph_rag/web  && npm install && npm run dev    # 默认 :5175
```

---

## 10. 当前状态

| 服务 | Phase | 后端状态 | 前端状态 | 下一步 |
|---|---|---|---|---|
| `lite_llm_studio` | Phase 0 ✅ → Phase 1 🔴 | 🟡 骨架已建（`lite_llm_studio/` 目录）| 🔴 未开始 | 建立 backend/ 项目，迁移 LLM/Embedding/Rerank 策略工厂 |
| `lite_data_hub` | Phase 0 ✅ → Phase 2 🔴 | 🟡 骨架已建 | 🔴 未开始 | 依赖 Phase 1 完成后启动 |
| `lite_graph_rag` | Phase 0 ✅ → Phase 3 🔴 | 🟡 骨架已建 | 🔴 未开始 | 依赖 Phase 1 + 2 完成后启动 |
| `lite_original` | — | ✅ 可运行（只读基线）| ✅ 可运行 | Phase 5 废弃 |

---

## 11. 功能迭代协同

新功能继续在 `lite_original/` 中落地迭代，迁移到对应新服务时直接携带。

| 即将落地的功能 | 迁移时归属 |
|---|---|
| Dense+BM25 并行检索（LangGraph `Send` API）| `lite_graph_rag` graph/nodes.py |
| HyDE 假设文档嵌入 | `lite_graph_rag` graph/nodes.py |
| Corrective RAG 循环 | `lite_graph_rag` graph/nodes.py + router.py |
| Small-to-Big 切块 | `lite_data_hub` engine/chunks/ |
| LangGraph Checkpointing | `lite_graph_rag` graph/graph.py |
| 文档原始文件 MinIO 存储 | `lite_data_hub` services/storage/ |
