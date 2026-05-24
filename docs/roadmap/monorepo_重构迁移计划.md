# Monorepo 重构迁移计划

| 项 | 内容 |
|---|---|
| 版本 | v3.0 |
| 更新日期 | 2026-05-24 |
| 策略 | Monorepo with packages — 同仓拆包，渐进迁移，未来可零成本分仓 |
| 参考基线 | `lite_original/`（无测试，迁移时同步补充）|

---

## 1. 决策背景

当前项目（73K 行源码、108 个 endpoint、单一 Git 仓库）**不适合拆分为多个独立 repo**。独立 repo 的收益（独立发布节奏、团队权限隔离）与当前阶段不匹配；跨 repo 接口同步和 Claude Code 单 session 工作区限制反而会拖慢迭代速度。

**选定方案：同一 repo 内按包拆分（Monorepo with packages）。** 各包保持技术独立、边界清晰，当未来时机成熟时可直接 `git subtree split` 提取为独立 repo，历史记录完整保留，迁移成本极低。

### 核心约定

| 约定 | 说明 |
|---|---|
| `lite_original/` 只读 | 迁移期间不破坏其可运行状态；`lite_original` 本身无测试，测试在新包内补充 |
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

### 3.1 设计原则

Monorepo 阶段数据库**暂不拆分**，`lite_original/api/` 的 PostgreSQL 实例统一承载所有表。但即使在当前阶段，也需要按**未来包归属**对表命名和 SQLModel 文件做前瞻性整理，确保将来物理拆分数据库时只需执行预先规划好的 rename migration，不需要重新梳理归属。

---

### 3.2 表归属与命名约定

**前缀规则：**

| 前缀 | 归属包 | 含义 |
|---|---|---|
| `lo_` | lite_original（共享 / 认证层）| 平台级实体，所有包都依赖 |
| `dh_` | lite_data_hub | 数据管线：加载 / 切块 / 嵌入 / 向量库 / 集合 |
| `gr_` | lite_graph_rag | RAG 编排：对话 / 记忆 / 评估 / 配置 |

**完整映射表（当前名 → 目标名 → 归属）：**

| 当前表名 | 目标表名 | 归属 | 备注 |
|---|---|---|---|
| `users` | `lo_users` | lite_original | 认证主体，所有包共用 |
| `document_loaders` | `dh_document_loaders` | lite_data_hub | Loader 配置与策略注册 |
| `chunking_strategies` | `dh_chunking_strategies` | lite_data_hub | Chunk 策略配置 |
| `embedding_models` | `dh_embedding_models` | lite_data_hub | Embedding 模型配置（ingest 主用）|
| `vector_database` | `dh_vector_databases` | lite_data_hub | 向量库连接配置（注意：当前命名无复数，目标统一复数）|
| `collection_metadata` | `dh_collection_metadata` | lite_data_hub | Collection 元数据 |
| `llm_config` | `gr_llm_configs` | lite_graph_rag | LLM 模型配置（对话 / 重写 / 摘要）|
| `rerank_config` | `gr_rerank_configs` | lite_graph_rag | Rerank 模型配置 |
| `prompt_template` | `gr_prompt_templates` | lite_graph_rag | 业务 Prompt 模板（注意：当前命名无复数）|
| `qa_config_defaults` | `gr_qa_config_defaults` | lite_graph_rag | QA 配置默认值 |
| `chat_sessions` | `gr_chat_sessions` | lite_graph_rag | 多轮会话 |
| `messages` | `gr_messages` | lite_graph_rag | 消息（含 reasoning / stats）|
| `message_retrieval_details` | `gr_message_retrieval_details` | lite_graph_rag | 检索引用详情 |
| `eval_sets` | `gr_eval_sets` | lite_graph_rag | 评估数据集 |
| `eval_questions` | `gr_eval_questions` | lite_graph_rag | 评估题目 |
| `evaluation_tasks` | `gr_evaluation_tasks` | lite_graph_rag | 评估任务（UI 触发）|
| `evaluation_runs` | `gr_evaluation_runs` | lite_graph_rag | 评估批次 |
| `evaluation_results` | `gr_evaluation_results` | lite_graph_rag | 逐题结果 |
| `evaluation_baselines` | `gr_evaluation_baselines` | lite_graph_rag | 评估基线 |

> **执行时机：** 表重命名在 **Phase 1 开始前**作为独立 migration（`004_rename_tables_with_prefix.sql`）执行，与包代码迁移同步，不拖到 Phase 5。

---

### 3.3 SQLModel 文件重组（lite_original 内部）

即使表还在同一个 DB，`lite_original/api/src/models/` 下的文件也需要按归属重组，便于将来直接提取到对应包：

**当前结构（扁平）：**
```
models/
├── chat_session.py
├── chunking_strategy.py
├── collection_metadata.py
├── document_loader.py
├── embedding_model.py
├── eval_*.py
├── llm_config.py
├── message.py
├── message_retrieval_detail.py
├── prompt_template.py
├── qa_config_defaults.py
├── rerank_config.py
├── user.py
└── vector_database.py
```

**目标结构（按归属分组）：**
```
models/
├── shared/                        ← lo_ 前缀表
│   ├── __init__.py
│   └── user.py                    ← lo_users
├── data_hub/                      ← dh_ 前缀表
│   ├── __init__.py
│   ├── document_loader.py         ← dh_document_loaders
│   ├── chunking_strategy.py       ← dh_chunking_strategies
│   ├── embedding_model.py         ← dh_embedding_models
│   ├── vector_database.py         ← dh_vector_databases
│   └── collection_metadata.py     ← dh_collection_metadata
└── graph_rag/                     ← gr_ 前缀表
    ├── __init__.py
    ├── llm_config.py              ← gr_llm_configs
    ├── rerank_config.py           ← gr_rerank_configs
    ├── prompt_template.py         ← gr_prompt_templates
    ├── qa_config_defaults.py      ← gr_qa_config_defaults
    ├── chat_session.py            ← gr_chat_sessions
    ├── message.py                 ← gr_messages
    ├── message_retrieval_detail.py← gr_message_retrieval_details
    ├── eval_set.py                ← gr_eval_sets
    ├── eval_question.py           ← gr_eval_questions
    ├── evaluation_task.py         ← gr_evaluation_tasks
    ├── evaluation_run.py          ← gr_evaluation_runs
    ├── evaluation_result.py       ← gr_evaluation_results
    └── evaluation_baseline.py     ← gr_evaluation_baselines
```

