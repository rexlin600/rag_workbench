# Monorepo 重构迁移计划

| 项 | 内容 |
|---|---|
| 版本 | v3.0 |
| 更新日期 | 2026-05-24 |
| 策略 | Monorepo with packages — 同仓拆包，渐进迁移，未来可零成本分仓 |
| 参考基线 | `lite_original/`（1482 测试全绿） |

---

## 1. 决策背景

当前项目（73K 行源码、108 个 endpoint、单一 Git 仓库）**不适合拆分为多个独立 repo**。独立 repo 的收益（独立发布节奏、团队权限隔离）与当前阶段不匹配；跨 repo 接口同步和 Claude Code 单 session 工作区限制反而会拖慢迭代速度。

**选定方案：同一 repo 内按包拆分（Monorepo with packages）。** 各包保持技术独立、边界清晰，当未来时机成熟时可直接 `git subtree split` 提取为独立 repo，历史记录完整保留，迁移成本极低。

### 核心约定

| 约定 | 说明 |
|---|---|
| `lite_original/` 只读 | 迁移期间任何阶段不破坏其启动和测试，1482 测试保持全绿 |
| 复制优先，不移动 | 用 `cp`，不用 `git mv`；新包稳定后再删除旧代码 |
| 包无应用层依赖 | 不引入 `FastAPI.Request` / `AsyncSession` / SQLModel `table=True` 等应用框架概念 |
| 独立可测试 | 每个包有自己的 `pyproject.toml` / `package.json` + `tests/`，无需启动完整应用 |
| 接口先行 | 迁移前先在包内定义公共接口（ABC / Protocol / TypedDict），再填充实现 |
| 依赖单向 | `lite_graph_rag` → `lite_data_hub`；`lite_studio` 仅通过 HTTP/SSE 消费 API |
| 数据库不动 | 包不持有独立 DB；`lite_original/api/` 的 PostgreSQL 和 SQLModel 模型保持不变 |

---

## 2. 仓库结构

```
rag_workbench/                        ← monorepo 根
├── lite_original/                    ← 现有完整实现（参考基线，只读）
│   ├── api/
│   │   ├── src/
│   │   │   ├── main.py
│   │   │   ├── core/                 ← config / database / auth_middleware / cache / security / logging
│   │   │   ├── models/               ← 全部 SQLModel ORM 表模型（15 个）
│   │   │   ├── schemas/              ← Pydantic v2 请求 / 响应 schema
│   │   │   ├── controller/           ← FastAPI 路由（auth / chat / pipeline / resource / configuration / evaluation）
│   │   │   └── services/
│   │   │       ├── auth/
│   │   │       ├── chat/             ← chat_qa_service + chat_session + memory/
│   │   │       ├── common/           ← base_service（SoftDeleteMixin）
│   │   │       ├── configuration/    ← LLM/Embedding/Rerank/Chunk/Loader/VectorDB 配置服务 + QAConfigResolver
│   │   │       ├── evaluation/       ← eval_judge / eval_metrics / eval_set / evaluation
│   │   │       ├── graph/            ← LangGraph: state / nodes / graph / router
│   │   │       ├── pipeline/
│   │   │       │   ├── engine/
│   │   │       │   │   ├── chunks/   ← 4 种切块策略工厂
│   │   │       │   │   ├── collection/ ← 3 种向量库集合管理工厂
│   │   │       │   │   ├── embedding/  ← 3 种 Embedding 工厂
│   │   │       │   │   ├── llm/      ← ChatOpenAIExtended + LLMRunnable + 工厂
│   │   │       │   │   ├── loaders/  ← 14 种格式 Loader 工厂
│   │   │       │   │   ├── rerank/   ← 3 种 Rerank 工厂
│   │   │       │   │   └── vector_store/ ← 3 种向量写入工厂
│   │   │       │   └── similarity_search_service.py
│   │   │       └── resource/         ← 6 个资源管理服务
│   │   ├── sql/
│   │   │   ├── rag_workbench_backup.sql    ← 完整 schema 基线
│   │   │   └── migrations/
│   │   │       ├── 001_eval_quality_metrics.sql
│   │   │       ├── 002_eval_ranx_bleu.sql
│   │   │       └── 003_llm_config_v2.sql
│   │   └── pyproject.toml
│   └── web/
│       └── src/
│           ├── components/chat/      ← 14 个聊天组件
│           ├── composables/          ← useDocumentQAConversation / useIncrementalMarkdown / useToast
│           ├── pages/                ← auth / chat / configuration / evaluation / pipeline / resource
│           ├── services/             ← 27 个 API 封装 TS 文件
│           └── stores/               ← qaSessionStore / user
├── lite_studio/                      ← 独立前端组件包（Vue 3 / TypeScript）
│   ├── src/
│   └── package.json
├── lite_data_hub/                    ← 独立数据管线包（Python）
│   ├── src/lite_data_hub/
│   └── pyproject.toml
├── lite_graph_rag/                   ← 独立 RAG 编排包（Python / LangGraph）
│   ├── src/lite_graph_rag/
│   └── pyproject.toml
├── docs/roadmap/                     ← 本文档
├── 功能迭代计划.md
└── CLAUDE.md
```

---

## 3. 数据库与模型维度

### 3.1 数据库归属

**Monorepo 方案下数据库不拆分**。`lite_original/api/` 的 PostgreSQL 实例与全部 SQLModel 表模型保持不变。三个新包均为**纯 Python 逻辑库**，不持有独立数据库，不创建新表。

| 现有表 | 归属 | 迁移动作 |
|---|---|---|
| `users` | lite_original | 不动 |
| `llm_config` | lite_original | 不动（配置数据留在应用层）|
| `embedding_models` | lite_original | 不动 |
| `rerank_config` | lite_original | 不动 |
| `document_loaders` | lite_original | 不动 |
| `chunking_strategies` | lite_original | 不动 |
| `vector_database` | lite_original | 不动 |
| `collection_metadata` | lite_original | 不动 |
| `chat_sessions` | lite_original | 不动 |
| `messages` | lite_original | 不动 |
| `message_retrieval_details` | lite_original | 不动 |
| `prompt_template` | lite_original | 不动 |
| `qa_config_defaults` | lite_original | 不动 |
| `eval_sets` / `eval_questions` | lite_original | 不动 |
| `evaluation_tasks` / `evaluation_runs` / `evaluation_results` / `evaluation_baselines` | lite_original | 不动 |

### 3.2 SQL Migrations 影响评估

三个新包**不引入任何新 SQL migration**。`lite_original/api/sql/migrations/` 下的脚本与包无关，迁移期间正常按序执行：

