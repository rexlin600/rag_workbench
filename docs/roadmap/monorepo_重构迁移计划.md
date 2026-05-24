# Monorepo 重构迁移计划

| 项 | 内容 |
|---|---|
| 版本 | v2.0 |
| 更新日期 | 2026-05-24 |
| 策略 | Monorepo with packages — 同仓拆包，渐进迁移，未来可零成本分仓 |

---

## 1. 决策背景

当前项目（73K 行源码、108 个 endpoint、单一 Git 仓库）**不适合拆分为多个独立 repo**。独立 repo 的收益（独立发布节奏、团队权限隔离）与当前阶段不匹配；跨 repo 接口同步和 Claude Code 单 session 工作区限制反而会拖慢迭代速度。

**选定方案：同一 repo 内按包拆分（Monorepo with packages）。** 各包保持技术独立、边界清晰，当未来时机成熟时可直接 `git subtree split` 提取为独立 repo，历史记录完整保留，迁移成本极低。

---

## 2. 仓库结构

```
rag_workbench/                    ← monorepo 根
├── lite_original/                ← 现有完整实现（参考基线，迁移期间只读）
│   ├── api/                      ← FastAPI 后端（SQLModel + asyncpg + Redis + LangGraph）
│   ├── web/                      ← Vue 3 前端（Vite + TypeScript + Pinia + Tailwind）
│   └── scripts/                  ← 启停/备份脚本
├── lite_studio/                  ← 独立前端组件包（Vue 3 / TypeScript）
│   ├── src/
│   └── package.json
├── lite_data_hub/                ← 独立数据管线包（Python）
│   ├── src/lite_data_hub/
│   └── pyproject.toml
├── lite_graph_rag/               ← 独立 RAG 编排包（Python / LangGraph）
│   ├── src/lite_graph_rag/
│   └── pyproject.toml
├── docs/
│   └── roadmap/                  ← 本文档所在位置
├── 功能迭代计划.md
├── CLAUDE.md
└── .gitignore
```

**核心约定：**

- `lite_original/` 是**只读基线**，在整个迁移周期保持可运行状态，不做任何破坏性修改
- 三个新包（`lite_studio` / `lite_data_hub` / `lite_graph_rag`）均位于 **monorepo 根目录**，与 `lite_original/` 平级
- 迁移方式为**复制**（`cp`），不移动（`git mv`）；待新包稳定后再删除 `lite_original` 中的对应旧代码

---

## 3. 各包定位与边界

### 3.1 `lite_studio` — 前端 Studio 组件包

**技术栈：** Vue 3 / TypeScript / Tailwind CSS / Vite  
**定位：** 可独立发布的 npm 包，不依赖具体后端实现，通过配置注入 API base URL，可嵌入任意项目。

**迁移来源（`lite_original/web/src/`）：**

| 模块 | 迁移内容 | 优先级 |
|---|---|---|
| `pages/workflow/DocumentRetrieval.vue` | 对话主界面（Q&A + 流式回答，3000+ 行）| P0 |
| `components/workflow/` | `ChatMessage.vue`、`AnswerRenderer.vue`、`DocumentRetrievalStreamItem.vue` | P0 |
| `composables/useDocumentQAConversation.ts` | 流式 SSE 核心逻辑（async generator + eventsource-parser）| P0 |
| `services/documentQAApi.ts` | SSE API 封装（`search_result / reasoning_chunk / answer_chunk / node_progress / done / error`）| P0 |
| `services/chatApi.ts` | 会话 + 消息 CRUD API | P0 |
| `stores/qaSessionStore.ts` | Pinia 会话状态管理 | P0 |
| `pages/workflow/RagFlowPage.vue` | LangGraph 流程 SVG 可视化 | P1 |
| `components/workflow/DocumentQAStats.vue` | RAG 链路调试字段展示（重写 badge、记忆 badge、扩展 badge）| P1 |
| `pages/workflow/EvalHistory.vue` + `EvalSetManager.vue` | 评估趋势图 + 数据集管理 | P2 |
| `pages/resource/` + `pages/config/` | 数据管理 + 配置页 | P2 |