SQLModel 类本身同步更名：

| 当前类名 | 目标类名 | 说明 |
|---|---|---|
| `VectorDatabase` | `VectorDatabase`（保留，表名改）| 类名可不改，`__tablename__` 改 |
| `PromptTemplate` | `PromptTemplate`（保留，表名改）| 同上 |
| `LLMConfig` | `LLMConfig`（保留，表名改）| 同上 |
| 其余模型 | 同上原则 | **优先改 `__tablename__`，类名按需改** |

---

### 3.4 SQL Rename Migration

在 `lite_original/api/sql/migrations/` 下新增 `004_rename_tables_with_prefix.sql`，**在 Phase 1 开始前执行**：

```sql
-- 004_rename_tables_with_prefix.sql
-- 执行前备份：pg_dump -d rag_workbench -f backup_before_rename.sql
-- 所有 RENAME 在单个事务内完成，失败整体回滚

BEGIN;

-- lo_ shared
ALTER TABLE users                    RENAME TO lo_users;

-- dh_ lite_data_hub
ALTER TABLE document_loaders         RENAME TO dh_document_loaders;
ALTER TABLE chunking_strategies      RENAME TO dh_chunking_strategies;
ALTER TABLE embedding_models         RENAME TO dh_embedding_models;
ALTER TABLE vector_database          RENAME TO dh_vector_databases;
ALTER TABLE collection_metadata      RENAME TO dh_collection_metadata;

-- gr_ lite_graph_rag
ALTER TABLE llm_config               RENAME TO gr_llm_configs;
ALTER TABLE rerank_config            RENAME TO gr_rerank_configs;
ALTER TABLE prompt_template          RENAME TO gr_prompt_templates;
ALTER TABLE qa_config_defaults       RENAME TO gr_qa_config_defaults;
ALTER TABLE chat_sessions            RENAME TO gr_chat_sessions;
ALTER TABLE messages                 RENAME TO gr_messages;
ALTER TABLE message_retrieval_details RENAME TO gr_message_retrieval_details;
ALTER TABLE eval_sets                RENAME TO gr_eval_sets;
ALTER TABLE eval_questions           RENAME TO gr_eval_questions;
ALTER TABLE evaluation_tasks         RENAME TO gr_evaluation_tasks;
ALTER TABLE evaluation_runs          RENAME TO gr_evaluation_runs;
ALTER TABLE evaluation_results       RENAME TO gr_evaluation_results;
ALTER TABLE evaluation_baselines     RENAME TO gr_evaluation_baselines;

-- Index 重命名（与表同步，避免混淆）
ALTER INDEX IF EXISTS ix_users_account             RENAME TO ix_lo_users_account;
ALTER INDEX IF EXISTS ix_document_loaders_loader_code RENAME TO ix_dh_document_loaders_loader_code;
ALTER INDEX IF EXISTS ix_llm_config_provider       RENAME TO ix_gr_llm_configs_provider;
ALTER INDEX IF EXISTS ix_chat_sessions_user_id     RENAME TO ix_gr_chat_sessions_user_id;
ALTER INDEX IF EXISTS ix_messages_session_id       RENAME TO ix_gr_messages_session_id;
-- （其余 index 同理，省略）

COMMIT;
```

**回滚脚本 `004_rename_tables_with_prefix_down.sql`：**

```sql
BEGIN;

ALTER TABLE lo_users                      RENAME TO users;
ALTER TABLE dh_document_loaders           RENAME TO document_loaders;
ALTER TABLE dh_chunking_strategies        RENAME TO chunking_strategies;
ALTER TABLE dh_embedding_models           RENAME TO embedding_models;
ALTER TABLE dh_vector_databases           RENAME TO vector_database;
ALTER TABLE dh_collection_metadata        RENAME TO collection_metadata;
ALTER TABLE gr_llm_configs                RENAME TO llm_config;
ALTER TABLE gr_rerank_configs             RENAME TO rerank_config;
ALTER TABLE gr_prompt_templates           RENAME TO prompt_template;
ALTER TABLE gr_qa_config_defaults         RENAME TO qa_config_defaults;
ALTER TABLE gr_chat_sessions              RENAME TO chat_sessions;
ALTER TABLE gr_messages                   RENAME TO messages;
ALTER TABLE gr_message_retrieval_details  RENAME TO message_retrieval_details;
ALTER TABLE gr_eval_sets                  RENAME TO eval_sets;
ALTER TABLE gr_eval_questions             RENAME TO eval_questions;
ALTER TABLE gr_evaluation_tasks           RENAME TO evaluation_tasks;
ALTER TABLE gr_evaluation_runs            RENAME TO evaluation_runs;
ALTER TABLE gr_evaluation_results         RENAME TO evaluation_results;
ALTER TABLE gr_evaluation_baselines       RENAME TO evaluation_baselines;

COMMIT;
```

---

### 3.5 跨包外键处理

部分表存在跨归属的外键引用，**当前阶段**（同一 DB）FK 照常工作；**未来分库**（Phase 5）时这些 FK 需要转换为应用层校验。需要提前记录：

| FK 关系 | 当前 | 分库后处理方式 |
|---|---|---|
| `gr_chat_sessions.user_id → lo_users.id` | DB 外键（CASCADE DELETE）| 分库后删除 DB FK，改为 `gr` 服务调用 `lo` API 校验用户存在性 |
| `gr_messages.session_id → gr_chat_sessions.id` | DB 外键 | 同库，保留 |
| `gr_message_retrieval_details.message_id → gr_messages.id` | DB 外键 | 同库，保留 |
| `gr_eval_questions.eval_set_id → gr_eval_sets.id` | DB 外键 | 同库，保留 |
| `gr_evaluation_baselines.run_id → gr_evaluation_runs.id` | DB 外键 | 同库，保留 |
| `gr_evaluation_tasks.eval_set_id → gr_eval_sets.id` | DB 外键 | 同库，保留 |

> **结论：** 跨包 FK 只有 `chat_sessions → users` 这一条；分库时只需解耦这一个 FK，其余均在包内。