```
001_eval_quality_metrics.sql    ← 评估质量指标字段
002_eval_ranx_bleu.sql         ← RANX / BLEU 指标列
003_llm_config_v2.sql          ← LLM 配置 v2（api_key_env / supports_reasoning / parameters 等）
```

> **Note:** 如果 Phase 4（主应用切换到包引用）后出现新功能需要新表，新 migration 仍在 `lite_original/api/sql/migrations/` 下按 `004_xxx.sql` 追加，与包无关。

### 3.3 数据模型在包内的使用方式

包内**不使用 SQLModel**，改用 `dataclass` 或 `TypedDict` 作为包内数据载体：

```python
# lite_data_hub/src/lite_data_hub/types.py
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

@dataclass
class ParsedDocument:
    """Loader 解析输出，对应 lite_original 中 langchain Document"""
    page_content: str
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ChunkResult:
    """Chunker 输出"""
    chunks: List[ParsedDocument]
    strategy: str
    total_chars: int

@dataclass
class EmbeddingResult:
    """Embedding 输出"""
    vectors: List[List[float]]
    model_name: str
    total_tokens: int

@dataclass
class SearchHit:
    """单条检索结果，对应 VectorSearchResult"""
    doc_id: str
    text: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)
    rerank_score: Optional[float] = None
```

---

## 4. `lite_data_hub` — 数据管线包

### 4.1 包定位

封装文档处理全链路（加载 → 切块 → 嵌入 → 向量存储 → 检索），不依赖 FastAPI / SQLModel / AsyncSession。

### 4.2 源文件映射

| 来源（`lite_original/api/src/`）| 目标（`lite_data_hub/src/lite_data_hub/`）| 动作 | 改动说明 |
|---|---|---|---|
| `services/pipeline/engine/loaders/base.py` | `loaders/base.py` | 复制 | 移除 `from src.` 导入，改为相对导入 |
| `services/pipeline/engine/loaders/factory.py` | `loaders/factory.py` | 复制 | 同上 |
| `services/pipeline/engine/loaders/strategies/langchain/*.py`（13 个）| `loaders/strategies/langchain/` | 复制 | 同上 |
| `services/pipeline/engine/loaders/strategies/others/pymupdf4llm_loader.py` | `loaders/strategies/others/` | 复制 | 同上 |
| `services/pipeline/engine/chunks/base.py` | `chunks/base.py` | 复制 | 移除应用层导入 |
| `services/pipeline/engine/chunks/factory.py` | `chunks/factory.py` | 复制 | 同上 |
| `services/pipeline/engine/chunks/strategies/{simple,layered,semantic,no_chunk}_chunk.py` | `chunks/strategies/` | 复制 | `semantic_chunk` 的 embedding 调用改为接受 `embed_fn` 参数注入（不直接构造 DB query）|
| `services/pipeline/engine/embedding/base.py` | `embedding/base.py` | 复制 | 同上 |
| `services/pipeline/engine/embedding/factory.py` | `embedding/factory.py` | 复制 | 保留 `_cache` 实例缓存模式 |
| `services/pipeline/engine/embedding/strategies/{huggingface,alibaba_cloud,zhipuai}_embedding.py` | `embedding/strategies/` | 复制 | 移除 `from src.` 导入 |
| `services/pipeline/engine/collection/base.py` | `vectorstore/collection/base.py` | 复制 | 同上 |
| `services/pipeline/engine/collection/factory.py` | `vectorstore/collection/factory.py` | 复制 | 同上 |
| `services/pipeline/engine/collection/strategies/{milvus_standalone,chroma,dashvector}.py` | `vectorstore/collection/strategies/` | 复制 | 同上 |
| `services/pipeline/engine/vector_store/base.py` | `vectorstore/store/base.py` | 复制 | 保留 `VectorSearchResult` / `VectorSearchResponse` dataclass |
| `services/pipeline/engine/vector_store/factory.py` | `vectorstore/store/factory.py` | 复制 | 同上 |
| `services/pipeline/engine/vector_store/strategies/{milvus_standalone,chroma,dashvector}.py` | `vectorstore/store/strategies/` | 复制 | 同上 |
| `services/pipeline/similarity_search_service.py` | `search/similarity_search.py` | 复制 + 重构 | **重大改动**：见 4.3 |

### 4.3 `SimilaritySearchService` 重构要点

当前实现 `__init__(self, session: AsyncSession)` 通过 DB 查询获取 `VectorDatabase` 和 `EmbeddingModel` 配置。包内版本改为**构造时直接注入配置对象**，移除 `AsyncSession` 依赖：

```python
# lite_data_hub/src/lite_data_hub/search/similarity_search.py
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

@dataclass
class VectorDBConfig:
    provider: str
    vector_db_name: str
    connection_config: Dict[str, Any]

@dataclass  
class EmbeddingConfig:
    provider: str
    model_name: str
    model_config: Dict[str, Any]

class SimilaritySearchService:
    """包内版本：移除 AsyncSession，配置由外部注入"""

    def __init__(
        self,
        vector_db_config: VectorDBConfig,
        embedding_config: EmbeddingConfig,
        rerank_config: Optional[Any] = None,
    ):
        self._vector_db_config = vector_db_config
        self._embedding_config = embedding_config
        self._rerank_config = rerank_config
        # 工厂实例缓存保持不变
        self._vector_store = VectorStoreStrategyFactory.create(...)
        self._embed_fn = EmbeddingStrategyFactory.create(...).embed_documents

    async def search(self, query: str, top_k: int, ...) -> List[SearchHit]:
        ...

    @classmethod
    def create_embed_fn(cls, embedding_config: EmbeddingConfig):
        """独立的 embed_fn 构造方法，供 memory builder 调用"""
        ...
```

`lite_original/api/` 中调用 `SimilaritySearchService(session)` 的地方，在 Phase 4 切换时改为：

```python
# lite_original/api/src/services/chat/chat_qa_service.py（Phase 4 改造）
from lite_data_hub.search import SimilaritySearchService, VectorDBConfig, EmbeddingConfig

# 从 DB 查出配置后转换为包内数据类
vector_db_config = VectorDBConfig(
    provider=vector_db.provider,
    vector_db_name=vector_db.vector_db_name,
    connection_config=vector_db.connection_config or {},
)
embedding_config = EmbeddingConfig(
    provider=embedding_model.provider,
    model_name=embedding_model.model_name,
    model_config={"local_path": embedding_model.local_path, ...},
)
svc = SimilaritySearchService(vector_db_config, embedding_config)
```

### 4.4 包内目标结构