**包内目标结构：**

```
lite_studio/
├── src/
│   ├── components/
│   │   ├── workflow/      ← ChatMessage、AnswerRenderer、StreamItem、Stats
│   │   ├── ui/            ← Toast、Dialog、JsonEditor、ParameterForm
│   │   └── layouts/       ← MainLayout、MenuItem
│   ├── composables/       ← useDocumentQAConversation（核心流式 hook）
│   ├── services/          ← documentQAApi、chatApi（可配置 baseURL）
│   ├── stores/            ← qaSessionStore（Pinia）
│   ├── pages/             ← DocumentRetrieval、RagFlowPage（可选按需导出）
│   └── index.ts           ← 包入口，导出所有公共组件与 composables
├── package.json           ← @rag-workbench/lite-studio，Vue 3 + Vite + TypeScript
└── vite.config.ts         ← lib 模式，输出 ESM + CJS 双格式
```

**公共接口设计（`index.ts` 导出）：**

```typescript
// 组件
export { default as DocumentRetrievalChat } from './components/workflow/DocumentRetrievalChat.vue'
export { default as ChatMessage } from './components/workflow/ChatMessage.vue'

// Composables
export { useDocumentQAConversation } from './composables/useDocumentQAConversation'

// 配置注入（baseURL 通过此函数设置，不硬编码）
export { configureStudio } from './config'
```

---

### 3.2 `lite_data_hub` — 数据管线包

**技术栈：** Python 3.10+ / 纯业务逻辑，无 FastAPI / SQLModel 应用层依赖  
**定位：** 独立可安装的 Python 包，封装文档处理全链路（加载 → 切块 → 嵌入 → 向量存储），不依赖 RAG 编排逻辑。

**迁移来源（`lite_original/api/src/`）：**

| 模块 | 迁移内容 | 优先级 |
|---|---|---|
| `services/workflow/loaders/` | 14 种格式 Document Loader（工厂模式；PDF×3 / Word / PPTX / Excel / Markdown / CSV / JSON·JSONL / TXT / XML / RTF）| P0 |
| `services/workflow/chunks/` | 4 种切块策略（Simple / Layered / Semantic / No-chunk，工厂模式）| P0 |
| `services/workflow/embedding/` | HuggingFace BGE 本地 / 阿里云 DashScope / 智谱 AI Embedding（工厂模式）| P0 |
| `services/workflow/collection/` | Milvus / Chroma / DashVector 集合管理策略（工厂模式）| P0 |
| `services/workflow/store/` | 向量写入策略工厂 | P1 |
| `services/workflow/similarity_search_service.py` | 语义 / BM25 / 混合检索（RRF 融合），移除 FastAPI Session 依赖 | P1 |
| `services/workflow/loaders/factory/base.py` | Factory 基类与注册机制（ABC + instance caching）| P0 |

**依赖清单（从 `lite_original/api/pyproject.toml` 提取相关项）：**

```toml
[project]
dependencies = [
    "langchain-community>=0.3",
    "langchain-text-splitters>=0.3",
    "langchain-experimental>=0.3",
    "langchain-milvus>=0.1",
    "langchain-chroma>=0.1",
    "pymilvus>=2.4",
    "chromadb>=0.5",
    "sentence-transformers>=3.0",
    "rank-bm25>=0.2",
    "numpy<2.0",             # PyTorch 兼容约束
    "torch>=2.6.0",          # platform-specific wheel，安装前需 install.sh
]
```

**包内目标结构：**

