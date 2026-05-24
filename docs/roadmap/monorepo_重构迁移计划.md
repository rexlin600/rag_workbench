# Monorepo 重构迁移计划

| 项 | 内容 |
|---|---|
| 版本 | v1.0 |
| 更新日期 | 2026-05-24 |
| 策略 | Monorepo with packages — 同仓拆包，渐进迁移，未来可零成本分仓 |

---

## 1. 仓库结构

```
rag_workbench/                    ← monorepo 根
├── lite_original/                ← 现有完整实现（参考基线，迁移期间只读）
│   ├── api/                      ← FastAPI 后端
│   ├── web/                      ← Vue 3 前端
│   └── scripts/                  ← 启停/备份脚本
├── packages/
│   ├── lite_studio/              ← 独立前端组件包（Vue 3 / TypeScript）
│   ├── lite_data_hub/            ← 独立数据管线包（Python）
│   └── lite_graph_rag/           ← 独立 RAG 编排包（Python / LangGraph）
├── docs/
│   └── roadmap/                  ← 本文档所在位置
├── 功能迭代计划.md
├── CLAUDE.md
└── .gitignore
```

---

## 2. 各包定位与边界

### 2.1 `lite_studio` — 前端 Studio 组件包

**技术栈：** Vue 3 / TypeScript / Tailwind CSS  
**定位：** 可独立发布的 npm 包，不依赖具体后端实现，通过配置注入 API base URL。

**迁移来源（`lite_original/web/src/`）：**

| 模块 | 迁移内容 | 优先级 |
|---|---|---|
| `pages/workflow/DocumentRetrieval.vue` | 对话 + 流式回答主界面 | P0 |
| `components/workflow/` | ChatMessage、AnswerRenderer、StreamItem | P0 |
| `composables/useDocumentQAConversation.ts` | 流式 SSE 核心逻辑 | P0 |
| `pages/workflow/RagFlowPage.vue` | LangGraph 流程可视化 | P1 |
| `pages/resource/` + `pages/config/` | 数据管理 + 配置页 | P2 |
| `services/documentQAApi.ts` | SSE API 封装 | P0 |

**包内目标结构：**
```
lite_studio/
├── src/
│   ├── components/        ← 通用 UI 组件
│   ├── composables/       ← 核心 hooks
│   ├── services/          ← API 封装层（可配置 baseURL）
│   └── index.ts           ← 包入口，导出所有公共组件
├── package.json
└── vite.config.ts
```

---

### 2.2 `lite_data_hub` — 数据管线包

**技术栈：** Python 3.10+ / FastAPI（可选）/ SQLModel  
**定位：** 独立可安装的 Python 包，封装文档处理全链路，不依赖 RAG 编排逻辑。

**迁移来源（`lite_original/api/src/`）：**

| 模块 | 迁移内容 | 优先级 |
|---|---|---|
| `services/workflow/loaders/` | 14 种格式 Document Loader（工厂模式） | P0 |
| `services/workflow/chunks/` | 4 种切块策略（工厂模式） | P0 |
| `services/workflow/embedding/` | HuggingFace / 阿里云 / 智谱 Embedding | P0 |
| `services/workflow/collection/` | Milvus / Chroma / DashVector 集合管理 | P0 |
| `services/workflow/store/` | 向量写入策略 | P1 |
| `services/workflow/similarity_search_service.py` | 语义/BM25/混合检索（去掉 RAG 依赖部分） | P1 |
| `models/` 中的数据类模型 | Document / Chunk / Collection 实体 | P1 |
| `controller/resource/` | 资源管理 HTTP 端点（可选，作为 standalone API） | P2 |

**包内目标结构：**
```
lite_data_hub/
├── src/lite_data_hub/
│   ├── loaders/           ← Document Loader factory
│   ├── chunks/            ← Chunking strategy factory
│   ├── embedding/         ← Embedding strategy factory
│   ├── vectorstore/       ← Vector DB factory（Milvus/Chroma/DashVector）
│   ├── search/            ← Semantic + BM25 + hybrid retrieval
│   └── __init__.py
├── tests/
├── pyproject.toml
└── uv.lock
```

---

### 2.3 `lite_graph_rag` — RAG 编排引擎包

**技术栈：** Python 3.10+ / LangGraph / LangChain  
**定位：** 独立可安装的 Python 包，封装 LangGraph RAG 主链路，依赖 `lite_data_hub` 提供检索能力，不依赖 HTTP 层。

**迁移来源（`lite_original/api/src/`）：**

| 模块 | 迁移内容 | 优先级 |
|---|---|---|
| `services/workflow/rag_graph/` | StateGraph、RAGState、节点函数、路由器 | P0 |
| `services/workflow/llm/` | LLMRunnable、ChatOpenAIExtended | P0 |
| `services/workflow/rerank/` | Rerank 策略工厂 | P0 |
| `services/workflow/memory/` | builder、formatter、summary | P0 |
| `services/workflow/document_qa_service.py` | RAG 编排主流程（剥离 HTTP 依赖） | P1 |
| `services/config/qa_config_resolver.py` | 配置合并逻辑 | P1 |
| `services/workflow/eval_runner.py` | 评估流程（RAG + RAGAS judge） | P2 |