```
lite_data_hub/
├── src/lite_data_hub/
│   ├── types.py                    ← 包内共享数据类（ParsedDocument / ChunkResult 等）
│   ├── loaders/
│   │   ├── base.py                 ← BaseDocumentLoader ABC
│   │   ├── factory.py              ← LoaderStrategyFactory（延迟导入 + 实例缓存）
│   │   └── strategies/
│   │       ├── langchain/          ← 13 种 langchain-community loader 封装
│   │       └── others/             ← pymupdf4llm_loader
│   ├── chunks/
│   │   ├── base.py                 ← BaseChunkStrategy ABC
│   │   ├── factory.py              ← ChunkingStrategyFactory
│   │   └── strategies/             ← simple / layered / semantic / no_chunk
│   ├── embedding/
│   │   ├── base.py                 ← BaseEmbeddingStrategy ABC
│   │   ├── factory.py              ← EmbeddingStrategyFactory（_cache 实例缓存）
│   │   └── strategies/             ← huggingface / alibaba_cloud / zhipuai
│   ├── vectorstore/
│   │   ├── collection/
│   │   │   ├── base.py             ← BaseCollectionStrategy ABC
│   │   │   ├── factory.py
│   │   │   └── strategies/         ← milvus_standalone / chroma / dashvector
│   │   └── store/
│   │       ├── base.py             ← BaseVectorStoreStrategy ABC + VectorSearchResult
│   │       ├── factory.py          ← VectorStoreStrategyFactory
│   │       └── strategies/         ← milvus_standalone / chroma / dashvector
│   ├── search/
│   │   └── similarity_search.py    ← SimilaritySearchService（移除 AsyncSession）
│   └── __init__.py                 ← 公共导出
├── tests/
│   ├── conftest.py                 ← mock 向量库 / mock embedding
│   ├── test_loaders.py
│   ├── test_chunks.py
│   ├── test_embedding.py
│   ├── test_vectorstore.py
│   └── test_search.py
├── pyproject.toml
└── uv.lock
```

### 4.5 `pyproject.toml` 完整依赖

```toml
[project]
name = "lite-data-hub"
version = "0.1.0"
description = "Standalone data pipeline: document loading, chunking, embedding, and vector storage"
requires-python = ">=3.10"
dependencies = [
    # LangChain 工具层（文档加载 + 切块，不含 LLM 抽象）
    "langchain-community>=0.3",
    "langchain-text-splitters>=0.3",
    "langchain-experimental>=0.3",      # SemanticChunker
    # 向量库驱动
    "langchain-milvus>=0.1",
    "langchain-chroma>=0.1",
    "pymilvus>=2.4",
    "chromadb>=0.5",
    # Embedding
    "sentence-transformers>=3.0",
    # 检索
    "rank-bm25>=0.2",
    "numpy<2.0",                         # PyTorch 2.6 兼容约束
    # 文档解析
    "pymupdf>=1.23",
    "pymupdf4llm>=0.0.5",
    "python-docx>=1.0",
    "python-pptx>=0.6",
    "openpyxl>=3.1",
    "unstructured>=0.12",
]

[project.optional-dependencies]
torch = [
    "torch>=2.6.0",                      # platform-specific，须先运行 install.sh
]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.4",
    "black>=24.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/lite_data_hub"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.ruff]
src = ["src"]
line-length = 100
```

### 4.6 公共接口（`__init__.py`）

```python
from lite_data_hub.loaders.factory import LoaderStrategyFactory
from lite_data_hub.loaders.base import BaseDocumentLoader
from lite_data_hub.chunks.factory import ChunkingStrategyFactory
from lite_data_hub.chunks.base import BaseChunkStrategy
from lite_data_hub.embedding.factory import EmbeddingStrategyFactory
from lite_data_hub.embedding.base import BaseEmbeddingStrategy
from lite_data_hub.vectorstore.collection.factory import CollectionStrategyFactory
from lite_data_hub.vectorstore.store.factory import VectorStoreStrategyFactory
from lite_data_hub.vectorstore.store.base import VectorSearchResult, VectorSearchResponse
from lite_data_hub.search.similarity_search import (
    SimilaritySearchService,
    VectorDBConfig,
    EmbeddingConfig,
)
from lite_data_hub.types import ParsedDocument, ChunkResult, EmbeddingResult, SearchHit

__all__ = [
    "LoaderStrategyFactory", "BaseDocumentLoader",
    "ChunkingStrategyFactory", "BaseChunkStrategy",
    "EmbeddingStrategyFactory", "BaseEmbeddingStrategy",
    "CollectionStrategyFactory",
    "VectorStoreStrategyFactory", "VectorSearchResult", "VectorSearchResponse",
    "SimilaritySearchService", "VectorDBConfig", "EmbeddingConfig",
    "ParsedDocument", "ChunkResult", "EmbeddingResult", "SearchHit",
]
```

### 4.7 关键注意事项

| 问题 | 说明 |
|---|---|
| `semantic_chunk` 依赖 embedding | 当前实现通过 DB 查 `EmbeddingModel` 再构造 `embed_fn`；包内版本改为构造时直接传入 `embed_fn: Callable` |
| PyTorch 安装 | `sentence-transformers` 依赖 torch，须先执行 `lite_original/scripts/setup/install.sh`，包内 `torch` 作为可选依赖 |
| `numpy<2.0` 约束 | 必须保留，与 PyTorch 2.6 兼容 |
| `from src.xxx import` → 相对导入 | 所有 `from src.services.pipeline.engine.xxx` 改为包内相对导入 `from lite_data_hub.xxx` |
| `setup_logger` | 当前用 `from src.core.logging import setup_logger`；包内改为 `logging.getLogger(__name__)` |

---

## 5. `lite_graph_rag` — RAG 编排引擎包

### 5.1 包定位

封装 LangGraph RAG 主链路，依赖 `lite_data_hub` 提供检索能力，与 HTTP 层完全解耦，可独立测试和发布。

### 5.2 源文件映射