---

### 3.6 SQLModel `__tablename__` 同步更新

执行 `004_rename_tables_with_prefix.sql` 后，`lite_original/api/src/models/` 中每个模型的 `__tablename__` 必须同步更新，否则 SQLModel 无法找到表：

```python
# 示例：chat_session.py
class ChatSession(SQLModel, table=True):
    __tablename__ = "gr_chat_sessions"   # 从 "chat_sessions" 改为 "gr_chat_sessions"
    ...

# 示例：document_loader.py
class DocumentLoader(SQLModel, table=True):
    __tablename__ = "dh_document_loaders"  # 从 "document_loaders" 改为 "dh_document_loaders"
    ...

# 示例：user.py
class User(SQLModel, table=True):
    __tablename__ = "lo_users"   # 从 "users" 改为 "lo_users"
    ...
```

**注意：** `User` 表改名后，`chat_sessions.user_id` 的 FK 定义也需同步更新：

```python
# gr_chat_sessions.user_id 的 ForeignKey 声明
user_id: int = Field(
    sa_column=Column(
        BigInteger,
        ForeignKey("lo_users.id", ondelete="CASCADE"),  # "users.id" → "lo_users.id"
        nullable=False,
        index=True,
    )
)
```

---

### 3.7 包内数据类型（与 SQLModel 解耦）

包内**不使用 SQLModel**，改用 `dataclass` 作为包内数据载体，字段命名与未来 DB schema 保持一致：

```python
# lite_data_hub/src/lite_data_hub/types.py
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

@dataclass
class ParsedDocument:
    page_content: str
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ChunkResult:
    chunks: List[ParsedDocument]
    strategy: str
    total_chars: int

@dataclass
class EmbeddingResult:
    vectors: List[List[float]]
    model_name: str
    total_tokens: int

@dataclass
class SearchHit:
    doc_id: str
    text: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)
    rerank_score: Optional[float] = None
```

---

### 3.8 未来物理拆库路径（Phase 5）

当包稳定且需要物理拆库时，执行以下步骤（每个包独立操作）：

```bash
# 以 lite_data_hub 为例
# 1. 在新 DB 创建 schema
createdb data_hub_db
psql -d data_hub_db -c "CREATE USER dh_user WITH PASSWORD 'xxx'; GRANT ALL ON DATABASE data_hub_db TO dh_user;"

# 2. 导出 dh_ 表数据
pg_dump -d rag_workbench \
  -t 'dh_*' \
  --no-owner --no-acl \
  -f dh_tables_dump.sql

# 3. 导入到新 DB
psql -d data_hub_db -f dh_tables_dump.sql

# 4. 验证数据完整性
psql -d data_hub_db -c "SELECT count(*) FROM dh_document_loaders;"
psql -d rag_workbench -c "SELECT count(*) FROM dh_document_loaders;"
# 两个结果相等后继续

# 5. 更新 lite_data_hub 包的 DATABASE_URL 指向 data_hub_db
# 6. 切流量（灰度，先读新库再写新库）
# 7. 确认稳定后删除 rag_workbench 中的 dh_* 表
```

**分库后跨库访问替换清单：**

| 原跨库直接 JOIN | 替换方案 |
|---|---|
| `gr_chat_sessions JOIN lo_users` | `gr` 服务通过 HTTP API 查 `lo` 用户信息，缓存 user_id → account 映射 |
| `gr_*` 调用 `dh_collection_metadata` | `gr` 通过 `lite_data_hub` HTTP API 查 collection 信息 |
| `gr_*` 调用 `dh_embedding_models` | 同上，`gr` 通过 API 获取 embedding 配置 |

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
# Step 0（前置，Phase 1 开始前必须完成）：表重命名 + SQLModel 同步
# 0a. 备份数据库
pg_dump -d rag_workbench -f backup_before_rename_$(date +%Y%m%d).sql

# 0b. 执行 rename migration
psql -d rag_workbench -f lite_original/api/sql/migrations/004_rename_tables_with_prefix.sql

# 0c. 同步 SQLModel __tablename__（批量 sed，再人工校对）
find lite_original/api/src/models -name "*.py" -exec grep -l "__tablename__" {} \; | xargs \
  sed -i \
  -e 's/__tablename__ = "users"/__tablename__ = "lo_users"/' \
  -e 's/__tablename__ = "document_loaders"/__tablename__ = "dh_document_loaders"/' \
  -e 's/__tablename__ = "chunking_strategies"/__tablename__ = "dh_chunking_strategies"/' \
  -e 's/__tablename__ = "embedding_models"/__tablename__ = "dh_embedding_models"/' \
  -e 's/__tablename__ = "vector_database"/__tablename__ = "dh_vector_databases"/' \
  -e 's/__tablename__ = "collection_metadata"/__tablename__ = "dh_collection_metadata"/' \
  -e 's/__tablename__ = "llm_config"/__tablename__ = "gr_llm_configs"/' \
  -e 's/__tablename__ = "rerank_config"/__tablename__ = "gr_rerank_configs"/' \
  -e 's/__tablename__ = "prompt_template"/__tablename__ = "gr_prompt_templates"/' \
  -e 's/__tablename__ = "qa_config_defaults"/__tablename__ = "gr_qa_config_defaults"/' \
  -e 's/__tablename__ = "chat_sessions"/__tablename__ = "gr_chat_sessions"/' \
  -e 's/__tablename__ = "messages"/__tablename__ = "gr_messages"/' \
  -e 's/__tablename__ = "message_retrieval_details"/__tablename__ = "gr_message_retrieval_details"/' \
  -e 's/__tablename__ = "eval_sets"/__tablename__ = "gr_eval_sets"/' \
  -e 's/__tablename__ = "eval_questions"/__tablename__ = "gr_eval_questions"/' \
  -e 's/__tablename__ = "evaluation_tasks"/__tablename__ = "gr_evaluation_tasks"/' \
  -e 's/__tablename__ = "evaluation_runs"/__tablename__ = "gr_evaluation_runs"/' \
  -e 's/__tablename__ = "evaluation_results"/__tablename__ = "gr_evaluation_results"/' \
  -e 's/__tablename__ = "evaluation_baselines"/__tablename__ = "gr_evaluation_baselines"/'