```
lite_data_hub/
├── src/lite_data_hub/
│   ├── factory/
│   │   ├── base.py        ← ABC 基类 + instance caching
│   │   └── registry.py    ← 策略注册装饰器
│   ├── loaders/           ← Document Loader factory（14 种格式）
│   │   ├── base.py
│   │   ├── factory.py
│   │   └── strategies/
│   ├── chunks/            ← Chunking strategy factory（4 种）
│   │   └── strategies/    ← simple / layered / semantic / no_chunk
│   ├── embedding/         ← Embedding strategy factory
│   │   └── strategies/    ← huggingface / alibaba / zhipuai
│   ├── vectorstore/       ← Vector DB factory（Milvus / Chroma / DashVector）
│   │   └── strategies/
│   ├── search/            ← Semantic + BM25 + hybrid retrieval（RRF 融合）
│   │   └── similarity_search.py
│   └── __init__.py
├── tests/
│   ├── test_loaders.py
│   ├── test_chunks.py
│   ├── test_embedding.py
│   └── test_search.py
├── pyproject.toml         ← name = "lite-data-hub"，hatchling 构建
└── uv.lock
```

**公共接口（`__init__.py` 导出）：**

```python
from lite_data_hub.loaders import DocumentLoaderFactory
from lite_data_hub.chunks import ChunkingFactory
from lite_data_hub.embedding import EmbeddingFactory
from lite_data_hub.vectorstore import VectorStoreFactory
from lite_data_hub.search import SimilaritySearchService
```

---

### 3.3 `lite_graph_rag` — RAG 编排引擎包

**技术栈：** Python 3.10+ / LangGraph / LangChain  
**定位：** 独立可安装的 Python 包，封装 LangGraph RAG 主链路，依赖 `lite_data_hub` 提供检索能力，与 HTTP 层完全解耦，可独立测试和发布。

**迁移来源（`lite_original/api/src/`）：**

| 模块 | 迁移内容 | 优先级 |
|---|---|---|
| `services/workflow/rag_graph/state.py` | `RAGState` TypedDict（20+ 字段，含 config / intent / memory / query / search / stats）| P0 |
| `services/workflow/rag_graph/graph.py` | `StateGraph` 构建器（DAG 拓扑：resolve_config → classify_intent → [early_return \| build_memory → rewrite_query → retrieve] → END）| P0 |
| `services/workflow/rag_graph/nodes.py` | 节点函数（`resolve_config`、`classify_intent`、`build_memory`、`rewrite_query`、`retrieve`）| P0 |
| `services/workflow/rag_graph/router.py` | 条件边路由逻辑（intent routing）| P0 |
| `services/workflow/llm/` | `ChatOpenAIExtended`（`reasoning_content` 提取）、`LLMRunnable` 统一门面、o 系列路由（`max_completion_tokens`）| P0 |
| `services/workflow/memory/builder.py` | 记忆管线：去噪 → 去重（SequenceMatcher Q+A 联合）→ 相关性筛选（cosine / Dice）→ Top-N 时序重排 | P0 |
| `services/workflow/memory/formatter.py` | 记忆文本格式化（summary + turns 结构化注入）| P0 |
| `services/workflow/memory/summary.py` | 增量会话摘要（调用 fast LLM）| P0 |
| `services/workflow/rerank/` | Rerank 策略工厂（阿里云 / 智谱 AI / 本地 HuggingFace）| P0 |
| `services/config/qa_config_resolver.py` | `QAConfigResolver`（合并 QA 配置默认值与请求覆盖）| P1 |
| `services/workflow/document_qa_service.py` | RAG 编排主流程（剥离 `Request` / `AsyncSession` 等 FastAPI 依赖，改为纯函数签名）| P1 |
| `services/workflow/eval_runner.py` | 两阶段评估（Phase 1 并发 RAG + ROUGE-L；Phase 2 RAGAS LLM-as-Judge）| P2 |

**依赖清单：**

```toml
[project]
dependencies = [
    "lite-data-hub @ ../lite_data_hub",   # 本地包引用
    "langgraph>=0.4",
    "langchain-openai>=0.2",
    "langchain-core>=0.3",
    "ragas>=0.4.3",
    "rouge-score>=0.1.2",
    "numpy<2.0",
]
```