| 来源（`lite_original/api/src/`）| 目标（`lite_graph_rag/src/lite_graph_rag/`）| 动作 | 改动说明 |
|---|---|---|---|
| `services/pipeline/engine/llm/chat_model.py` | `llm/chat_model.py` | 复制 | 移除 `from src.` 导入 |
| `services/pipeline/engine/llm/factory.py` | `llm/factory.py` | 复制 | 同上 |
| `services/pipeline/engine/llm/runnable.py` | `llm/runnable.py` | 复制 | 同上 |
| `services/pipeline/engine/llm/types.py` | `llm/types.py` | 复制 | 同上 |
| `services/pipeline/engine/rerank/base.py` | `rerank/base.py` | 复制 | 同上 |
| `services/pipeline/engine/rerank/factory.py` | `rerank/factory.py` | 复制 | 同上 |
| `services/pipeline/engine/rerank/strategies/{alibaba,zhipuai,local}_rerank.py` | `rerank/strategies/` | 复制 | 同上 |
| `services/chat/memory/builder.py` | `memory/builder.py` | 复制 + 改造 | **重大改动**：见 5.3 |
| `services/chat/memory/formatter.py` | `memory/formatter.py` | 复制 | 移除 `from src.` 导入 |
| `services/chat/memory/summary.py` | `memory/summary.py` | 复制 | 同上 |
| `services/graph/state.py` | `graph/state.py` | 复制 | `RAGState` TypedDict 无 FastAPI 依赖，直接可用 |
| `services/graph/nodes.py` | `graph/nodes.py` | 复制 + 改造 | **重大改动**：见 5.4 |
| `services/graph/graph.py` | `graph/graph.py` | 复制 + 改造 | 见 5.4 |
| `services/graph/router.py` | `graph/router.py` | 复制 | 纯逻辑，无应用层依赖 |
| `services/configuration/qa_config_resolver.py` | `config/resolver.py` | 复制 + 改造 | 见 5.5 |
| `schemas/configuration/dto/qa_config_sections_dto.py` | `config/sections.py` | 复制 | `MemoryConfig` / `RetrievalConfig` / `AnswerConfig` 等 Pydantic schema |
| `services/evaluation/eval_judge_service.py` | `eval/judge.py` | 复制 | 移除 DB 操作（持久化由 lite_original 负责）|
| `services/evaluation/eval_metrics_service.py` | `eval/metrics.py` | 复制 | 同上 |

### 5.3 `memory/builder.py` 改造要点

当前：`MemoryBuilder.__init__(self, session: AsyncSession, embedding_model: EmbeddingModel, ...)`

包内版本：移除 `session`，改为接受已查好的历史轮次列表 + `embed_fn`：

```python
# lite_graph_rag/src/lite_graph_rag/memory/builder.py
from lite_data_hub.search import SimilaritySearchService

class MemoryBuilder:
    def __init__(
        self,
        turns: List[MemoryTurn],          # 由 lite_original 查 DB 后传入
        embed_fn: Optional[Callable],      # SimilaritySearchService.create_embed_fn()
        config: MemoryConfig,
    ):
        self._turns = turns
        self._embed_fn = embed_fn
        self._config = config

    async def build(self, current_question: str) -> MemoryContext:
        ...
```

`lite_original/api/src/services/chat/chat_qa_service.py` 中调用方式（Phase 4 后）：

```python
# 查询历史轮次（DB 操作留在 lite_original）
turns = await chat_session_service.load_recent_turns(session, session_id, n=config.memory.recent_turns)

# embed_fn 通过 lite_data_hub 构造
embed_fn = SimilaritySearchService.create_embed_fn(embedding_config)

# memory builder 只做纯计算
builder = MemoryBuilder(turns=turns, embed_fn=embed_fn, config=config.memory)
context = await builder.build(current_question)
```

### 5.4 LangGraph nodes / graph 改造要点

当前 nodes.py 中节点函数签名：

```python
async def build_memory(state: RAGState, session: AsyncSession, service: ...) -> dict:
    ...
```

包内版本：节点通过 `functools.partial` 预绑定依赖，节点函数本身不持有 `AsyncSession`：

```python
# lite_graph_rag/src/lite_graph_rag/graph/nodes.py
from lite_data_hub.search import SimilaritySearchService

async def build_memory(
    state: RAGState,
    *,
    turns_loader: Callable,          # async fn: (session_id, n) -> List[MemoryTurn]
    embed_fn_factory: Callable,      # () -> Callable
    config_resolver: QAConfigResolver,
) -> dict:
    config = state["resolved_config"]
    turns = await turns_loader(state["session_id"], config.memory.recent_turns)
    embed_fn = embed_fn_factory()
    builder = MemoryBuilder(turns=turns, embed_fn=embed_fn, config=config.memory)
    context = await builder.build(state["question"])
    return {"memory_context": context}

# lite_graph_rag/src/lite_graph_rag/graph/graph.py
def build_rag_graph(
    turns_loader: Callable,
    embed_fn_factory: Callable,
    search_service_factory: Callable,
    config_resolver: QAConfigResolver,
) -> CompiledGraph:
    from functools import partial
    graph = StateGraph(RAGState)
    graph.add_node("build_memory", partial(build_memory,
        turns_loader=turns_loader,
        embed_fn_factory=embed_fn_factory,
        config_resolver=config_resolver,
    ))
    ...
    return graph.compile()
```

在 `lite_original/api/src/services/chat/chat_qa_service.py`（Phase 4 后）：

```python
from lite_graph_rag.graph.graph import build_rag_graph

graph = build_rag_graph(
    turns_loader=lambda sid, n: chat_session_service.load_recent_turns(session, sid, n),
    embed_fn_factory=lambda: SimilaritySearchService.create_embed_fn(embedding_config),
    search_service_factory=lambda: SimilaritySearchService(vector_db_config, embedding_config),
    config_resolver=qa_config_resolver,
)
```

### 5.5 `QAConfigResolver` 改造要点

当前通过 `AsyncSession` 查 `QAConfigDefaults` 表。包内版本接受已解析好的 `QAConfigDefaults` 对象，不持有 DB 操作：

```python
# lite_graph_rag/src/lite_graph_rag/config/resolver.py
class QAConfigResolver:
    def __init__(self, defaults: QAConfigDefaultsData):
        """defaults 由 lite_original 查 DB 后转换传入"""
        self._defaults = defaults

    def resolve(self, overrides: Dict[str, Any]) -> QAConfig:
        ...
```

### 5.6 包内目标结构