# 0d. 同步 ForeignKey 引用（user_id → lo_users.id）
sed -i 's/ForeignKey("users\.id"/ForeignKey("lo_users.id"/g' \
  lite_original/api/src/models/chat_session.py

# 0e. 重组 models/ 目录结构（新建子目录，移动文件，更新 __init__.py）
mkdir -p lite_original/api/src/models/{shared,data_hub,graph_rag}
# 手工移动文件并更新各目录的 __init__.py（见 3.3 目标结构）

# 0f. 验证应用可正常启动
cd lite_original/api
uv run uvicorn src.main:app --port 8080 &
sleep 3 && curl -s http://localhost:8080/api/health
# ✅ health check 通过后继续 Phase 1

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
# ✅ 应用可正常启动（smoke test）
uv run uvicorn src.main:app --port 8080 &
sleep 3 && curl -s http://localhost:8080/api/health | grep -q "ok"
# ✅ 新包测试全绿（各包内单独验证，见第 9 节）
cd ../../lite_data_hub && uv run pytest -q
cd ../lite_graph_rag && uv run pytest -q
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

## 9. 测试规格（新包必须补充）

> `lite_original` 本身没有测试。迁移的核心质量保障来自**在每个新包内逐步补充单元测试**，覆盖核心能力、典型场景和边界条件。每个 Phase 的验收必须包含对应包的测试全绿。

---

### 9.1 `lite_data_hub` 测试规格

#### `tests/conftest.py` — 共用 Fixtures

```python
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pathlib import Path

FIXTURES_DIR = Path(__file__).parent / "fixtures"

@pytest.fixture
def sample_text() -> str:
    return "这是第一段。\n\n这是第二段，包含更多内容，用于测试切块逻辑。\n\n第三段很短。"

@pytest.fixture
def mock_embed_fn():
    """返回固定向量的 embed_fn，避免真实模型加载"""
    def _embed(texts):
        return [[0.1, 0.2, 0.3] * (len(t) % 10 + 1) for t in texts]
    return _embed

@pytest.fixture
def mock_vector_store():
    store = MagicMock()
    store.search = AsyncMock(return_value=[
        MagicMock(doc_id="doc1", text="检索结果1", score=0.92, metadata={}),
        MagicMock(doc_id="doc2", text="检索结果2", score=0.85, metadata={}),
    ])
    store.upsert = AsyncMock(return_value={"inserted": 2})
    return store
```

#### `tests/test_loaders.py` — 14 种 Loader

```python
# 核心能力
def test_factory_registers_all_14_loaders():
    """factory 注册表包含全部 14 种 loader_code"""
    factory = LoaderStrategyFactory
    factory._init_strategy_registry()
    expected = {
        "pdf_unstructured", "pdf_pymupdf", "pdf_pymupdf4llm",
        "docx", "pptx", "excel", "csv",
        "json", "jsonl", "markdown", "text",
        "xml", "rtf", "toml",
    }
    assert expected.issubset(set(factory._strategy_classes.keys()))

def test_factory_returns_cached_instance():
    """相同参数二次调用返回同一实例（实例缓存生效）"""
    inst1 = LoaderStrategyFactory.create("pdf_pymupdf", {})
    inst2 = LoaderStrategyFactory.create("pdf_pymupdf", {})
    assert inst1 is inst2

def test_factory_unknown_loader_raises():
    with pytest.raises(ValueError, match="未找到"):
        LoaderStrategyFactory.create("nonexistent_loader", {})

# 典型场景
def test_text_loader_returns_parsed_documents(tmp_path):
    file = tmp_path / "hello.txt"
    file.write_text("第一行\n第二行\n第三行")
    loader = LoaderStrategyFactory.create("text", {})
    docs = loader.load(str(file))
    assert len(docs) >= 1
    assert "第一行" in docs[0].page_content

def test_csv_loader_parses_rows(tmp_path):
    file = tmp_path / "data.csv"
    file.write_text("name,age\n张三,25\n李四,30\n")
    loader = LoaderStrategyFactory.create("csv", {})
    docs = loader.load(str(file))
    assert any("张三" in d.page_content for d in docs)

def test_json_loader_flattens_content(tmp_path):
    file = tmp_path / "data.json"
    file.write_text('[{"title": "文档A", "body": "内容A"}]')
    loader = LoaderStrategyFactory.create("json", {})
    docs = loader.load(str(file))
    assert len(docs) >= 1

# 边界条件
def test_text_loader_empty_file(tmp_path):
    """空文件不应抛异常，返回空列表或含空内容的文档"""
    file = tmp_path / "empty.txt"
    file.write_text("")
    loader = LoaderStrategyFactory.create("text", {})
    docs = loader.load(str(file))
    assert isinstance(docs, list)

def test_loader_nonexistent_file_raises():
    loader = LoaderStrategyFactory.create("text", {})
    with pytest.raises((FileNotFoundError, Exception)):
        loader.load("/nonexistent/path/file.txt")
```

#### `tests/test_chunks.py` — 4 种切块策略