**包内目标结构：**
```
lite_graph_rag/
├── src/lite_graph_rag/
│   ├── graph/             ← StateGraph builder、RAGState、节点、路由
│   ├── llm/               ← LLM 策略（ChatOpenAIExtended、LLMRunnable）
│   ├── memory/            ← 多轮记忆管线
│   ├── rerank/            ← Rerank 策略工厂
│   ├── config/            ← QAConfigResolver
│   └── __init__.py
├── tests/
├── pyproject.toml
└── uv.lock
```

---

## 3. 迁移阶段规划

### Phase 0 — 脚手架搭建（当前）✅

- [x] 创建 `lite_original/`，现有 `api/web/scripts` 整体迁入
- [x] 创建 `packages/lite_studio`、`packages/lite_data_hub`、`packages/lite_graph_rag` 骨架
- [x] 更新 `docs/roadmap` 为本计划

**原则：** `lite_original/` 在整个迁移期间保持可运行状态，不做任何破坏性修改。

---

### Phase 1 — lite_data_hub 核心迁移

**目标：** 将 Loader / Chunker / Embedding / VectorStore 工厂抽出，在 `packages/lite_data_hub` 内独立可测试、可安装。

**步骤：**
1. 将 `lite_original/api/src/services/workflow/loaders/` 等模块**复制**（不移动）到 `packages/lite_data_hub/src/lite_data_hub/`
2. 移除 FastAPI / SQLModel 等应用层依赖，只保留纯业务逻辑
3. 建立 `tests/` 并跑通 pytest
4. `lite_original/api/` 通过 `uv add ./packages/lite_data_hub` 引用包（验证兼容性）

**验收：** `cd packages/lite_data_hub && uv sync && uv run pytest -q` 全绿。

---

### Phase 2 — lite_graph_rag 核心迁移

**目标：** 将 LangGraph 编排层（graph nodes + memory + LLM）抽出，依赖 `lite_data_hub`，可独立运行 RAG 查询。

**步骤：**
1. 将 `rag_graph/`、`llm/`、`memory/` 模块**复制**到 `packages/lite_graph_rag/`
2. 将对 `SimilaritySearchService` 的依赖替换为 `lite_data_hub` 的检索接口
3. 剥离 `document_qa_service.py` 中的 FastAPI 依赖（`Request` / `session` 参数），改为纯函数签名
4. 建立集成测试（mock embedding + mock LLM）

**验收：** `cd packages/lite_graph_rag && uv sync && uv run pytest -q` 全绿；可独立调用 `run_rag(query, collection_id, config)` 返回答案。

---

### Phase 3 — lite_studio 核心迁移

**目标：** 将对话界面、流式渲染、RAG 可视化组件抽出为独立 Vue 组件库。

**步骤：**
1. 将 `DocumentRetrieval.vue`、`ChatMessage.vue`、`useDocumentQAConversation.ts` 复制到 `packages/lite_studio/src/`
2. 提取 API 注入点（`baseURL` 通过 `provide/inject` 或初始化函数配置）
3. 建立 Storybook 或 vite-playground 做组件 demo
4. `npm run build` 输出可发布 ESM 包

**验收：** `cd packages/lite_studio && npm install && npm run build` 成功；可在独立 HTML 中嵌入使用。

---

### Phase 4 — 主应用切换（可选）

将 `lite_original/api/` 中的对应模块替换为包引用：

```toml
# lite_original/api/pyproject.toml
dependencies = [
    "lite-data-hub @ ./../../packages/lite_data_hub",
    "lite-graph-rag @ ./../../packages/lite_graph_rag",
]
```

**验收：** `lite_original/` 使用包版本后，所有现有测试通过、应用可正常启动。

---

### Phase 5 — 分仓库（未来）

当某个包稳定且有独立发布需求时：

```bash
git subtree split --prefix=packages/lite_graph_rag -b split/lite_graph_rag
# 推送到新仓库，保留完整 git 历史
```

---

## 4. 迁移原则

| 原则 | 说明 |
|---|---|
| **复制优先，不移动** | 迁移期间用 `cp`，不用 `git mv`；等新包稳定后再从 `lite_original` 移除旧代码 |
| **lite_original 保持可运行** | 任何阶段都不破坏 `lite_original` 的启动和测试 |
| **包无应用层依赖** | 每个包只依赖其技术栈的核心库，不引入 FastAPI Route / SQLModel Session 等应用框架概念 |
| **独立可测试** | 每个包有自己的 `tests/`，无需启动完整应用即可跑通 |
| **接口先行** | 迁移前先在包内定义公共接口（ABC 或 Protocol），再填充实现 |

---

## 5. 当前状态

| 包 | Phase | 状态 | 备注 |
|---|---|---|---|
| `lite_original` | — | ✅ 可运行 | 参考基线，保持不动 |
| `lite_studio` | Phase 0 | 🟡 骨架已建 | 待 Phase 3 迁移 |
| `lite_data_hub` | Phase 0 | 🟡 骨架已建 | 待 Phase 1 迁移 |
| `lite_graph_rag` | Phase 0 | 🟡 骨架已建 | 待 Phase 2 迁移（依赖 Phase 1） |