```
lite_graph_rag/
├── src/lite_graph_rag/
│   ├── graph/
│   │   ├── state.py           ← RAGState TypedDict（20+ 字段）
│   │   ├── nodes.py           ← 节点函数（无状态，依赖通过 partial 注入）
│   │   ├── graph.py           ← build_rag_graph()（StateGraph 构建器）
│   │   └── router.py          ← 条件边路由（intent routing）
│   ├── llm/
│   │   ├── chat_model.py      ← ChatOpenAIExtended（reasoning_content 提取）
│   │   ├── runnable.py        ← LLMRunnable（astream / ainvoke 统一门面）
│   │   ├── factory.py         ← LLMFactory
│   │   └── types.py           ← LLM 相关类型定义
│   ├── memory/
│   │   ├── builder.py         ← MemoryBuilder（去噪 → 去重 → 相关性 → 排序）
│   │   ├── formatter.py       ← 记忆文本格式化
│   │   └── summary.py         ← 增量会话摘要
│   ├── rerank/
│   │   ├── base.py            ← BaseRerankStrategy ABC
│   │   ├── factory.py         ← RerankStrategyFactory
│   │   └── strategies/        ← alibaba / zhipuai / local
│   ├── config/
│   │   ├── sections.py        ← MemoryConfig / RetrievalConfig / AnswerConfig / FastLLMConfig
│   │   └── resolver.py        ← QAConfigResolver（无 DB 操作）
│   ├── eval/
│   │   ├── judge.py           ← RAGAS LLM-as-Judge（移除 DB 持久化）
│   │   └── metrics.py         ← ROUGE-L 等指标计算
│   └── __init__.py
├── tests/
│   ├── conftest.py            ← mock LLM / mock embedding / mock turns_loader
│   ├── test_graph.py          ← StateGraph 集成测试（全路径跑通）
│   ├── test_memory_builder.py ← 记忆管线单元测试（去噪/去重/相关性）
│   ├── test_rerank.py
│   └── test_config_resolver.py
├── pyproject.toml
└── uv.lock
```

### 5.7 `pyproject.toml` 完整依赖

```toml
[project]
name = "lite-graph-rag"
version = "0.1.0"
description = "LangGraph-based RAG orchestration engine"
requires-python = ">=3.10"
dependencies = [
    "lite-data-hub @ ../lite_data_hub",   # 本地包引用
    "langgraph>=0.4",
    "langchain-openai>=0.2",
    "langchain-core>=0.3",
    "pydantic>=2.0",
    "numpy<2.0",
    "tiktoken>=0.7",
]

[project.optional-dependencies]
eval = [
    "ragas>=0.4.3",
    "rouge-score>=0.1.2",
]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.4",
    "black>=24.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/lite_graph_rag"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.ruff]
src = ["src"]
line-length = 100
```

### 5.8 公共接口（`__init__.py`）

```python
from lite_graph_rag.graph.graph import build_rag_graph
from lite_graph_rag.graph.state import RAGState
from lite_graph_rag.config.resolver import QAConfigResolver
from lite_graph_rag.config.sections import (
    MemoryConfig, RetrievalConfig, AnswerConfig, FastLLMConfig, QAConfig,
)
from lite_graph_rag.llm.runnable import LLMRunnable
from lite_graph_rag.llm.factory import LLMFactory

__all__ = [
    "build_rag_graph", "RAGState",
    "QAConfigResolver",
    "MemoryConfig", "RetrievalConfig", "AnswerConfig", "FastLLMConfig", "QAConfig",
    "LLMRunnable", "LLMFactory",
]
```

### 5.9 关键注意事项

| 问题 | 说明 |
|---|---|
| `from src.xxx import` 全量替换 | nodes.py / graph.py / memory/ 内大量 `from src.services.xxx` → 改为 `from lite_graph_rag.xxx` 或 `from lite_data_hub.xxx` |
| `AsyncSession` 传参 | nodes.py 中所有通过 `session` 做 DB 操作的逻辑，提取为 `turns_loader` / `config_loader` 等 Callable，由 `lite_original` 在调用侧提供 |
| `RAG_NODE_META` 字典 | `graph.py` 内用于前端可视化的节点元数据字典，保持不动 |
| `astream_events` 版本锁 | 锁定 `langgraph>=0.4`，使用 `version="v2"` schema，避免 v1/v2 不兼容 |
| o 系列模型路由 | `chat_model.py` 内的 `max_completion_tokens` 自动路由逻辑保持不变 |
| `dc_replace`（`dataclasses.replace`）| `VectorSearchResponse` / `RerankResponse` 是 `@dataclass`，不是 Pydantic，用 `dataclasses.replace()` 而非 `model_copy()` |

---

## 6. `lite_studio` — 前端组件包

### 6.1 包定位

可独立发布的 Vue 3 组件库，不依赖具体后端实现，通过 `configureStudio({ baseURL })` 注入 API 地址，可嵌入任意项目。

### 6.2 源文件映射

| 来源（`lite_original/web/src/`）| 目标（`lite_studio/src/`）| 优先级 |
|---|---|---|
| `components/chat/ChatMessage.vue` | `components/chat/` | P0 |
| `components/chat/AnswerRenderer.vue` | `components/chat/` | P0 |
| `components/chat/DocumentRetrievalStreamItem.vue` | `components/chat/` | P0 |
| `components/chat/DocumentRetrievalAnswerItem.vue` | `components/chat/` | P0 |
| `components/chat/DocumentRetrievalQuestionItem.vue` | `components/chat/` | P0 |
| `components/chat/DocumentRetrievalLoadingItem.vue` | `components/chat/` | P0 |
| `components/chat/AnswerPrelude.vue` | `components/chat/` | P0 |
| `components/chat/ReasoningBlock.vue` | `components/chat/` | P0 |
| `components/chat/CitationCard.vue` + `CitationsList.vue` | `components/chat/` | P0 |
| `components/chat/MarkdownPreview.vue` | `components/chat/` | P0 |
| `components/chat/ChatComposer.vue` | `components/chat/` | P0 |
| `composables/useDocumentQAConversation.ts` | `composables/` | P0 |
| `composables/useIncrementalMarkdown.ts` | `composables/` | P0 |
| `composables/useToast.ts` | `composables/` | P0 |
| `services/axios.ts` | `services/` | P0（需提取 baseURL 注入）|
| `services/chat/documentQAApi.ts` | `services/chat/` | P0 |
| `services/chat/chatApi.ts` | `services/chat/` | P0 |
| `stores/qaSessionStore.ts` | `stores/` | P0 |
| `stores/user.ts` | `stores/` | P0 |
| `pages/chat/DocumentRetrieval.vue` | `pages/` | P0 |
| `components/workflow/RagFlowChart.vue` | `components/workflow/` | P1 |
| `pages/chat/RagFlowPage.vue` | `pages/` | P1 |
| `pages/evaluation/EvalHistory.vue` + `EvalSetManager.vue` | `pages/` | P2 |
| `components/ui/{Toast,Dialog,Drawer,JsonEditor,...}.vue` | `components/ui/` | P1 |
| `components/layouts/MainLayout.vue` | `components/layouts/` | P1 |
| `pages/configuration/QAConfigDefaults.vue` | `pages/` | P2 |
| `pages/configuration/LLMConfig.vue` | `pages/` | P2 |
| `pages/pipeline/` + `pages/resource/` | `pages/` | P2 |