```python
# 核心能力
def test_factory_registers_all_4_strategies():
    ChunkingStrategyFactory._init_strategy_registry()
    assert {"simple", "layered", "semantic", "no_chunk"}.issubset(
        set(ChunkingStrategyFactory._strategy_classes.keys())
    )

# simple：固定窗口切块
def test_simple_chunk_respects_chunk_size(sample_text):
    strategy = ChunkingStrategyFactory.create("simple", {"chunk_size": 50, "chunk_overlap": 10})
    docs = [ParsedDocument(page_content=sample_text, metadata={})]
    result = strategy.split(docs)
    assert all(len(c.page_content) <= 80 for c in result.chunks)  # 允许少量超出

def test_simple_chunk_overlap_creates_continuity(sample_text):
    """overlap > 0 时相邻块有重叠内容"""
    strategy = ChunkingStrategyFactory.create("simple", {"chunk_size": 30, "chunk_overlap": 10})
    docs = [ParsedDocument(page_content="ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 5, metadata={})]
    result = strategy.split(docs)
    assert len(result.chunks) >= 2

# layered：按标题层级切块
def test_layered_chunk_splits_on_headers():
    md_text = "# 章节一\n内容一\n## 小节\n详细内容\n# 章节二\n内容二"
    docs = [ParsedDocument(page_content=md_text, metadata={})]
    strategy = ChunkingStrategyFactory.create("layered", {})
    result = strategy.split(docs)
    assert len(result.chunks) >= 2
    assert any("章节一" in c.page_content for c in result.chunks)

# no_chunk：原文直出
def test_no_chunk_returns_original(sample_text):
    docs = [ParsedDocument(page_content=sample_text, metadata={})]
    strategy = ChunkingStrategyFactory.create("no_chunk", {})
    result = strategy.split(docs)
    assert len(result.chunks) == 1
    assert result.chunks[0].page_content == sample_text

# semantic：mock embed_fn
def test_semantic_chunk_calls_embed_fn(sample_text, mock_embed_fn):
    strategy = ChunkingStrategyFactory.create("semantic", {"embed_fn": mock_embed_fn})
    docs = [ParsedDocument(page_content=sample_text * 10, metadata={})]
    result = strategy.split(docs)
    assert len(result.chunks) >= 1

# 边界条件
def test_simple_chunk_single_sentence():
    """单句文本不应被切断或报错"""
    docs = [ParsedDocument(page_content="你好。", metadata={})]
    strategy = ChunkingStrategyFactory.create("simple", {"chunk_size": 100, "chunk_overlap": 0})
    result = strategy.split(docs)
    assert len(result.chunks) == 1

def test_chunk_preserves_metadata():
    """metadata 应透传到切块结果"""
    docs = [ParsedDocument(page_content="内容" * 50, metadata={"source": "test.pdf", "page": 1})]
    strategy = ChunkingStrategyFactory.create("simple", {"chunk_size": 20, "chunk_overlap": 0})
    result = strategy.split(docs)
    assert all(c.metadata.get("source") == "test.pdf" for c in result.chunks)

def test_empty_document_list():
    strategy = ChunkingStrategyFactory.create("simple", {})
    result = strategy.split([])
    assert result.chunks == []
```

#### `tests/test_embedding.py` — Embedding 工厂

```python
# 核心能力
def test_factory_registers_huggingface_alibaba_zhipuai():
    EmbeddingStrategyFactory._init_strategy_registry()
    assert {"huggingface", "alibaba_cloud", "zhipuai"}.issubset(
        set(EmbeddingStrategyFactory._strategy_classes.keys())
    )

def test_factory_alias_keys_resolve():
    """alibaba / bigmodel / zhipu_ai 等别名均可解析"""
    EmbeddingStrategyFactory._init_strategy_registry()
    for alias in ["alibaba", "bigmodel", "zhipu_ai", "z.ai"]:
        assert alias in EmbeddingStrategyFactory._strategy_classes

def test_cache_key_includes_model_config():
    """不同 model_config 得到不同缓存键"""
    key1 = EmbeddingStrategyFactory._get_cache_key("huggingface", "bge-m3", {"local_path": "/a"})
    key2 = EmbeddingStrategyFactory._get_cache_key("huggingface", "bge-m3", {"local_path": "/b"})
    assert key1 != key2

def test_same_params_return_cached_instance():
    """相同参数返回同一实例"""
    with patch("lite_data_hub.embedding.strategies.huggingface_embedding.HuggingFaceEmbeddingStrategy.__init__", return_value=None):
        EmbeddingStrategyFactory.clear_cache()
        inst1 = EmbeddingStrategyFactory.create("huggingface", "bge-m3", {"local_path": "/x"})
        inst2 = EmbeddingStrategyFactory.create("huggingface", "bge-m3", {"local_path": "/x"})
        assert inst1 is inst2

def test_clear_cache_forces_reinstantiation():
    with patch("..."):
        inst1 = EmbeddingStrategyFactory.create("huggingface", "bge-m3", {})
        EmbeddingStrategyFactory.clear_cache()
        inst2 = EmbeddingStrategyFactory.create("huggingface", "bge-m3", {})
        assert inst1 is not inst2

def test_unknown_provider_raises_value_error():
    with pytest.raises(ValueError, match="未找到嵌入策略"):
        EmbeddingStrategyFactory.create("nonexistent", "model", {})
```

#### `tests/test_search.py` — SimilaritySearchService

```python
# 核心能力
@pytest.mark.asyncio
async def test_semantic_search_returns_hits(mock_vector_store, mock_embed_fn):
    config = VectorDBConfig(provider="milvus", vector_db_name="test_db", connection_config={})
    emb_config = EmbeddingConfig(provider="huggingface", model_name="bge-m3", model_config={})
    svc = SimilaritySearchService(config, emb_config)
    svc._vector_store = mock_vector_store
    svc._embed_fn = mock_embed_fn

    hits = await svc.search("查询文本", top_k=5)
    assert len(hits) >= 1
    assert all(isinstance(h, SearchHit) for h in hits)
    assert all(0.0 <= h.score <= 1.0 for h in hits)

@pytest.mark.asyncio
async def test_bm25_search_returns_hits(sample_text, mock_vector_store, mock_embed_fn):
    svc = _make_svc(mock_vector_store, mock_embed_fn)
    hits = await svc.search("查询文本", top_k=5, mode="bm25",
                             corpus=[sample_text, "另一段文本"])
    assert isinstance(hits, list)

@pytest.mark.asyncio
async def test_hybrid_rrf_merges_results(mock_vector_store, mock_embed_fn):
    """混合模式 RRF 结果数不超过 top_k"""
    svc = _make_svc(mock_vector_store, mock_embed_fn)
    hits = await svc.search("查询", top_k=3, mode="hybrid",
                             corpus=["文本A", "文本B", "文本C"])
    assert len(hits) <= 3

# 典型场景
@pytest.mark.asyncio
async def test_similarity_threshold_filters_low_score(mock_vector_store, mock_embed_fn):
    """低于 similarity_threshold 的结果被过滤"""
    mock_vector_store.search = AsyncMock(return_value=[
        MagicMock(doc_id="d1", text="t1", score=0.95, metadata={}),
        MagicMock(doc_id="d2", text="t2", score=0.30, metadata={}),
    ])
    svc = _make_svc(mock_vector_store, mock_embed_fn)
    hits = await svc.search("查询", top_k=10, similarity_threshold=0.8)
    assert all(h.score >= 0.8 for h in hits)

@pytest.mark.asyncio
async def test_create_embed_fn_returns_callable():
    emb_config = EmbeddingConfig(provider="huggingface", model_name="bge-m3",
                                  model_config={"local_path": "/fake"})
    with patch("lite_data_hub.embedding.factory.EmbeddingStrategyFactory.create") as mock_create:
        mock_strategy = MagicMock()
        mock_strategy.embed_documents.return_value = [[0.1, 0.2]]
        mock_create.return_value = mock_strategy
        embed_fn = SimilaritySearchService.create_embed_fn(emb_config)
        result = embed_fn(["test"])
        assert result == [[0.1, 0.2]]

# 边界条件
@pytest.mark.asyncio
async def test_empty_query_returns_empty_or_handles_gracefully(mock_vector_store, mock_embed_fn):
    svc = _make_svc(mock_vector_store, mock_embed_fn)
    mock_vector_store.search = AsyncMock(return_value=[])
    hits = await svc.search("", top_k=5)
    assert isinstance(hits, list)

@pytest.mark.asyncio
async def test_top_k_zero_returns_empty(mock_vector_store, mock_embed_fn):
    svc = _make_svc(mock_vector_store, mock_embed_fn)
    hits = await svc.search("查询", top_k=0)
    assert hits == []

@pytest.mark.asyncio
async def test_vector_store_error_propagates(mock_vector_store, mock_embed_fn):
    mock_vector_store.search = AsyncMock(side_effect=RuntimeError("Milvus 连接失败"))
    svc = _make_svc(mock_vector_store, mock_embed_fn)
    with pytest.raises(RuntimeError, match="Milvus"):
        await svc.search("查询", top_k=5)
```