**包内目标结构：**

```
lite_graph_rag/
├── src/lite_graph_rag/
│   ├── graph/
│   │   ├── state.py       ← RAGState TypedDict
│   │   ├── graph.py       ← StateGraph 构建器（build_rag_graph()）
│   │   ├── nodes.py       ← 节点函数（无状态纯函数，依赖通过 partial 注入）
│   │   └── router.py      ← 条件边路由
│   ├── llm/
│   │   ├── extended.py    ← ChatOpenAIExtended（reasoning_content 提取）
│   │   ├── runnable.py    ← LLMRunnable（astream / ainvoke 统一门面）
│   │   └── factory.py     ← LLMFactory（从 LLMConfig 构造 Runnable）
│   ├── memory/
│   │   ├── builder.py     ← 记忆管线（去噪 → 去重 → 相关性 → 排序）
│   │   ├── formatter.py   ← 记忆注入文本格式化
│   │   └── summary.py     ← 增量会话摘要
│   ├── rerank/
│   │   ├── base.py
│   │   ├── factory.py
│   │   └── strategies/    ← alibaba / zhipuai / local
│   ├── config/
│   │   └── resolver.py    ← QAConfigResolver
│   ├── eval/
│   │   └── runner.py      ← 两阶段评估（可选，依赖 ragas）
│   └── __init__.py
├── tests/
│   ├── test_graph.py      ← StateGraph 集成测试（mock embedding + mock LLM）
│   ├── test_memory.py     ← 记忆管线单元测试
│   └── test_rerank.py
├── pyproject.toml         ← name = "lite-graph-rag"，hatchling 构建
└── uv.lock
```

**公共接口（`__init__.py` 导出）：**

```python
from lite_graph_rag.graph.graph import build_rag_graph
from lite_graph_rag.graph.state import RAGState
from lite_graph_rag.config.resolver import QAConfigResolver
```

---

## 4. 迁移阶段规划

### Phase 0 — 脚手架搭建 ✅ 已完成

- [x] 将现有 `api/`、`web/`、`scripts/` 整体迁入 `lite_original/`（只读基线）
- [x] 在 monorepo 根目录创建 `lite_studio/`（`package.json` 骨架）
- [x] 在 monorepo 根目录创建 `lite_data_hub/`（`pyproject.toml` + `src/lite_data_hub/__init__.py`）
- [x] 在 monorepo 根目录创建 `lite_graph_rag/`（`pyproject.toml` + `src/lite_graph_rag/__init__.py`）
- [x] 更新 `docs/roadmap/monorepo_重构迁移计划.md` 为本文档

**原则：** `lite_original/` 在整个迁移期间保持可运行状态，现有 1482 个测试全绿，不做任何破坏性修改。

---

### Phase 1 — lite_data_hub 核心迁移

**目标：** 将 Loader / Chunker / Embedding / VectorStore 工厂抽出，在 `lite_data_hub/` 内独立可测试、可安装。

**步骤：**

1. **建立 factory 基类**：在 `src/lite_data_hub/factory/` 下复制并精简 `base.py`（ABC 接口 + lazy init + instance caching），移除所有 SQLModel / FastAPI 导入
2. **迁移 Loaders**：将 `lite_original/api/src/services/workflow/loaders/` **复制**到 `src/lite_data_hub/loaders/`；去除 `from src.core.database import get_session` 等应用层导入
3. **迁移 Chunks**：同上迁移 `chunks/`（4 种策略）
4. **迁移 Embedding**：同上迁移 `embedding/`（HuggingFace / 阿里云 / 智谱）
5. **迁移 VectorStore**：同上迁移 `collection/` + `store/`（Milvus / Chroma / DashVector）
6. **迁移检索服务**：将 `similarity_search_service.py` 复制到 `src/lite_data_hub/search/similarity_search.py`，剔除 `session: AsyncSession` 参数，改为构造时注入向量库客户端
7. **建立 `tests/`**：为每个工厂模块编写 pytest，mock 外部客户端（Milvus / 阿里云 API）
8. **本地引用验证**（可选）：`cd lite_original/api && uv add ../../lite_data_hub` 验证兼容性