### 6.3 API baseURL 注入改造

当前 `services/axios.ts` 中 baseURL 硬编码为 `http://localhost:8080`。包内版本改为通过配置函数注入：

```typescript
// lite_studio/src/config.ts
let _baseURL = 'http://localhost:8080'

export function configureStudio(options: { baseURL: string }) {
  _baseURL = options.baseURL
}

export function getBaseURL(): string {
  return _baseURL
}

// lite_studio/src/services/axios.ts
import { getBaseURL } from '../config'

const axiosInstance = axios.create({
  baseURL: getBaseURL(),     // 从配置中读取，不硬编码
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})
```

宿主应用使用方式：

```typescript
// 宿主项目（如未来独立部署的 web app）
import { configureStudio, DocumentRetrievalChat } from '@rag-workbench/lite-studio'

configureStudio({ baseURL: 'https://api.your-domain.com' })
app.component('DocumentRetrievalChat', DocumentRetrievalChat)
```

### 6.4 包内目标结构

```
lite_studio/
├── src/
│   ├── config.ts                   ← configureStudio / getBaseURL
│   ├── components/
│   │   ├── chat/                   ← 11 个聊天组件（ChatMessage / AnswerRenderer 等）
│   │   ├── workflow/               ← RagFlowChart
│   │   ├── ui/                     ← Toast / Dialog / Drawer / JsonEditor 等
│   │   └── layouts/                ← MainLayout / MenuItem / MenuSection
│   ├── composables/
│   │   ├── useDocumentQAConversation.ts   ← 核心流式 SSE hook
│   │   ├── useIncrementalMarkdown.ts
│   │   └── useToast.ts
│   ├── services/
│   │   ├── axios.ts                ← baseURL 从 config 读取
│   │   ├── chat/
│   │   │   ├── documentQAApi.ts    ← SSE async generator（6 种 chunk 类型）
│   │   │   └── chatApi.ts          ← 会话 + 消息 CRUD
│   │   └── index.ts
│   ├── stores/
│   │   ├── qaSessionStore.ts       ← Pinia 会话状态
│   │   └── user.ts
│   ├── pages/
│   │   ├── DocumentRetrieval.vue   ← 对话主界面（按需导出）
│   │   ├── RagFlowPage.vue
│   │   └── evaluation/             ← EvalHistory / EvalSetManager（P2）
│   └── index.ts                    ← 包入口，导出公共 API
├── package.json                    ← @rag-workbench/lite-studio
└── vite.config.ts                  ← lib 模式，ESM + CJS 双格式输出
```

### 6.5 `vite.config.ts` lib 模式配置

```typescript
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  build: {
    lib: {
      entry: 'src/index.ts',
      name: 'LiteStudio',
      formats: ['es', 'cjs'],
      fileName: (format) => `lite-studio.${format}.js`,
    },
    rollupOptions: {
      external: ['vue', 'pinia', 'axios', 'vue-router'],
      output: {
        globals: { vue: 'Vue', pinia: 'Pinia' },
      },
    },
  },
})
```

### 6.6 `index.ts` 公共导出

```typescript
// 核心功能
export { useDocumentQAConversation } from './composables/useDocumentQAConversation'
export { useIncrementalMarkdown } from './composables/useIncrementalMarkdown'
export { useToast } from './composables/useToast'

// 组件
export { default as ChatMessage } from './components/chat/ChatMessage.vue'
export { default as AnswerRenderer } from './components/chat/AnswerRenderer.vue'
export { default as DocumentRetrievalStreamItem } from './components/chat/DocumentRetrievalStreamItem.vue'

// API 服务
export * from './services/chat/documentQAApi'
export * from './services/chat/chatApi'

// 配置
export { configureStudio } from './config'

// 完整页面（可选，较大）
export { default as DocumentRetrievalPage } from './pages/DocumentRetrieval.vue'
```

---

## 7. 迁移阶段规划

### Phase 0 — 脚手架搭建 ✅ 已完成

- [x] `lite_original/` 作为只读参考基线（api + web + scripts）
- [x] `lite_data_hub/`：`pyproject.toml` + `src/lite_data_hub/__init__.py`
- [x] `lite_graph_rag/`：`pyproject.toml` + `src/lite_graph_rag/__init__.py`
- [x] `lite_studio/`：`package.json` + `src/.gitkeep`

---

### Phase 1 — `lite_data_hub` 核心迁移

**目标：** Loader / Chunker / Embedding / VectorStore 工厂在包内独立可测试、可安装。

**实施步骤：**

```bash
# Step 1：建立类型文件
# 新建 lite_data_hub/src/lite_data_hub/types.py（ParsedDocument / ChunkResult 等）

# Step 2：复制工厂基础模块（按依赖顺序，先复制被依赖的）
cp -r lite_original/api/src/services/pipeline/engine/loaders/ \
      lite_data_hub/src/lite_data_hub/loaders/
cp -r lite_original/api/src/services/pipeline/engine/chunks/ \
      lite_data_hub/src/lite_data_hub/chunks/
cp -r lite_original/api/src/services/pipeline/engine/embedding/ \
      lite_data_hub/src/lite_data_hub/embedding/
cp -r lite_original/api/src/services/pipeline/engine/collection/ \
      lite_data_hub/src/lite_data_hub/vectorstore/collection/
cp -r lite_original/api/src/services/pipeline/engine/vector_store/ \
      lite_data_hub/src/lite_data_hub/vectorstore/store/

# Step 3：批量替换 import 路径
find lite_data_hub/src -name "*.py" -exec \
  sed -i 's/from src\.services\.pipeline\.engine\./from lite_data_hub./g; \
          s/from src\.core\.logging import setup_logger/import logging; logger = logging.getLogger(__name__)/g' {} \;

# Step 4：复制并重构 SimilaritySearchService
cp lite_original/api/src/services/pipeline/similarity_search_service.py \
   lite_data_hub/src/lite_data_hub/search/similarity_search.py
# 手工改造：移除 AsyncSession，添加 VectorDBConfig / EmbeddingConfig 参数

# Step 5：建立 tests/（mock 向量库 + mock embedding，不需要真实连接）
mkdir -p lite_data_hub/tests
# 编写 conftest.py + test_loaders.py + test_chunks.py + ...

# Step 6：安装并验证
cd lite_data_hub
uv sync --extra dev
uv run pytest -q
```

**import 替换规则（全量）：**