---

### 9.2 `lite_graph_rag` 测试规格

#### `tests/conftest.py` — 共用 Fixtures

```python
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from langchain_core.messages import AIMessage

@pytest.fixture
def fake_llm():
    """返回固定回复的 mock LLM，不需要真实 API key"""
    llm = MagicMock()
    llm.ainvoke = AsyncMock(return_value=AIMessage(content="mock 回答"))
    llm.astream = AsyncMock(return_value=aiter(["mock ", "回答"]))
    return llm

@pytest.fixture
def fake_embed_fn():
    import numpy as np
    def _embed(texts):
        rng = np.random.default_rng(seed=42)
        return rng.random((len(texts), 128)).tolist()
    return _embed

@pytest.fixture
def sample_turns():
    from lite_graph_rag.memory.builder import MemoryTurn
    return [
        MemoryTurn(question="退款流程是什么？", answer="可以在订单页面申请退款。"),
        MemoryTurn(question="好的谢谢", answer="不客气。"),
        MemoryTurn(question="配送需要多久？", answer="一般 3-5 个工作日。"),
    ]

@pytest.fixture
def mock_search_fn():
    async def _search(query, top_k, **kwargs):
        return [MagicMock(text=f"检索结果_{i}", score=0.9 - i * 0.1) for i in range(top_k)]
    return _search
```

#### `tests/test_memory_builder.py` — 记忆管线（去噪 / 去重 / 相关性）

```python
# 去噪规则
def test_denoise_removes_exact_low_value_words():
    """规则1：精确低价值词表命中应被过滤"""
    builder = _make_builder([
        MemoryTurn(question="好的", answer=""),
        MemoryTurn(question="明白了吗", answer=""),
        MemoryTurn(question="退款流程？", answer="可以在订单页申请。"),
    ])
    result = asyncio.run(builder.build("退款"))
    questions = [t.question for t in result.injected_turns]
    assert "好的" not in questions
    assert "退款流程？" in questions

def test_denoise_preserves_short_but_meaningful_chinese():
    """规则3/4 用词字符数（≥4）：短中文意图轮次不应被误删"""
    builder = _make_builder([
        MemoryTurn(question="退款吗？", answer="支持"),   # 5 个词字符，应保留
        MemoryTurn(question="哦", answer=""),             # 1 个词字符，应过滤
    ])
    result = asyncio.run(builder.build("退款政策"))
    questions = [t.question for t in result.injected_turns]
    assert "退款吗？" in questions
    assert "哦" not in questions

def test_denoise_pattern_match_removes_greeting():
    """规则2：正则模式匹配应过滤寒暄"""
    builder = _make_builder([
        MemoryTurn(question="你好，请问一下", answer="您好！"),
        MemoryTurn(question="配送多久？", answer="3-5天。"),
    ])
    result = asyncio.run(builder.build("快递"))
    questions = [t.question for t in result.injected_turns]
    assert "配送多久？" in questions

# 去重
def test_dedup_removes_near_duplicate_turns():
    """Q+A 联合相似度 ≥ 0.85 的重复轮次应被去除"""
    builder = _make_builder([
        MemoryTurn(question="退款流程是什么", answer="在订单页申请退款。"),
        MemoryTurn(question="退款的流程是什么", answer="订单页面申请退款即可。"),  # 高度相似
        MemoryTurn(question="配送多久", answer="3-5天。"),
    ])
    result = asyncio.run(builder.build("退款"))
    assert len(result.injected_turns) <= 2  # 重复轮次之一被去除

def test_dedup_keeps_similar_but_different_questions():
    """相似度 < 0.85 的轮次不应被去重"""
    builder = _make_builder([
        MemoryTurn(question="退款流程", answer="申请退款。"),
        MemoryTurn(question="退款时间", answer="3-7 个工作日。"),
    ])
    result = asyncio.run(builder.build("退款"))
    assert len(result.injected_turns) == 2

# 相关性筛选
def test_relevance_filters_irrelevant_turns(fake_embed_fn):
    """低于 relevance_min_score 的轮次应被丢弃"""
    import numpy as np
    # 构造：turn1 与 query 语义接近，turn2 完全无关
    turns = [
        MemoryTurn(question="退款政策详细说明", answer="7天无理由退款。"),
        MemoryTurn(question="天气怎么样", answer="今天晴天。"),
    ]
    builder = _make_builder(turns, embed_fn=fake_embed_fn, relevance_min_score=0.5)
    result = asyncio.run(builder.build("我想申请退款"))
    # 天气相关的轮次应被过滤（依赖 embed_fn 的余弦相似度）
    assert all("天气" not in t.question for t in result.injected_turns)

def test_relevance_skip_when_candidates_lte_recent_turns_and_threshold_zero():
    """candidates ≤ recent_turns 且 threshold=0 时应跳过 embedding 调用"""
    embed_fn_called = []
    def tracking_embed_fn(texts):
        embed_fn_called.append(len(texts))
        return [[0.1] * 3 for _ in texts]

    turns = [MemoryTurn(question="问题", answer="回答")]
    builder = _make_builder(turns, embed_fn=tracking_embed_fn,
                             recent_turns=5, relevance_min_score=0.0)
    asyncio.run(builder.build("查询"))
    assert len(embed_fn_called) == 0  # 应跳过

def test_turns_reordered_chronologically_after_relevance():
    """相关性筛选后结果应按时序重排，而非按相关性分数排序"""
    turns = [
        MemoryTurn(question="第一轮", answer="回答一", timestamp=1),
        MemoryTurn(question="第二轮", answer="回答二", timestamp=2),
        MemoryTurn(question="第三轮", answer="回答三", timestamp=3),
    ]
    builder = _make_builder(turns, fake_embed_fn)
    result = asyncio.run(builder.build("查询"))
    ts = [t.timestamp for t in result.injected_turns]
    assert ts == sorted(ts)

# 边界条件
def test_empty_turns_returns_empty_context():
    builder = _make_builder([])
    result = asyncio.run(builder.build("任意查询"))
    assert result.injected_turns == []

def test_all_turns_denoised_returns_empty_context():
    builder = _make_builder([
        MemoryTurn(question="嗯", answer=""),
        MemoryTurn(question="哦", answer=""),
    ])
    result = asyncio.run(builder.build("查询"))
    assert result.injected_turns == []
```