**验收标准：**
```bash
cd lite_data_hub
uv sync --extra dev
uv run pytest -q
# 全绿；uv run python -c "from lite_data_hub import DocumentLoaderFactory" 无报错
```

---

### Phase 2 — lite_graph_rag 核心迁移

**目标：** 将 LangGraph 编排层（graph nodes + memory + LLM + rerank）抽出，依赖 `lite_data_hub` 提供检索能力，可独立运行完整 RAG 查询。

**步骤：**

1. **迁移 LLM 子系统**：复制 `llm/` 目录（`ChatOpenAIExtended`、`LLMRunnable`、LLMConfig 解析逻辑）；保留 o 系列路由、`reasoning_content` 提取、`provider_extra` / `extra_headers` 传递
2. **迁移 Memory 管线**：复制 `memory/builder.py` / `formatter.py` / `summary.py`；将对 `SimilaritySearchService` 的调用替换为 `lite_data_hub.search.SimilaritySearchService`
3. **迁移 Rerank 工厂**：复制 `rerank/` 目录（3 种策略）
4. **迁移 RAG Graph**：复制 `rag_graph/state.py` / `nodes.py` / `graph.py` / `router.py`；节点函数的 `session: AsyncSession` 参数改为抽象仓库接口（Repository Pattern），实现与 SQLModel 解耦
5. **迁移配置解析**：复制 `qa_config_resolver.py`；将 `MemoryConfig / RetrievalConfig / AnswerConfig` 的 Pydantic schema 复制（或作为依赖引入）
6. **定义公共入口函数**：

```python
# lite_graph_rag/src/lite_graph_rag/__init__.py
async def run_rag(
    query: str,
    collection_id: str,
    config: QAConfig,
    session_id: Optional[str] = None,
) -> AsyncGenerator[RAGChunk, None]:
    """独立入口：不依赖 FastAPI，可在任意 Python 环境调用"""
    ...
```

7. **建立集成测试**：mock embedding 函数 + mock LLM（`unittest.mock`），验证完整 DAG 执行路径

**验收标准：**
```bash
cd lite_graph_rag
uv sync --extra dev
uv run pytest -q
# 全绿；可独立调用 run_rag(query, collection_id, config) 返回流式 chunks
```

---

### Phase 3 — lite_studio 核心迁移

**目标：** 将对话界面、流式渲染、RAG 可视化、评估 UI 组件抽出，构建独立 Vue 3 组件库，支持 ESM 发布。

**步骤：**

1. **迁移流式核心**：将 `useDocumentQAConversation.ts` 复制到 `src/composables/`；提取 `documentQAApi.ts` 到 `src/services/`；通过 `configureStudio({ baseURL })` 注入 API 地址，不硬编码
2. **迁移对话组件**：复制 `ChatMessage.vue`、`AnswerRenderer.vue`、`DocumentRetrievalStreamItem.vue`、`DocumentQAStats.vue`（含重写 badge / 记忆 badge / 扩展 badge）
3. **迁移 Pinia store**：复制 `qaSessionStore.ts`，确保 store 在组件库外部初始化，不在包内自动注册
4. **迁移 RAG 可视化**：复制 `RagFlowPage.vue`（SVG 自适应渲染 LangGraph DAG）
5. **建立组件 demo**（vite-playground 或 Storybook）：独立 HTML 验证可嵌入性
6. **配置 lib 模式构建**：

```typescript
// vite.config.ts
export default defineConfig({
  build: {
    lib: {
      entry: 'src/index.ts',
      formats: ['es', 'cjs'],
    },
    rollupOptions: {
      external: ['vue', 'pinia', 'axios'],
    },
  },
})
```