| 替换前 | 替换后 |
|---|---|
| `from src.services.pipeline.engine.loaders.` | `from lite_data_hub.loaders.` |
| `from src.services.pipeline.engine.chunks.` | `from lite_data_hub.chunks.` |
| `from src.services.pipeline.engine.embedding.` | `from lite_data_hub.embedding.` |
| `from src.services.pipeline.engine.collection.` | `from lite_data_hub.vectorstore.collection.` |
| `from src.services.pipeline.engine.vector_store.` | `from lite_data_hub.vectorstore.store.` |
| `from src.core.logging import setup_logger` | `import logging; logger = logging.getLogger(__name__)` |
| `from src.utils.tokenizer_utils import` | 复制 `tokenizer_utils.py` 到 `lite_data_hub/src/lite_data_hub/utils/` |

**验收标准：**

```bash
cd lite_data_hub
uv sync --extra dev
uv run pytest -q
# ✅ 全绿（不需要真实 Milvus/Chroma/GPU，全部 mock）
uv run python -c "from lite_data_hub import LoaderStrategyFactory, SimilaritySearchService; print('OK')"
```

---

### Phase 2 — `lite_graph_rag` 核心迁移

**目标：** LangGraph 编排层在包内独立可测试，可独立调用 `build_rag_graph()` 返回流式结果。

**实施步骤：**

```bash
# Step 1：复制配置 schema
cp lite_original/api/src/schemas/configuration/dto/qa_config_sections_dto.py \
   lite_graph_rag/src/lite_graph_rag/config/sections.py
# 移除 from src. 导入

# Step 2：复制 LLM 子系统
cp -r lite_original/api/src/services/pipeline/engine/llm/ \
      lite_graph_rag/src/lite_graph_rag/llm/

# Step 3：复制 Rerank 工厂
cp -r lite_original/api/src/services/pipeline/engine/rerank/ \
      lite_graph_rag/src/lite_graph_rag/rerank/

# Step 4：复制 Memory 管线（需要改造 builder.py）
cp lite_original/api/src/services/chat/memory/formatter.py \
   lite_graph_rag/src/lite_graph_rag/memory/
cp lite_original/api/src/services/chat/memory/summary.py \
   lite_graph_rag/src/lite_graph_rag/memory/
# builder.py 手工改造：移除 AsyncSession，参数改为 turns: List + embed_fn: Callable

# Step 5：复制 LangGraph graph（需要改造 nodes.py + graph.py）
cp lite_original/api/src/services/graph/state.py \
   lite_graph_rag/src/lite_graph_rag/graph/
cp lite_original/api/src/services/graph/router.py \
   lite_graph_rag/src/lite_graph_rag/graph/
# nodes.py + graph.py 手工改造：节点通过 partial 注入依赖

# Step 6：复制 QAConfigResolver（改造：移除 DB 操作）
cp lite_original/api/src/services/configuration/qa_config_resolver.py \
   lite_graph_rag/src/lite_graph_rag/config/resolver.py

# Step 7：替换 import 路径
find lite_graph_rag/src -name "*.py" -exec \
  sed -i 's/from src\.services\.pipeline\.engine\.llm\./from lite_graph_rag.llm./g; \
          s/from src\.services\.pipeline\.engine\.rerank\./from lite_graph_rag.rerank./g; \
          s/from src\.services\.pipeline\.similarity_search_service/from lite_data_hub.search.similarity_search/g; \
          s/from src\.core\.logging import setup_logger/import logging; logger = logging.getLogger(__name__)/g' {} \;

# Step 8：建立集成测试
cd lite_graph_rag
uv sync --extra dev
uv run pytest -q
```

**import 替换规则（全量）：**

| 替换前 | 替换后 |
|---|---|
| `from src.services.pipeline.engine.llm.` | `from lite_graph_rag.llm.` |
| `from src.services.pipeline.engine.rerank.` | `from lite_graph_rag.rerank.` |
| `from src.services.chat.memory.` | `from lite_graph_rag.memory.` |
| `from src.services.graph.` | `from lite_graph_rag.graph.` |
| `from src.services.pipeline.similarity_search_service` | `from lite_data_hub.search.similarity_search` |
| `from src.schemas.configuration.dto.qa_config_sections_dto import` | `from lite_graph_rag.config.sections import` |
| `from src.services.configuration.qa_config_resolver import` | `from lite_graph_rag.config.resolver import` |

**验收标准：**

```bash
cd lite_graph_rag
uv sync --extra dev
uv run pytest -q
# ✅ 全绿（mock LLM + mock embedding + mock turns_loader，不需要真实 OpenAI key）
uv run python -c "from lite_graph_rag import build_rag_graph, RAGState; print('OK')"
```

---

### Phase 3 — `lite_studio` 核心迁移

**目标：** 对话界面、流式渲染、RAG 可视化组件构建为独立 Vue 3 组件库，ESM 发布。

**实施步骤：**

```bash
# Step 1：安装依赖
cd lite_studio
npm install

# Step 2：复制配置层
# 新建 src/config.ts（configureStudio / getBaseURL）

# Step 3：复制 services（改造 axios.ts 的 baseURL 注入）
cp lite_original/web/src/services/axios.ts lite_studio/src/services/
cp lite_original/web/src/services/chat/documentQAApi.ts lite_studio/src/services/chat/
cp lite_original/web/src/services/chat/chatApi.ts lite_studio/src/services/chat/
# 修改 axios.ts：baseURL 改为 import { getBaseURL } from '../config'

# Step 4：复制 stores
cp lite_original/web/src/stores/qaSessionStore.ts lite_studio/src/stores/
cp lite_original/web/src/stores/user.ts lite_studio/src/stores/

# Step 5：复制 composables
cp lite_original/web/src/composables/useDocumentQAConversation.ts lite_studio/src/composables/
cp lite_original/web/src/composables/useIncrementalMarkdown.ts lite_studio/src/composables/
cp lite_original/web/src/composables/useToast.ts lite_studio/src/composables/

# Step 6：复制组件（P0 优先）
cp -r lite_original/web/src/components/chat/ lite_studio/src/components/
cp -r lite_original/web/src/components/ui/ lite_studio/src/components/

# Step 7：配置 vite.config.ts（lib 模式）+ 编写 src/index.ts 导出

# Step 8：构建验证
npm run type-check
npm run build
```

**验收标准：**

```bash
cd lite_studio
npm install && npm run build
# ✅ dist/ 产出 lite-studio.es.js + lite-studio.cjs.js
# ✅ vue-tsc 无类型错误
```

---

### Phase 4 — 主应用切换（可选）

将 `lite_original/api/` 中的对应模块替换为包引用：