#### `tests/test_graph.py` — LangGraph DAG 全路径

```python
# 核心能力：三条 intent 路径均跑通
@pytest.mark.asyncio
async def test_rag_intent_full_path(fake_llm, mock_search_fn):
    """rag intent → build_memory → rewrite_query → retrieve → 返回检索结果"""
    graph = build_rag_graph(
        turns_loader=AsyncMock(return_value=[]),
        embed_fn_factory=lambda: lambda texts: [[0.1] * 3 for _ in texts],
        search_service_factory=lambda: MagicMock(search=mock_search_fn),
        config_resolver=_make_resolver(),
    )
    with patch("lite_graph_rag.graph.nodes._classify_intent", return_value="rag"):
        result = await graph.ainvoke({
            "question": "退款流程是什么",
            "session_id": "sess-001",
        })
    assert result["search_results"] is not None
    assert len(result["search_results"]) > 0

@pytest.mark.asyncio
async def test_chitchat_intent_early_return(fake_llm, mock_search_fn):
    """chitchat intent → early_return，跳过检索和记忆节点"""
    graph = build_rag_graph(...)
    with patch("lite_graph_rag.graph.nodes._classify_intent", return_value="chitchat"):
        result = await graph.ainvoke({"question": "你好", "session_id": "sess-002"})
    assert result.get("search_results") is None or result["search_results"] == []
    assert result["early_return"] is True

@pytest.mark.asyncio
async def test_out_of_scope_intent_early_return(fake_llm):
    """out_of_scope intent → early_return，不触发检索"""
    graph = build_rag_graph(...)
    with patch("lite_graph_rag.graph.nodes._classify_intent", return_value="out_of_scope"):
        result = await graph.ainvoke({"question": "帮我写首诗", "session_id": "sess-003"})
    assert result["early_return"] is True

# node_progress 事件
@pytest.mark.asyncio
async def test_astream_events_emits_node_progress(fake_llm, mock_search_fn):
    """astream_events 应推送各节点的 node_progress 事件"""
    graph = build_rag_graph(...)
    events = []
    async for event in graph.astream_events({"question": "查询", "session_id": "s"}, version="v2"):
        if event["event"] in ("on_chain_start", "on_chain_end"):
            events.append(event["name"])
    assert "build_memory" in events or "retrieve" in events

# 查询重写
@pytest.mark.asyncio
async def test_rewrite_applied_written_to_state(fake_llm, mock_search_fn):
    """查询重写成功后，state 中 rewrite_applied=True 且 retrieval_query != original_query"""
    fake_llm.ainvoke = AsyncMock(return_value=AIMessage(content="退款申请步骤详细说明"))
    graph = build_rag_graph(...)
    result = await graph.ainvoke({"question": "退款怎么弄", "session_id": "s"})
    assert result["original_query"] == "退款怎么弄"
    # rewrite 结果写入 state
    assert "retrieval_query" in result

# 边界条件
@pytest.mark.asyncio
async def test_empty_question_does_not_crash(fake_llm, mock_search_fn):
    graph = build_rag_graph(...)
    result = await graph.ainvoke({"question": "", "session_id": "s"})
    assert isinstance(result, dict)

@pytest.mark.asyncio
async def test_search_returns_empty_list(fake_llm):
    mock_search = AsyncMock(return_value=[])
    graph = build_rag_graph(search_service_factory=lambda: MagicMock(search=mock_search), ...)
    result = await graph.ainvoke({"question": "某查询", "session_id": "s"})
    assert result["search_results"] == []
```

#### `tests/test_llm_runnable.py` — LLM 子系统