**验收标准：**
```bash
cd lite_studio
npm install
npm run build
# dist/ 产出 ESM + CJS 双格式；可在独立 HTML 中 import 并使用 DocumentRetrievalChat 组件
```

---

### Phase 4 — 主应用切换（可选）

将 `lite_original/api/` 中对应模块替换为包引用，验证端到端兼容性：

```toml
# lite_original/api/pyproject.toml（追加）
[tool.uv.sources]
lite-data-hub = { path = "../../lite_data_hub", editable = true }
lite-graph-rag = { path = "../../lite_graph_rag", editable = true }
```

**验收标准：** `lite_original/` 使用包版本后，全部 1482 个现有测试通过，应用正常启动。

---

### Phase 5 — 分仓库（未来）

当某个包稳定且有独立发布需求时，通过 `git subtree` 无损提取：

```bash
# 以 lite_graph_rag 为例
git subtree split --prefix=lite_graph_rag -b split/lite_graph_rag
git push git@github.com:your-org/lite-graph-rag.git split/lite_graph_rag:main
# 完整 git 历史自动保留
```

---

## 5. 迁移原则

| 原则 | 说明 |
|---|---|
| **复制优先，不移动** | 迁移期间用 `cp`，不用 `git mv`；等新包稳定后再从 `lite_original` 删除旧代码 |
| **lite_original 保持可运行** | 任何阶段都不破坏 `lite_original` 的启动和测试 |
| **包无应用层依赖** | 每个包只依赖其技术栈核心库，不引入 `FastAPI Route` / `SQLModel Session` / `Request` 等应用框架概念 |
| **独立可测试** | 每个包有自己的 `tests/`，无需启动完整应用即可跑通 |
| **接口先行** | 迁移前先在包内定义公共接口（ABC 或 Protocol），再填充实现 |
| **依赖单向流动** | `lite_graph_rag` → `lite_data_hub`；`lite_studio` 不依赖 Python 包；禁止反向依赖 |

---

## 6. 包间依赖关系

```
lite_studio (npm)
    └── 通过 HTTP/SSE 消费 API（不直接依赖 Python 包）

lite_graph_rag (Python)
    └── lite_data_hub (Python)
            └── langchain-community / pymilvus / sentence-transformers / ...

lite_original/api (Python) ← Phase 4 后可逐步切换为包引用
    ├── lite_data_hub
    └── lite_graph_rag
```

---

## 7. 当前状态

| 包 | Phase | 状态 | 备注 |
|---|---|---|---|
| `lite_original` | — | ✅ 可运行（1482 测试全绿）| 参考基线，保持只读 |
| `lite_studio` | Phase 0 | 🟡 骨架已建 | `package.json` + `src/.gitkeep`；待 Phase 3 迁移 |
| `lite_data_hub` | Phase 0 | 🟡 骨架已建 | `pyproject.toml` + `src/lite_data_hub/__init__.py`；待 Phase 1 迁移 |
| `lite_graph_rag` | Phase 0 | 🟡 骨架已建 | `pyproject.toml` + `src/lite_graph_rag/__init__.py`；待 Phase 2 迁移（依赖 Phase 1）|

---

## 8. 与功能迭代的协同

新功能迭代（见 `功能迭代计划.md`）**继续在 `lite_original/` 中推进**，不受迁移阶段阻塞。迁移和功能迭代并行进行：

- **近期计划功能**（Dense+BM25 并行检索、HyDE、Corrective RAG、Small-to-Big）均在 `lite_original/api/` 实现后，再同步复制到对应包
- **包的接口设计**需前瞻性预留这些功能的扩展点（如 `RAGState` 新字段、`RetrievalConfig` 新参数）
- `lite_graph_rag` 包的 `nodes.py` 迁移时，应保留 LangGraph `Send` API fan-out 接口，确保并行检索节点可直接接入