```toml
# lite_original/api/pyproject.toml（追加 uv sources）
[tool.uv.sources]
lite-data-hub = { path = "../../lite_data_hub", editable = true }
lite-graph-rag = { path = "../../lite_graph_rag", editable = true }
```

```bash
cd lite_original/api
uv add lite-data-hub lite-graph-rag
```

替换调用侧（逐步替换，不一次性全改）：

1. `similarity_search_service.py` 中的 `SimilaritySearchService` → 使用 `lite_data_hub` 版
2. `chat/memory/builder.py` → 使用 `lite_graph_rag` 版（lite_original 侧只保留 DB 查询和调用）
3. `services/graph/` → 整体替换为 `lite_graph_rag.graph` 的 `build_rag_graph()`

**验收标准：**

```bash
cd lite_original/api
uv sync
uv run python -m pytest -q
# ✅ 全部 1482 个测试通过
# ✅ 应用可正常启动：uv run uvicorn src.main:app --port 8080
```

---

### Phase 5 — 分仓库（未来）

当某个包稳定且有独立发布需求时：

```bash
git subtree split --prefix=lite_graph_rag -b split/lite_graph_rag
git push git@github.com:your-org/lite-graph-rag.git split/lite_graph_rag:main
```

---

## 8. 配置维度检查清单

### 8.1 环境变量归属

迁移后各包本身**不读取任何环境变量**，env var 的读取和传递仍由 `lite_original/api/src/core/config.py` 负责，通过构造函数参数注入包内服务。

| 环境变量 | 使用方 | 迁移影响 |
|---|---|---|
| `JWT_SECRET_KEY` | lite_original auth | 无 |
| `REDIS_HOST` / `REDIS_PORT` | lite_original auth | 无 |
| `DATABASE_URL` | lite_original DB | 无 |
| `RAGWB_DATA_DIR` / `RAGWB_CACHE_DIR` | lite_original runtime paths | 无 |
| `RETRIEVAL_CACHE_TTL` / `RETRIEVAL_CACHE_MAX_SIZE` | SimilaritySearchService | 包内版本改为构造参数，默认值在类内定义 |
| `LOG_LEVEL` | lite_original logging | 包内使用标准 logging，level 由宿主设置 |
| `LANGCHAIN_TRACING_V2` | lite_graph_rag（可选）| 包内 graph 模块自动继承，无需额外改动 |

### 8.2 `lite_original/api/.env.example` 不变

所有现有 env var 保持不变，Phase 4 后无需新增配置项。

---

## 9. 测试维度检查清单

### 9.1 `lite_data_hub` 测试策略

| 测试文件 | 覆盖内容 | Mock 方式 |
|---|---|---|
| `test_loaders.py` | 14 种 loader factory 注册 + 调用 | 用本地 fixture 文件（PDF/DOCX/CSV…），mock 网络调用 |
| `test_chunks.py` | 4 种切块策略输出格式 + 边界 | `simple` / `layered` 直接跑，`semantic` mock `embed_fn` |
| `test_embedding.py` | Factory 注册 / 缓存键正确性 | mock `sentence-transformers`，不需要真实模型 |
| `test_vectorstore.py` | Collection / VectorStore Factory 注册 | mock Milvus/Chroma client |
| `test_search.py` | `SimilaritySearchService.search()` 流程 | mock vector store + mock embed_fn |

### 9.2 `lite_graph_rag` 测试策略

| 测试文件 | 覆盖内容 | Mock 方式 |
|---|---|---|
| `test_graph.py` | 全 DAG 路径（rag / chitchat / out_of_scope）| mock LLM（`ChatOpenAI` → `FakeListChatModel`）+ mock search |
| `test_memory_builder.py` | 去噪 4 规则 / 去重阈值 / 相关性筛选 | mock `embed_fn` 返回固定向量 |
| `test_rerank.py` | Rerank factory 注册 / 分数归一化 | mock HTTP 请求 |
| `test_config_resolver.py` | 配置合并优先级 / 字段默认值 | 纯数据，无 IO |

### 9.3 `lite_original` 测试不变

迁移期间 `lite_original/api/tests/`（1482 个测试）保持全绿，不做任何修改。Phase 4 切换包引用后，同样要求全绿。

---

## 10. 包间依赖关系图

```
lite_studio (npm / TypeScript)
    ↓ HTTP/SSE only（不直接依赖 Python 包）
lite_original/api (FastAPI 应用)
    ├── Phase 1-3: 直接内含所有逻辑
    └── Phase 4:
        ├── lite_data_hub (Python)  ← loaders / chunks / embedding / vectorstore / search
        └── lite_graph_rag (Python) ← graph / llm / memory / rerank / config
                └── lite_data_hub (Python)

禁止反向依赖：
  ✗ lite_data_hub → lite_graph_rag
  ✗ lite_data_hub → lite_original
  ✗ lite_graph_rag → lite_original
```

---

## 11. 当前状态与进度跟踪

| 包 | Phase | 状态 | 下一步 |
|---|---|---|---|
| `lite_original` | — | ✅ 可运行（1482 测试全绿）| 只读参考，无动作 |
| `lite_data_hub` | Phase 0 ✅ → Phase 1 🔴 | 🟡 骨架已建 | 复制 loaders/chunks/embedding/vectorstore，重构 SimilaritySearchService |
| `lite_graph_rag` | Phase 0 ✅ → Phase 2 🔴 | 🟡 骨架已建 | 依赖 Phase 1 完成后启动 |
| `lite_studio` | Phase 0 ✅ → Phase 3 🔴 | 🟡 骨架已建 | 可与 Phase 1/2 并行进行 |

---

## 12. 与功能迭代的协同

新功能迭代（见 `功能迭代计划.md`）**继续在 `lite_original/` 中推进**，不受迁移阶段阻塞。

| 即将落地的功能 | 迁移时的同步策略 |
|---|---|
| Dense+BM25 并行检索（LangGraph `Send` API）| Phase 2 迁移 nodes.py 时，`retrieve` 节点保留 fan-out 接口预留；Phase 4 切换后直接生效 |
| HyDE（假设文档嵌入节点）| `lite_graph_rag/graph/nodes.py` 在 Phase 2 迁移时预留 `hyde_expand` 节点骨架 |
| Corrective RAG 循环 | `RAGState` 的 `correction_rounds` 字段在 Phase 2 中随 `state.py` 一同迁移 |
| Small-to-Big 切块 | Phase 1 迁移 `chunks/` 时，factory 预留 `small_to_big` 注册槽位 |
| LangGraph Checkpointing | `build_rag_graph()` 函数签名预留 `checkpointer: Optional[BaseCheckpointSaver]` 参数 |