```python
# 核心能力
@pytest.mark.asyncio
async def test_llm_runnable_ainvoke_returns_content(fake_llm):
    runnable = LLMRunnable(llm=fake_llm)
    result = await runnable.ainvoke("测试 prompt")
    assert isinstance(result, str)
    assert len(result) > 0

@pytest.mark.asyncio
async def test_llm_runnable_astream_yields_chunks(fake_llm):
    chunks = []
    async for chunk in LLMRunnable(llm=fake_llm).astream("测试"):
        chunks.append(chunk)
    assert len(chunks) > 0

# reasoning_content 提取
def test_chat_model_extracts_reasoning_content():
    """supports_reasoning=True 时应从 additional_kwargs 提取 reasoning_content"""
    msg = AIMessage(content="答案", additional_kwargs={"reasoning_content": "推理过程"})
    result = ChatOpenAIExtended._extract_reasoning(msg)
    assert result == "推理过程"

def test_chat_model_returns_none_reasoning_for_normal_model():
    msg = AIMessage(content="答案", additional_kwargs={})
    result = ChatOpenAIExtended._extract_reasoning(msg)
    assert result is None

# o-系列模型路由
def test_o_series_model_uses_max_completion_tokens():
    """o 系列模型参数应使用 max_completion_tokens 而非 max_tokens"""
    config = {"model_name": "o1-mini", "default_parameters": {"max_tokens": 1000}}
    params = LLMFactory._normalize_params_for_o_series(config)
    assert "max_completion_tokens" in params
    assert "max_tokens" not in params

# 边界条件
@pytest.mark.asyncio
async def test_llm_runnable_handles_api_error():
    """LLM API 报错时应透传异常，不吞错"""
    fake_llm = MagicMock()
    fake_llm.ainvoke = AsyncMock(side_effect=Exception("API rate limit"))
    with pytest.raises(Exception, match="rate limit"):
        await LLMRunnable(llm=fake_llm).ainvoke("test")
```

#### `tests/test_config_resolver.py` — QAConfigResolver

```python
# 核心能力
def test_resolve_uses_defaults_when_no_overrides():
    defaults = QAConfigDefaultsData(
        memory={"enabled": True, "recent_turns": 5},
        retrieval={"top_k": 5, "retrieve_n": 10},
        answer={},
    )
    resolver = QAConfigResolver(defaults)
    config = resolver.resolve({})
    assert config.memory.enabled is True
    assert config.retrieval.top_k == 5

def test_resolve_overrides_take_precedence():
    defaults = QAConfigDefaultsData(memory={"enabled": True, "recent_turns": 5}, ...)
    resolver = QAConfigResolver(defaults)
    config = resolver.resolve({"memory": {"recent_turns": 10}})
    assert config.memory.recent_turns == 10  # override 生效
    assert config.memory.enabled is True      # 未覆盖字段保留默认值

# 典型场景
def test_resolve_query_expansion_defaults():
    resolver = QAConfigResolver(QAConfigDefaultsData(...))
    config = resolver.resolve({})
    assert config.retrieval.query_expansion_enabled is False  # 默认关闭
    assert config.retrieval.query_expansion_count == 3

def test_resolve_memory_relevance_min_score_default():
    resolver = QAConfigResolver(QAConfigDefaultsData(...))
    config = resolver.resolve({})
    assert config.memory.relevance_min_score == 0.3

# 边界条件
def test_resolve_unknown_override_key_ignored():
    """未知字段的 override 不应抛异常"""
    resolver = QAConfigResolver(QAConfigDefaultsData(...))
    config = resolver.resolve({"unknown_section": {"foo": "bar"}})
    assert config is not None

def test_resolve_empty_overrides_equals_defaults():
    defaults_data = QAConfigDefaultsData(memory={"enabled": False}, ...)
    resolver = QAConfigResolver(defaults_data)
    assert resolver.resolve({}).memory.enabled is False
```

#### `tests/test_rerank.py` — Rerank 工厂

```python
def test_factory_registers_alibaba_zhipuai_local():
    RerankStrategyFactory._init_strategy_registry()
    assert {"alibaba", "zhipuai", "local"}.issubset(
        set(RerankStrategyFactory._strategy_classes.keys())
    )

@pytest.mark.asyncio
async def test_rerank_returns_sorted_by_score():
    """rerank 结果应按分数降序排列"""
    with patch("httpx.AsyncClient.post") as mock_post:
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"results": [
                {"index": 1, "relevance_score": 0.95},
                {"index": 0, "relevance_score": 0.72},
            ]}
        )
        strategy = RerankStrategyFactory.create("alibaba", {"api_key": "fake"})
        docs = ["文档A", "文档B"]
        result = await strategy.rerank("查询", docs, top_n=2)
        assert result[0].rerank_score >= result[1].rerank_score

@pytest.mark.asyncio
async def test_rerank_top_n_limits_output():
    with patch("httpx.AsyncClient.post") as mock_post:
        mock_post.return_value = MagicMock(...)
        strategy = RerankStrategyFactory.create("alibaba", {"api_key": "fake"})
        result = await strategy.rerank("查询", ["A", "B", "C", "D"], top_n=2)
        assert len(result) <= 2

@pytest.mark.asyncio
async def test_rerank_api_error_raises():
    with patch("httpx.AsyncClient.post", side_effect=Exception("连接超时")):
        strategy = RerankStrategyFactory.create("alibaba", {"api_key": "fake"})
        with pytest.raises(Exception, match="连接超时"):
            await strategy.rerank("查询", ["文档"], top_n=1)
```

---

### 9.3 验收门槛

每个 Phase 完成的硬性标准：

| Phase | 必须通过的测试 | 覆盖率要求 |
|---|---|---|
| Phase 1（lite_data_hub）| `test_loaders.py` + `test_chunks.py` + `test_embedding.py` + `test_search.py` 全绿 | 核心类（Factory / SimilaritySearchService）行覆盖 ≥ 80% |
| Phase 2（lite_graph_rag）| `test_memory_builder.py` + `test_graph.py` + `test_llm_runnable.py` + `test_config_resolver.py` + `test_rerank.py` 全绿 | memory pipeline + graph DAG 行覆盖 ≥ 80% |
| Phase 3（lite_studio）| `npm run type-check` 无报错 + 手工验证对话流程（stream / memory badge / rewrite badge 正确展示）| TypeScript 无 `any` 类型泄漏 |
| Phase 4（切换引用）| lite_data_hub + lite_graph_rag 测试全绿 + `uvicorn` 启动 smoke test 通过 | — |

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

| 包 / 任务 | Phase | 状态 | 下一步 |
|---|---|---|---|
| `lite_original` — 表重命名 + models 重组 | Phase 0-pre 🔴 | 🔴 未开始 | 执行 `004_rename_tables_with_prefix.sql` + 更新全部 `__tablename__` + 重组 `models/` 目录 |
| `lite_original` — 应用层 | — | ✅ 可运行 | 表重命名后验证 health check |
| `lite_data_hub` | Phase 0 ✅ → Phase 1 🔴 | 🟡 骨架已建 | 前置 Phase 0-pre 完成后，复制 engine/ 各工厂，重构 SimilaritySearchService |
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
