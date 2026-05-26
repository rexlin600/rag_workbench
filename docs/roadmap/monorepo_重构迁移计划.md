# Monorepo 重构迁移计划

| 项 | 内容 |
|---|---|
| 版本 | v8.0 |
| 更新日期 | 2026-05-26 |
| 核心模式 | **基础设施层（可复用库）+ 应用层（上层应用）**，uv workspace 单体部署 |
| 参考基线 | `lite_original/`（**只读参考，不再开发**；仅允许读取代码）|

---

## 1. 目标与设计动机

### 1.1 要解决的问题

当前 `lite_original` 是单体：LLM 能力、数据处理能力、RAG 业务逻辑三者耦合在同一代码库。  
**后续若要构建 Self-RAG、Agent、Graph RAG 等新应用，需要把加载/切块/向量化、LLM/Rerank 配置管理全部重写一遍。**

### 1.2 目标架构

将后端拆分为**两层**：

```
┌───────────────────────────────────────────────────────────────┐
│  应用层（Application Layer）                                   │
│  lite_graph_rag_app   lite_self_rag（未来）   lite_agent（未来）  │
│  各应用只写算法逻辑，不重复实现基础能力                        │
└────────────────────────┬──────────────────────────────────────┘
                         │ Python import（单体部署，零 HTTP 开销）
┌────────────────────────┴──────────────────────────────────────┐
│  基础设施层（Infrastructure Layer）                            │
│  lite_model_layer               lite_knowledge_layer                  │
│  LLM / Embedding / Rerank      Loader / Chunk / VectorStore   │
│  策略工厂 + 配置管理            摄入管道 + 检索服务             │
└───────────────────────────────────────────────────────────────┘
```

### 1.3 核心原则

| 原则 | 说明 |
|---|---|
| 分层复用 | 基础设施包稳定不变，应用层按需组合 |
| 单体部署 | 全部包在同一进程内，Python import 调用，无 HTTP 开销 |
| 依赖单向 | `lite_graph_rag_app` → `lite_knowledge_layer` → `lite_model_layer`，禁止反向 |
| 共享基础设施 | DB / Auth / Cache / Logging 统一在 `app/core/` 中，各包通过依赖注入使用 |
| 平滑升级路径 | 如未来需要拆成独立服务，只需在包边界上加 HTTP 层，调用方几乎不变 |
| `lite_original` 只读参考 | **不再开发**，仅用于读取代码参考；新功能只在 `app/` 下推进 |

---

## 2. 分层定义

### 2.1 基础设施层（Infrastructure）

**职责：** 提供可复用的原子能力，不感知任何 RAG 业务逻辑。

| 包 | 对外提供的能力 | 不包含 |
|---|---|---|
| `lite_model_layer` | `LLMFactory`、`EmbeddingFactory`、`RerankFactory`；LLM/Embedding/Rerank 配置 CRUD | 任何 RAG 链路、对话会话、检索逻辑 |
| `lite_knowledge_layer` | `SearchService`、`IngestService`、`LoaderFactory`、`ChunkFactory`；Collection 配置 CRUD；文档/切块/向量资源管理 | RAG 编排、记忆管线 |

### 2.2 应用层（Application）

**职责：** 基于基础设施包构建具体的 RAG / Agent 产品，只实现算法差异部分。

| 包 | 复用的基础能力 | 自有实现 |
|---|---|---|
| `lite_graph_rag_app` | LLM 推理、Embedding、Rerank、文档检索 | LangGraph 编排、Memory 管线、KnowledgeBase、QA 任务管理 |
| `lite_self_rag`（未来）| 同上 | Grade/Correct 循环、Self-Reflection 逻辑 |
| `lite_agent`（未来）| 同上 | Tool Calling、Plan-Execute 框架 |

### 2.3 层间调用方式

```python
# 应用层直接 import 基础设施包（Python import，非 HTTP）
# lite_graph_rag_app/src/lite_graph_rag_app/services/retrieval_service.py

from lite_model_layer.providers.embedding import EmbeddingFactory
from lite_model_layer.providers.rerank import RerankFactory
from lite_knowledge_layer.search import SearchService

class RetrievalService:
    def __init__(self, search_svc: SearchService, reranker):
        self.search_svc = search_svc
        self.reranker   = reranker

    @classmethod
    async def create(cls, session: AsyncSession, config: RetrievalConfig) -> "RetrievalService":
        embedding_model = await fetch_embedding_model(session, config.embedding_model_id)
        vector_db       = await fetch_vector_db(session, config.vector_db_id)
        embed_fn  = EmbeddingFactory.create(embedding_model).embed_documents
        reranker  = RerankFactory.create(config.rerank_model) if config.enable_rerank else None
        return cls(SearchService(vector_db.to_config(), embed_fn), reranker)
```

---

## 3. 仓库结构

### 3.1 全局目录

```
rag_workbench/
├── lite_original/              ← 只读参考基线（持续迭代，不封版）
│   ├── api/
│   └── web/
│
├── lite_model_layer/            ← 基础设施包 1（Python 库）
│   ├── src/lite_model_layer/
│   └── pyproject.toml
│
├── lite_knowledge_layer/              ← 基础设施包 2（Python 库）
│   ├── src/lite_knowledge_layer/
│   └── pyproject.toml
│
├── lite_graph_rag_app/             ← 应用包 1（当前 RAG 系统）
│   ├── src/lite_graph_rag_app/
│   └── pyproject.toml
│
├── app/                        ← 主入口（薄壳：组装 + 共享核心）
│   ├── src/app/
│   │   ├── main.py             ← FastAPI app，include_router 所有包
│   │   └── core/               ← 共享基础设施（DB / Auth / Cache / Logging）
│   └── pyproject.toml          ← app 包配置，依赖所有子包
│
├── pyproject.toml              ← uv workspace 根（成员：4 包）
├── docs/roadmap/
├── 功能迭代计划.md
└── CLAUDE.md

# 待清理（Phase 0 完成时一并处理）：
# /api/        ← 旧部署残留，可删除
# /web/        ← 旧部署残留，可删除
```

### 3.2 `lite_model_layer/` 详细结构

每个文件后标注对应的 `lite_original/api/src/` 源路径。

```
lite_model_layer/
├── src/lite_model_layer/
│   ├── __init__.py                          ← 公开 API（见第 6 节）
│   ├── models/
│   │   ├── __init__.py
│   │   ├── llm_config.py                    ← models/llm_config.py（+schema="studio"）
│   │   ├── embedding_model.py               ← models/embedding_model.py（+schema="studio"）
│   │   └── rerank_config.py                 ← models/rerank_config.py（+schema="studio"）
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── dto/
│   │   │   ├── __init__.py
│   │   │   ├── llm_config_dto.py            ← schemas/configuration/dto/llm_config_dto.py
│   │   │   ├── embedding_model_dto.py       ← schemas/resource/dto/embedding_model_dto.py
│   │   │   └── rerank_config_dto.py         ← schemas/resource/dto/rerank_config_dto.py
│   │   ├── req/
│   │   │   ├── __init__.py
│   │   │   ├── llm_config_req.py            ← schemas/configuration/req/llm_config_req.py
│   │   │   ├── embedding_model_req.py       ← schemas/resource/req/embedding_model_req.py
│   │   │   └── rerank_config_req.py         ← schemas/resource/req/rerank_config_req.py
│   │   └── resp/
│   │       ├── __init__.py
│   │       ├── llm_config_resp.py           ← schemas/configuration/resp/llm_config_resp.py
│   │       ├── embedding_model_resp.py      ← schemas/resource/resp/embedding_model_resp.py
│   │       └── rerank_config_resp.py        ← schemas/resource/resp/rerank_config_resp.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── base_service.py                  ← services/common/base_service.py（复制）
│   │   ├── llm_config_service.py            ← services/configuration/llm_config_service.py
│   │   ├── embedding_model_service.py       ← services/configuration/embedding_model_service.py
│   │   └── rerank_config_service.py         ← services/configuration/rerank_config_service.py
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── llm/
│   │   │   ├── __init__.py
│   │   │   ├── factory.py                   ← services/pipeline/engine/llm/factory.py
│   │   │   ├── runnable.py                  ← services/pipeline/engine/llm/runnable.py
│   │   │   ├── chat_model.py                ← services/pipeline/engine/llm/chat_model.py
│   │   │   └── types.py                     ← services/pipeline/engine/llm/types.py
│   │   ├── embedding/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                      ← services/pipeline/engine/embedding/base.py
│   │   │   ├── factory.py                   ← services/pipeline/engine/embedding/factory.py
│   │   │   └── strategies/
│   │   │       ├── __init__.py
│   │   │       ├── alibaba_cloud_embedding.py  ← engine/embedding/strategies/alibaba_cloud_embedding.py
│   │   │       ├── huggingface_embedding.py    ← engine/embedding/strategies/huggingface_embedding.py
│   │   │       └── zhipuai_embedding.py        ← engine/embedding/strategies/zhipuai_embedding.py
│   │   └── rerank/
│   │       ├── __init__.py
│   │       ├── base.py                      ← services/pipeline/engine/rerank/base.py
│   │       ├── factory.py                   ← services/pipeline/engine/rerank/factory.py
│   │       └── strategies/
│   │           ├── __init__.py
│   │           ├── alibaba_rerank.py        ← engine/rerank/strategies/alibaba_rerank.py
│   │           ├── local_rerank.py          ← engine/rerank/strategies/local_rerank.py
│   │           └── zhipuai_rerank.py        ← engine/rerank/strategies/zhipuai_rerank.py
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── tokenizer_utils.py               ← utils/tokenizer_utils.py
│   │   └── parameter_utils.py               ← utils/parameter_utils.py
│   └── controller/
│       ├── __init__.py
│       ├── llm_config_api.py                ← controller/configuration/llm_config_api.py
│       ├── embedding_model_api.py           ← controller/configuration/embedding_model_api.py
│       └── rerank_config_api.py             ← controller/configuration/rerank_config_api.py
├── router.py                                ← 聚合 controller/ 所有路由，挂载到 app
├── tests/
│   ├── conftest.py
│   ├── test_llm_factory.py
│   ├── test_embedding_factory.py
│   └── test_rerank_factory.py
└── pyproject.toml
```

### 3.3 `lite_knowledge_layer/` 详细结构

每个文件后标注对应的 `lite_original/api/src/` 源路径。

```
lite_knowledge_layer/
├── src/lite_knowledge_layer/
│   ├── __init__.py                                   ← 公开 API（见第 6 节）
│   ├── models/
│   │   ├── __init__.py
│   │   ├── document_loader.py                        ← models/document_loader.py（+schema="hub"）
│   │   ├── chunking_strategy.py                      ← models/chunking_strategy.py（+schema="hub"）
│   │   ├── vector_database.py                        ← models/vector_database.py（+schema="hub"）
│   │   ├── collection_metadata.py                    ← models/collection_metadata.py（+schema="hub"）
│   │   ├── datahub_document.py                       ← 新增，schema="hub"
│   │   ├── datahub_chunk.py                          ← 新增，schema="hub"
│   │   └── ingestion_job.py                          ← 新增，schema="hub"
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── configuration/                            ← 对应 lite_original schemas/resource/（配置类）
│   │   │   ├── __init__.py
│   │   │   ├── dto/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── document_loader_dto.py            ← schemas/resource/dto/document_loader_dto.py
│   │   │   │   ├── chunking_strategy_dto.py          ← schemas/resource/dto/chunking_strategy_dto.py
│   │   │   │   └── vector_database_dto.py            ← schemas/resource/dto/vector_database_dto.py
│   │   │   ├── req/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── document_loader_req.py            ← schemas/resource/req/document_loader_req.py
│   │   │   │   ├── chunking_strategy_req.py          ← schemas/resource/req/chunking_strategy_req.py
│   │   │   │   ├── vector_database_req.py            ← schemas/resource/req/vector_database_req.py
│   │   │   │   └── collection_req.py                 ← schemas/resource/req/collection_req.py
│   │   │   └── resp/
│   │   │       ├── __init__.py
│   │   │       ├── document_loader_resp.py           ← schemas/resource/resp/document_loader_resp.py
│   │   │       ├── chunking_strategy_resp.py         ← schemas/resource/resp/chunking_strategy_resp.py
│   │   │       ├── vector_database_resp.py           ← schemas/resource/resp/vector_database_resp.py
│   │   │       └── collection_resp.py                ← schemas/resource/resp/collection_resp.py
│   │   ├── pipeline/                                 ← 对应 lite_original schemas/pipeline/
│   │   │   ├── __init__.py
│   │   │   ├── dto/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── loaded_document_dto.py            ← schemas/pipeline/dto/loaded_document_dto.py
│   │   │   │   ├── chunked_document_dto.py           ← schemas/pipeline/dto/chunked_document_dto.py
│   │   │   │   ├── embedded_document_dto.py          ← schemas/pipeline/dto/embedded_document_dto.py
│   │   │   │   ├── document_structure_dto.py         ← schemas/pipeline/dto/document_structure_dto.py
│   │   │   │   ├── loader_config_dto.py              ← schemas/pipeline/dto/loader_config_dto.py
│   │   │   │   └── rerank_dto.py                     ← schemas/pipeline/dto/rerank_dto.py
│   │   │   ├── req/
│   │   │   │   ├── __init__.py
│   │   │   │   └── similarity_search_req.py          ← schemas/pipeline/req/similarity_search_req.py
│   │   │   └── resp/
│   │   │       ├── __init__.py
│   │   │       ├── loaded_document_resp.py           ← schemas/pipeline/resp/loaded_document_resp.py
│   │   │       ├── chunked_document_resp.py          ← schemas/pipeline/resp/chunked_document_resp.py
│   │   │       ├── embedded_document_resp.py         ← schemas/pipeline/resp/embedded_document_resp.py
│   │   │       └── similarity_search_resp.py         ← schemas/pipeline/resp/similarity_search_resp.py
│   │   └── resource/                                 ← 对应 lite_original schemas/resource/（数据类）
│   │       ├── __init__.py
│   │       ├── req/
│   │       │   ├── __init__.py
│   │       │   └── vector_data_req.py                ← schemas/resource/req/vector_data_req.py
│   │       └── resp/
│   │           ├── __init__.py
│   │           └── vector_data_resp.py               ← schemas/resource/resp/vector_data_resp.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── base_service.py                           ← services/common/base_service.py（复制）
│   │   ├── document_loader_service.py                ← services/configuration/document_loaders_service.py
│   │   ├── chunking_strategy_service.py              ← services/configuration/chunk_strategy_service.py
│   │   ├── vector_database_service.py                ← services/configuration/vector_database_service.py
│   │   ├── collection_service.py                     ← services/resource/collection_manage_service.py
│   │   ├── collection_metadata_service.py            ← services/resource/collection_metadata_service.py
│   │   ├── load_document_service.py                  ← services/pipeline/load_document_service.py
│   │   ├── embedding_document_service.py             ← services/pipeline/embedding_document_service.py
│   │   ├── vector_store_service.py                   ← services/pipeline/vector_store_service.py
│   │   ├── loaded_document_service.py                ← services/resource/loaded_document_service.py
│   │   ├── chunked_document_service.py               ← services/resource/chunked_document_service.py
│   │   ├── embedded_document_service.py              ← services/resource/embedded_document_service.py
│   │   └── vector_data_manage_service.py             ← services/resource/vector_data_manage_service.py
│   ├── engine/                                       ← 对应 lite_original services/pipeline/engine/
│   │   ├── __init__.py
│   │   ├── loaders/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                               ← services/pipeline/engine/loaders/base.py
│   │   │   ├── factory.py                            ← services/pipeline/engine/loaders/factory.py
│   │   │   └── strategies/
│   │   │       ├── langchain/
│   │   │       │   ├── __init__.py
│   │   │       │   ├── csv_loader.py                 ← engine/loaders/strategies/langchain/csv_loader.py
│   │   │       │   ├── docx2txt_loader.py            ← engine/loaders/strategies/langchain/docx2txt_loader.py
│   │   │       │   ├── json_loader.py                ← engine/loaders/strategies/langchain/json_loader.py
│   │   │       │   ├── jsonl_loader.py               ← engine/loaders/strategies/langchain/jsonl_loader.py
│   │   │       │   ├── pymupdf_loader.py             ← engine/loaders/strategies/langchain/pymupdf_loader.py
│   │   │       │   ├── text_loader.py                ← engine/loaders/strategies/langchain/text_loader.py
│   │   │       │   ├── toml_loader.py                ← engine/loaders/strategies/langchain/toml_loader.py
│   │   │       │   ├── unstructured_excel_loader.py  ← 同名
│   │   │       │   ├── unstructured_markdown_loader.py ← 同名
│   │   │       │   ├── unstructured_pdf_loader.py    ← 同名
│   │   │       │   ├── unstructured_pptx_loader.py   ← 同名
│   │   │       │   ├── unstructured_rtf_loader.py    ← 同名
│   │   │       │   ├── unstructured_word_loader.py   ← 同名
│   │   │       │   └── unstructured_xml_loader.py    ← 同名
│   │   │       └── others/
│   │   │           ├── __init__.py
│   │   │           └── pymupdf4llm_loader.py         ← engine/loaders/strategies/others/pymupdf4llm_loader.py
│   │   ├── chunks/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                               ← services/pipeline/engine/chunks/base.py
│   │   │   ├── factory.py                            ← services/pipeline/engine/chunks/factory.py
│   │   │   └── strategies/
│   │   │       ├── __init__.py
│   │   │       ├── simple_chunk.py                   ← engine/chunks/strategies/simple_chunk.py
│   │   │       ├── layered_chunk.py                  ← engine/chunks/strategies/layered_chunk.py
│   │   │       ├── semantic_chunk.py                 ← engine/chunks/strategies/semantic_chunk.py（改造：embed_fn 参数注入）
│   │   │       └── no_chunk.py                       ← engine/chunks/strategies/no_chunk.py
│   │   ├── collection/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                               ← services/pipeline/engine/collection/base.py
│   │   │   ├── factory.py                            ← services/pipeline/engine/collection/factory.py
│   │   │   └── strategies/
│   │   │       ├── __init__.py
│   │   │       ├── milvus_standalone.py              ← engine/collection/strategies/milvus_standalone.py
│   │   │       ├── chroma.py                         ← engine/collection/strategies/chroma.py
│   │   │       └── dashvector.py                     ← engine/collection/strategies/dashvector.py
│   │   └── vector_store/
│   │       ├── __init__.py
│   │       ├── base.py                               ← services/pipeline/engine/vector_store/base.py
│   │       ├── factory.py                            ← services/pipeline/engine/vector_store/factory.py
│   │       └── strategies/
│   │           ├── __init__.py
│   │           ├── milvus_standalone.py              ← engine/vector_store/strategies/milvus_standalone.py
│   │           ├── chroma.py                         ← engine/vector_store/strategies/chroma.py
│   │           └── dashvector.py                     ← engine/vector_store/strategies/dashvector.py
│   ├── search/
│   │   ├── __init__.py
│   │   └── search_service.py                         ← services/pipeline/similarity_search_service.py（重大改造）
│   ├── ingest/
│   │   ├── __init__.py
│   │   └── ingest_service.py                         ← 新增（FSM 编排）
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── collection_metadata_utils.py              ← utils/collection_metadata_utils.py
│   │   ├── file_utils.py                             ← utils/file_utils.py
│   │   └── vector_db_env.py                          ← utils/vector_db_env.py
│   └── controller/                                   ← 镜像 lite_original controller/ 目录层次
│       ├── __init__.py
│       ├── configuration/
│       │   ├── __init__.py
│       │   ├── document_loader_api.py                ← controller/configuration/document_loaders_api.py
│       │   ├── chunk_strategy_api.py                 ← controller/configuration/chunk_strategy_api.py
│       │   └── vector_database_api.py                ← controller/configuration/vector_database_api.py
│       ├── pipeline/
│       │   ├── __init__.py
│       │   ├── load_document_api.py                  ← controller/pipeline/load_document_api.py
│       │   ├── chunk_document_api.py                 ← controller/pipeline/chunk_document_api.py
│       │   ├── embedding_document_api.py             ← controller/pipeline/embedding_document_api.py
│       │   ├── collection_func_api.py                ← controller/pipeline/collection_func_api.py
│       │   ├── vector_store_api.py                   ← controller/pipeline/vector_store_api.py
│       │   └── similarity_search_api.py              ← controller/pipeline/similarity_search_api.py
│       └── resource/
│           ├── __init__.py
│           ├── loaded_document_api.py                ← controller/resource/loaded_document_api.py
│           ├── chunked_document_api.py               ← controller/resource/chunked_document_api.py
│           ├── embedded_document_api.py              ← controller/resource/embedded_document_api.py
│           ├── collection_manage_api.py              ← controller/resource/collection_manage_api.py
│           └── vector_data_manage_api.py             ← controller/resource/vector_data_manage_api.py
├── router.py                                         ← 聚合 controller/ 所有路由，挂载到 app
├── tests/
│   ├── conftest.py
│   ├── test_loaders.py
│   ├── test_chunks.py
│   ├── test_search.py
│   └── test_ingest.py
└── pyproject.toml
```

### 3.4 `lite_graph_rag_app/` 详细结构

每个文件后标注对应的 `lite_original/api/src/` 源路径。

```
lite_graph_rag_app/
├── src/lite_graph_rag_app/
│   ├── __init__.py                                       ← 公开 API（见第 6 节）
│   ├── models/
│   │   ├── __init__.py
│   │   ├── chat_session.py                               ← models/chat_session.py（+schema="rag"）
│   │   ├── message.py                                    ← models/message.py（+schema="rag"）
│   │   ├── message_retrieval_detail.py                   ← models/message_retrieval_detail.py（+schema="rag"）
│   │   ├── qa_config_defaults.py                         ← models/qa_config_defaults.py（+schema="rag"）
│   │   ├── prompt_template.py                            ← models/prompt_template.py（+schema="rag"）
│   │   ├── knowledge_base.py                             ← 新增，schema="rag"
│   │   ├── pipeline_chunk.py                             ← Phase E 预留，schema="rag"
│   │   ├── graph_node.py                                 ← Phase E 预留，schema="rag"
│   │   └── graph_edge.py                                 ← Phase E 预留，schema="rag"
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── chat/                                         ← 对应 lite_original schemas/chat/
│   │   │   ├── __init__.py
│   │   │   ├── dto/
│   │   │   │   ├── __init__.py
│   │   │   │   └── document_qa_dto.py                    ← schemas/chat/dto/document_qa_dto.py
│   │   │   ├── req/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── chat_session_req.py                   ← schemas/chat/req/chat_session_req.py
│   │   │   │   ├── message_req.py                        ← schemas/chat/req/message_req.py
│   │   │   │   └── document_qa_req.py                    ← schemas/chat/req/document_qa_req.py
│   │   │   └── resp/
│   │   │       ├── __init__.py
│   │   │       ├── chat_session_resp.py                  ← schemas/chat/resp/chat_session_resp.py
│   │   │       ├── message_resp.py                       ← schemas/chat/resp/message_resp.py
│   │   │       └── document_qa_resp.py                   ← schemas/chat/resp/document_qa_resp.py
│   │   └── configuration/                                ← 对应 lite_original schemas/configuration/（RAG 部分）
│   │       ├── __init__.py
│   │       ├── dto/
│   │       │   ├── __init__.py
│   │       │   ├── qa_config_sections_dto.py             ← schemas/configuration/dto/qa_config_sections_dto.py
│   │       │   └── prompt_template_dto.py                ← schemas/configuration/dto/prompt_template_dto.py
│   │       ├── req/
│   │       │   ├── __init__.py
│   │       │   ├── qa_config_defaults_req.py             ← schemas/configuration/req/qa_config_defaults_req.py
│   │       │   └── prompt_template_req.py                ← schemas/configuration/req/prompt_template_req.py
│   │       └── resp/
│   │           ├── __init__.py
│   │           ├── qa_config_defaults_resp.py            ← schemas/configuration/resp/qa_config_defaults_resp.py
│   │           └── prompt_template_resp.py               ← schemas/configuration/resp/prompt_template_resp.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── base_service.py                               ← services/common/base_service.py（复制）
│   │   ├── chat_service.py                               ← services/chat/chat_session_service.py
│   │   ├── qa_service.py                                 ← services/chat/chat_qa_service.py（重大改造）
│   │   └── chat_task_manager.py                          ← services/chat/chat_task_manager.py（Redis 任务生命周期）
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── state.py                                      ← services/graph/state.py（RAGState TypedDict）
│   │   ├── nodes.py                                      ← services/graph/nodes.py（**重大改造**：LLM 调用→LLMFactory）
│   │   ├── graph.py                                      ← services/graph/graph.py（build_rag_graph()）
│   │   └── router.py                                     ← services/graph/router.py（意图路由）
│   ├── memory/
│   │   ├── __init__.py
│   │   ├── builder.py                                    ← services/chat/memory/builder.py（embed_fn→EmbeddingFactory）
│   │   ├── formatter.py                                  ← services/chat/memory/formatter.py
│   │   └── summary.py                                    ← services/chat/memory/summary.py（LLM→LLMFactory）
│   ├── config/
│   │   ├── __init__.py
│   │   ├── qa_config_resolver.py                         ← services/configuration/qa_config_resolver.py
│   │   ├── qa_config_defaults_service.py                 ← services/configuration/qa_config_defaults_service.py
│   │   ├── prompt_template_service.py                    ← services/configuration/prompt_template_manage_service.py
│   │   └── _migrate.py                                   ← schemas/configuration/dto/_migrate.py（QA 配置版本迁移工具）
│   ├── retrieval/
│   │   ├── __init__.py
│   │   └── retrieval_service.py                          ← 新增（编排：embed→search→rerank，见第 8 节 Phase D）
│   ├── knowledge_base/
│   │   ├── __init__.py
│   │   └── kb_service.py                                 ← 新增（KnowledgeBase CRUD，封装多 Collection）
│   └── controller/
│       ├── __init__.py
│       ├── chat/                                         ← 对应 lite_original controller/chat/
│       │   ├── __init__.py
│       │   ├── chat_api.py                               ← controller/chat/chat_api.py
│       │   └── document_qa_api.py                        ← controller/chat/document_qa_api.py（SSE 流式）
│       └── configuration/                                ← 对应 lite_original controller/configuration/（RAG 部分）
│           ├── __init__.py
│           ├── qa_config_defaults_api.py                 ← controller/configuration/qa_config_defaults_api.py
│           ├── prompt_template_manage_api.py             ← controller/configuration/prompt_template_manage_api.py
│           └── rag_graph_api.py                          ← controller/configuration/rag_graph_api.py（LangGraph 可视化）
├── router.py                                             ← 聚合 controller/ 所有路由，挂载到 app
├── tests/
│   ├── conftest.py
│   ├── test_graph.py
│   ├── test_memory_builder.py
│   ├── test_retrieval_service.py
│   └── test_config_resolver.py
└── pyproject.toml
```

### 3.5 `app/` 主入口结构

```
app/
├── src/app/
│   ├── main.py                 ← FastAPI app，mount 所有 Router（当前已建 Phase 0 骨架）
│   └── core/
│       ├── config.py           ← Pydantic Settings（DATABASE_URL、JWT_SECRET_KEY 等）
│       ├── database.py         ← AsyncEngine、get_session()（search_path 配置）
│       ├── auth_middleware.py  ← JWT 中间件
│       ├── security.py         ← JWT encode/decode
│       ├── cache.py            ← Redis 连接
│       ├── logging.py          ← 标准 logging + request_id ContextVar
│       ├── api_logger/         ← 请求级 API 日志（搬迁自 lite_original core/api_logger/）
│       │   ├── api_logger.py
│       │   └── api_logger_config.py
│       ├── init_data.py        ← 启动初始化（默认账号、PostgreSQL schema 创建）【新建】
│       ├── runtime_paths.py    ← OS 相关运行时目录解析
│       ├── base_service.py     ← BaseService + SoftDeleteMixin
│       └── auth_service.py     ← 用户认证服务
├── tests/
│   └── test_integration.py    ← 端到端集成测试
└── pyproject.toml
```

---

## 4. uv Workspace 配置

```toml
# pyproject.toml（根目录）—— 当前已存在，内容正确
[tool.uv.workspace]
members = ["app", "lite_model_layer", "lite_knowledge_layer", "lite_graph_rag_app"]
```

> **注意：** 各包的 `pyproject.toml` 当前 `dependencies = []`（Phase 0 脚手架状态），各依赖列表应在对应 Phase 开始时填入。

```toml
# app/pyproject.toml（目标状态）
[project]
name = "app"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "lite-model-layer",
    "lite-knowledge-layer",
    "lite-graph-rag-app",
    "fastapi>=0.110",
    "uvicorn[standard]>=0.29",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "pydantic-settings>=2.0",
    "python-jose[cryptography]>=3.3",
    "passlib[bcrypt]>=1.7",
    "redis>=5.0",
    "loguru>=0.7",
]

[tool.uv.sources]
lite-model-layer = { workspace = true }
lite-knowledge-layer   = { workspace = true }
lite-graph-rag-app  = { workspace = true }
```

```toml
# lite_model_layer/pyproject.toml（目标状态）
[project]
name = "lite-model-layer"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "langchain-openai>=0.2",
    "langchain-core>=0.3",
    "tiktoken>=0.7",
    "sentence-transformers>=3.0",
    "numpy<2.0",
    "fastapi>=0.110",
]

[project.optional-dependencies]
torch = ["torch>=2.6.0"]
dev   = ["pytest>=8.0", "pytest-asyncio>=0.23", "ruff>=0.4", "black>=24.0"]
```

```toml
# lite_knowledge_layer/pyproject.toml（目标状态）
[project]
name = "lite-knowledge-layer"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "lite-model-layer",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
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
    "fastapi>=0.110",
]

[project.optional-dependencies]
torch = ["torch>=2.6.0"]
dev   = ["pytest>=8.0", "pytest-asyncio>=0.23", "ruff>=0.4", "black>=24.0"]

[tool.uv.sources]
lite-model-layer = { workspace = true }
```

```toml
# lite_graph_rag_app/pyproject.toml（目标状态）
[project]
name = "lite-graph-rag-app"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
    "lite-model-layer",
    "lite-knowledge-layer",
    "sqlmodel>=0.0.16",
    "asyncpg>=0.29",
    "pydantic>=2.0",
    "langgraph>=0.4",
    "langchain-openai>=0.2",
    "langchain-core>=0.3",
    "tiktoken>=0.7",
    "numpy<2.0",
    "redis>=5.0",
    "fastapi>=0.110",
]

[project.optional-dependencies]
dev  = ["pytest>=8.0", "pytest-asyncio>=0.23", "ruff>=0.4", "black>=24.0"]

[tool.uv.sources]
lite-model-layer = { workspace = true }
lite-knowledge-layer   = { workspace = true }
```

---

## 5. 数据库设计

### 5.1 策略：单实例 + PostgreSQL Schema 隔离

```
PostgreSQL 单实例
├── schema: studio    ← lite_model_layer 拥有的表
├── schema: hub       ← lite_knowledge_layer 拥有的表
├── schema: rag       ← lite_graph_rag_app 拥有的表
└── schema: public    ← 共享表（users）
```

### 5.2 表归属清单

#### `studio` schema（lite_model_layer）

| 表名 | 来源 | 说明 |
|---|---|---|
| `llm_config` | 搬迁 | LLM 供应商/模型配置（含 `api_key_env`、`default_parameters`、`provider_extra`）|
| `embedding_models` | 搬迁 | Embedding 模型配置 |
| `rerank_config` | 搬迁 | Rerank 模型配置 |

#### `hub` schema（lite_knowledge_layer）

| 表名 | 来源 | 说明 |
|---|---|---|
| `document_loaders` | 搬迁 | Loader 策略注册 |
| `chunking_strategies` | 搬迁 | Chunking 策略配置 |
| `vector_database` | 搬迁 | 向量库连接配置 |
| `collection_metadata` | 搬迁 | Collection 元数据 |
| `datahub_documents` | **新增** | 解析后文档（`collection_id`、`loader_id`、`status`、`raw_meta jsonb`）|
| `datahub_chunks` | **新增** | 切块结果（`document_id`、`ordinal`、`text`、`metadata jsonb`、`vector_id`）|
| `ingestion_jobs` | **新增** | 摄入 Job 进度（`phase enum`、`progress`、`error`）|

#### `rag` schema（lite_graph_rag_app）

| 表名 | 来源 | 说明 |
|---|---|---|
| `chat_sessions` | 搬迁 | 多轮会话 |
| `messages` | 搬迁 | 消息（含 `thought_content`、`statistics_data`）|
| `message_retrieval_details` | 搬迁 | 检索引用详情 |
| `qa_config_defaults` | 搬迁 | QA 默认参数 |
| `prompt_templates` | 搬迁 | RAG 专属 Prompt |
| `knowledge_bases` | **新增（Phase D）** | `name`、`owner_id`、`collection_ids jsonb`、`settings jsonb` |
| `pipeline_chunks` | **预留（Phase E）** | Parent-Child / RAPTOR 层级块 |
| `graph_nodes` | **预留（Phase E）** | 知识图谱节点 |
| `graph_edges` | **预留（Phase E）** | 知识图谱边 |

#### `public` schema（共享）

| 表名 | 来源 | 说明 |
|---|---|---|
| `users` | 搬迁 | 用户账号（所有包共用）|

### 5.3 数据库连接配置

```python
# app/core/database.py
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.LOG_LEVEL == "DEBUG",
    connect_args={"server_settings": {"search_path": "studio,hub,rag,public"}},
)
```

各包 SQLModel 模型声明对应 schema：

```python
# lite_model_layer/src/lite_model_layer/models/llm_config.py
class LLMConfig(SQLModel, table=True):
    __tablename__ = "llm_config"
    __table_args__ = {"schema": "studio"}

# lite_knowledge_layer/src/lite_knowledge_layer/models/collection_metadata.py
class CollectionMetadata(SQLModel, table=True):
    __tablename__ = "collection_metadata"
    __table_args__ = {"schema": "hub"}

# lite_graph_rag_app/src/lite_graph_rag_app/models/chat_session.py
class ChatSession(SQLModel, table=True):
    __tablename__ = "chat_sessions"
    __table_args__ = {"schema": "rag"}
```

---

## 6. 基础设施包公共接口（`__init__.py`）

### 6.1 `lite_model_layer/__init__.py`

```python
from lite_model_layer.providers.llm.factory import LLMFactory
from lite_model_layer.providers.embedding.factory import EmbeddingFactory
from lite_model_layer.providers.rerank.factory import RerankFactory
from lite_model_layer.providers.llm.runnable import LLMRunnable
from lite_model_layer.providers.llm.chat_model import ChatOpenAIExtended

from lite_model_layer.models.llm_config import LLMConfig
from lite_model_layer.models.embedding_model import EmbeddingModel
from lite_model_layer.models.rerank_config import RerankConfig

__all__ = [
    "LLMFactory", "EmbeddingFactory", "RerankFactory",
    "LLMRunnable", "ChatOpenAIExtended",
    "LLMConfig", "EmbeddingModel", "RerankConfig",
]
```

### 6.2 `lite_knowledge_layer/__init__.py`

```python
from lite_knowledge_layer.search.search_service import SearchService
from lite_knowledge_layer.ingest.ingest_service import IngestService

from lite_knowledge_layer.engine.loaders.factory import LoaderFactory
from lite_knowledge_layer.engine.chunks.factory import ChunkFactory
from lite_knowledge_layer.engine.vector_store.factory import VectorStoreFactory
from lite_knowledge_layer.engine.vector_store.base import VectorSearchResult

from lite_knowledge_layer.models.collection_metadata import CollectionMetadata
from lite_knowledge_layer.models.vector_database import VectorDatabase

__all__ = [
    "SearchService", "IngestService",
    "LoaderFactory", "ChunkFactory", "VectorStoreFactory", "VectorSearchResult",
    "CollectionMetadata", "VectorDatabase",
]
```

---

## 7. 主应用组装（`app/main.py`）

```python
from fastapi import FastAPI
from app.core.config import settings
from app.core.database import init_db
from app.core.logging import setup_logging
from app.core.auth_middleware import AuthMiddleware

# 各包 Router（各 Phase 完成后逐步取消注释）
from lite_model_layer.router import router as studio_router   # Phase B 完成后
from lite_knowledge_layer.router import router as hub_router         # Phase C 完成后
from lite_graph_rag_app.router import router as rag_router        # Phase D 完成后
from app.core.auth_service import auth_router

def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(title="RAG Workbench", default_response_class=CustomJSONResponse)
    app.add_middleware(AuthMiddleware)

    app.include_router(auth_router,   prefix="/api/v1/auth", tags=["auth"])
    app.include_router(studio_router, prefix="/api/v1",      tags=["llm-studio"])
    app.include_router(hub_router,    prefix="/api/v1",      tags=["data-hub"])
    app.include_router(rag_router,    prefix="/api/v1",      tags=["graph-rag"])

    @app.on_event("startup")
    async def startup():
        await init_db()

    return app

app = create_app()
```

> **当前状态（Phase 0）：** `app/src/app/main.py` 已存在，仅暴露 `/api/health` 端点，Router 挂载均已注释。各 Phase 完成后取消对应注释。

---

## 8. 迁移阶段规划

### Phase 0 — 脚手架搭建（✅ 已完成，2026-05-25）

**目标：** 建立 uv workspace 骨架。

**已完成内容：**
- uv workspace 根配置（`pyproject.toml` members 已配置）
- 四个包的目录 + `pyproject.toml`（各自 `dependencies = []`，Phase 执行时填入）
- `app/src/app/__init__.py` + `app/src/app/main.py`（Phase 0 骨架，仅 `/api/health`）
- 各包 `src/` 下的空 `__init__.py`
- `app/web/` 前端迁移已完成

**待清理（可与 Phase A 合并处理）：**
```bash
# 删除根目录旧部署残留
rm -rf /api /web
# 删除误建的 lite_model_layer/package.json
rm lite_model_layer/package.json
```

**验收：** `uv run python -c "import lite_model_layer, lite_knowledge_layer, lite_graph_rag_app; print('OK')"` 无报错。

---

### Phase A — `app/core/` 共享基础设施迁移

**目标：** 将 `lite_original` 的核心基础设施搬到 `app/core/`，作为所有包的共享依赖。

#### 文件迁移清单

| 源文件（`lite_original/api/src/`）| 目标（`app/src/app/`）| 改动说明 |
|---|---|---|
| `core/config.py` | `core/config.py` | 无改动 |
| `core/database.py` | `core/database.py` | 添加 `search_path=studio,hub,rag,public` |
| `core/auth_middleware.py` | `core/auth_middleware.py` | 无改动 |
| `core/security.py` | `core/security.py` | 无改动 |
| `core/cache.py` | `core/cache.py` | 无改动 |
| `core/logging.py` | `core/logging.py` | 无改动 |
| `core/runtime_paths.py` | `core/runtime_paths.py` | 无改动 |
| `core/api_logger/api_logger.py` | `core/api_logger/api_logger.py` | 替换 `from src.` 导入 |
| `core/api_logger/api_logger_config.py` | `core/api_logger/api_logger_config.py` | 同上 |
| `services/common/base_service.py` | `core/base_service.py` | 无改动（`BaseService` + `SoftDeleteMixin`）|
| `services/auth/auth_service.py` | `core/auth_service.py` | 无改动 |
| `models/user.py` | `models/user.py` | `__table_args__ = {"schema": "public"}` |
| `schemas/auth/req/auth_req.py` | `schemas/auth/req/auth_req.py` | 无改动 |
| `schemas/auth/resp/auth_resp.py` | `schemas/auth/resp/auth_resp.py` | 无改动 |
| `schemas/common/` | `schemas/common/` | 无改动 |
| `controller/auth/auth_api.py` | `router/auth_api.py` | 无改动 |
| —（新建）| `core/init_data.py` | 启动初始化（默认账号创建、PostgreSQL schema 创建）；`lite_original` 无对应文件（由 `main.py` lifespan 处理），需按需新建 |
| `main.py` | `main.py` | 重写为组装版（参见第 7 节），替换当前 Phase 0 骨架 |

#### 关键改动：`database.py`

```python
# app/src/app/core/database.py
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.LOG_LEVEL == "DEBUG",
    connect_args={"server_settings": {"search_path": "studio,hub,rag,public"}},
)
```

**验收：** `app` 单独启动可响应 `/api/v1/auth/login` 和 `/api/health`。

**状态：✅ 已完成（2026-05-26）**

---

### Phase B — `lite_model_layer` 迁移（✅ 已完成，2026-05-26）

**目标：** LLM / Embedding / Rerank 策略工厂和配置管理从 `lite_original` 迁移到独立包，对外暴露 `LLMFactory`、`EmbeddingFactory`、`RerankFactory`。

#### 文件迁移清单

| 源文件（`lite_original/api/src/`）| 目标（`lite_model_layer/src/lite_model_layer/`）| 改动说明 |
|---|---|---|
| `services/pipeline/engine/llm/chat_model.py` | `providers/llm/chat_model.py` | 替换 `from src.` 导入 |
| `services/pipeline/engine/llm/factory.py` | `providers/llm/factory.py` | 同上 |
| `services/pipeline/engine/llm/runnable.py` | `providers/llm/runnable.py` | 同上 |
| `services/pipeline/engine/llm/types.py` | `providers/llm/types.py` | 同上 |
| `services/pipeline/engine/embedding/base.py` | `providers/embedding/base.py` | 替换导入 |
| `services/pipeline/engine/embedding/factory.py` | `providers/embedding/factory.py` | 同上 |
| `services/pipeline/engine/embedding/strategies/*.py` | `providers/embedding/strategies/` | 同上 |
| `services/pipeline/engine/rerank/base.py` | `providers/rerank/base.py` | 替换导入 |
| `services/pipeline/engine/rerank/factory.py` | `providers/rerank/factory.py` | 同上 |
| `services/pipeline/engine/rerank/strategies/*.py` | `providers/rerank/strategies/` | 同上 |
| `models/llm_config.py` | `models/llm_config.py` | 添加 `__table_args__ = {"schema": "studio"}` |
| `models/embedding_model.py` | `models/embedding_model.py` | 同上 |
| `models/rerank_config.py` | `models/rerank_config.py` | 同上 |
| `schemas/configuration/dto/llm_config_dto.py` | `schemas/dto/llm_config_dto.py` | 替换 `from src.` 导入 |
| `schemas/configuration/req/llm_config_req.py` | `schemas/req/llm_config_req.py` | 同上 |
| `schemas/configuration/resp/llm_config_resp.py` | `schemas/resp/llm_config_resp.py` | 同上 |
| `schemas/resource/dto/embedding_model_dto.py` | `schemas/dto/embedding_model_dto.py` | 替换导入 |
| `schemas/resource/req/embedding_model_req.py` | `schemas/req/embedding_model_req.py` | 同上 |
| `schemas/resource/resp/embedding_model_resp.py` | `schemas/resp/embedding_model_resp.py` | 同上 |
| `schemas/resource/dto/rerank_config_dto.py` | `schemas/dto/rerank_config_dto.py` | 替换导入 |
| `schemas/resource/req/rerank_config_req.py` | `schemas/req/rerank_config_req.py` | 同上 |
| `schemas/resource/resp/rerank_config_resp.py` | `schemas/resp/rerank_config_resp.py` | 同上 |
| `services/common/base_service.py` | `services/base_service.py` | 复制（各包自带，不依赖 `app`）|
| `services/configuration/llm_config_service.py` | `services/llm_config_service.py` | 替换导入 |
| `services/configuration/embedding_model_service.py` | `services/embedding_model_service.py` | 同上 |
| `services/configuration/rerank_config_service.py` | `services/rerank_config_service.py` | 同上 |
| `utils/tokenizer_utils.py` | `utils/tokenizer_utils.py` | 替换 `from src.core.` 导入 |
| `utils/parameter_utils.py` | `utils/parameter_utils.py` | 同上 |
| `controller/configuration/llm_config_api.py` | `controller/llm_config_api.py` | 替换导入 |
| `controller/configuration/embedding_model_api.py` | `controller/embedding_model_api.py` | 同上 |
| `controller/configuration/rerank_config_api.py` | `controller/rerank_config_api.py` | 同上 |

#### import 替换规则（完整映射）

迁移进 `lite_model_layer` 的所有文件，统一执行以下替换：

| 替换前（`from src.`…）| 替换后 |
|---|---|
| `src.services.pipeline.engine.llm.chat_model` | `lite_model_layer.providers.llm.chat_model` |
| `src.services.pipeline.engine.llm.factory` | `lite_model_layer.providers.llm.factory` |
| `src.services.pipeline.engine.llm.runnable` | `lite_model_layer.providers.llm.runnable` |
| `src.services.pipeline.engine.llm.types` | `lite_model_layer.providers.llm.types` |
| `src.services.pipeline.engine.embedding.base` | `lite_model_layer.providers.embedding.base` |
| `src.services.pipeline.engine.embedding.factory` | `lite_model_layer.providers.embedding.factory` |
| `src.services.pipeline.engine.embedding.strategies.` | `lite_model_layer.providers.embedding.strategies.` |
| `src.services.pipeline.engine.rerank.base` | `lite_model_layer.providers.rerank.base` |
| `src.services.pipeline.engine.rerank.factory` | `lite_model_layer.providers.rerank.factory` |
| `src.services.pipeline.engine.rerank.strategies.` | `lite_model_layer.providers.rerank.strategies.` |
| `src.models.llm_config` | `lite_model_layer.models.llm_config` |
| `src.models.embedding_model` | `lite_model_layer.models.embedding_model` |
| `src.models.rerank_config` | `lite_model_layer.models.rerank_config` |
| `src.schemas.configuration.dto.llm_config_dto` | `lite_model_layer.schemas.dto.llm_config_dto` |
| `src.schemas.configuration.req.llm_config_req` | `lite_model_layer.schemas.req.llm_config_req` |
| `src.schemas.configuration.resp.llm_config_resp` | `lite_model_layer.schemas.resp.llm_config_resp` |
| `src.schemas.resource.dto.embedding_model_dto` | `lite_model_layer.schemas.dto.embedding_model_dto` |
| `src.schemas.resource.req.embedding_model_req` | `lite_model_layer.schemas.req.embedding_model_req` |
| `src.schemas.resource.resp.embedding_model_resp` | `lite_model_layer.schemas.resp.embedding_model_resp` |
| `src.schemas.resource.dto.rerank_config_dto` | `lite_model_layer.schemas.dto.rerank_config_dto` |
| `src.schemas.resource.req.rerank_config_req` | `lite_model_layer.schemas.req.rerank_config_req` |
| `src.schemas.resource.resp.rerank_config_resp` | `lite_model_layer.schemas.resp.rerank_config_resp` |
| `src.services.configuration.llm_config_service` | `lite_model_layer.services.llm_config_service` |
| `src.services.configuration.embedding_model_service` | `lite_model_layer.services.embedding_model_service` |
| `src.services.configuration.rerank_config_service` | `lite_model_layer.services.rerank_config_service` |
| `src.services.common.base_service` | `lite_model_layer.services.base_service` |
| `src.utils.tokenizer_utils` | `lite_model_layer.utils.tokenizer_utils` |
| `src.utils.parameter_utils` | `lite_model_layer.utils.parameter_utils` |
| `src.core.runtime_paths` | `app.core.runtime_paths`（embedding strategies 中 HuggingFace 模型路径）|
| `from src.core.logging import` … `logger = …` | `import logging` + `logger = logging.getLogger(__name__)` |
| `from src.core.database import get_session` | 不在 lite_model_layer 内直接使用；session 由上层通过 DI 注入 |

#### 关键改造：`providers/llm/factory.py`

`LLMFactory.create()` 接受配置对象（不依赖 DB）：

```python
class LLMFactory:
    _cache: Dict[str, LLMRunnable] = {}

    @classmethod
    def create(cls, config: "LLMConfig | dict") -> LLMRunnable:
        if isinstance(config, dict):
            cache_key = json.dumps(config, sort_keys=True)
        else:
            cache_key = f"{config.id}:{config.updated_at}"

        if cache_key not in cls._cache:
            cls._cache[cache_key] = cls._build(config)
        return cls._cache[cache_key]
```

**验收：**

```bash
cd lite_model_layer && uv sync --extra dev
uv run pytest tests/ -q  # ✅ 全绿

uv run python -c "
from lite_model_layer import LLMFactory, EmbeddingFactory, RerankFactory
print('OK')
"
```

**实际完成状态（2026-05-26）：**
- ✅ 全部 55 个 `.py` 文件语法检查通过
- ✅ `from lite_model_layer import LLMFactory, EmbeddingFactory, RerankFactory, LLMConfig, EmbeddingModel, RerankConfig` 无报错
- ✅ `app.main.create_app()` 启动挂载 28 条路由（包含 Phase B studio 路由）
- ⚠️ `sentence-transformers` 移至 optional `torch` extra（HuggingFace embedding 本地模型可选，避免 macOS Intel 平台 torch wheel 缺失问题）
- ⚠️ rerank 类型 `RerankResult`/`RerankResponse` 在 `providers/rerank/types.py` 中重新定义（原来在 `schemas/pipeline/dto/rerank_dto.py`，Phase C 时 lite_knowledge_layer 会再次迁移该 DTO）

---

### Phase C — `lite_knowledge_layer` 迁移（✅ 已完成，2026-05-26）

**目标：** 文档处理全链路（Loader / Chunker / VectorStore / Search）及资源管理层迁移到独立包，对外暴露 `SearchService`、`IngestService`、各工厂。

**前置条件：** Phase B 完成（`lite_model_layer` 可用，因为 `semantic_chunk` 和 `SearchService` 需要 `EmbeddingFactory`）。

#### 文件迁移清单

| 源文件（`lite_original/api/src/`）| 目标（`lite_knowledge_layer/src/lite_knowledge_layer/`）| 改动说明 |
|---|---|---|
| `services/pipeline/engine/loaders/base.py` | `engine/loaders/base.py` | 替换 `from src.` 导入 |
| `services/pipeline/engine/loaders/factory.py` | `engine/loaders/factory.py` | 同上 |
| `services/pipeline/engine/loaders/strategies/langchain/*.py` | `engine/loaders/strategies/langchain/` | 同上 |
| `services/pipeline/engine/loaders/strategies/others/pymupdf4llm_loader.py` | `engine/loaders/strategies/others/` | 同上 |
| `services/pipeline/engine/chunks/base.py` | `engine/chunks/base.py` | 替换导入 |
| `services/pipeline/engine/chunks/factory.py` | `engine/chunks/factory.py` | 同上 |
| `services/pipeline/engine/chunks/strategies/*.py` | `engine/chunks/strategies/` | `semantic_chunk` 的 `embed_fn` 改为参数注入（见下）|
| `services/pipeline/engine/collection/base.py` | `engine/collection/base.py` | 替换导入 |
| `services/pipeline/engine/collection/factory.py` | `engine/collection/factory.py` | 同上 |
| `services/pipeline/engine/collection/strategies/*.py` | `engine/collection/strategies/` | 同上 |
| `services/pipeline/engine/vector_store/base.py` | `engine/vector_store/base.py` | 保留 `VectorSearchResult` dataclass |
| `services/pipeline/engine/vector_store/factory.py` | `engine/vector_store/factory.py` | 替换导入 |
| `services/pipeline/engine/vector_store/strategies/*.py` | `engine/vector_store/strategies/` | 同上 |
| `services/pipeline/similarity_search_service.py` | `search/search_service.py` | **重大改造**（见下）|
| `services/pipeline/load_document_service.py` | `services/load_document_service.py` | 替换导入；去除文件系统持久化（改为 DB 持久化）|
| `services/pipeline/embedding_document_service.py` | `services/embedding_document_service.py` | 替换导入；embed_fn 改为参数注入 |
| `services/pipeline/vector_store_service.py` | `services/vector_store_service.py` | 替换导入 |
| `services/resource/collection_metadata_service.py` | `services/collection_metadata_service.py` | 替换导入 |
| `services/resource/loaded_document_service.py` | `services/loaded_document_service.py` | 替换导入 |
| `services/resource/chunked_document_service.py` | `services/chunked_document_service.py` | 替换导入 |
| `services/resource/embedded_document_service.py` | `services/embedded_document_service.py` | 替换导入 |
| `services/resource/vector_data_manage_service.py` | `services/vector_data_manage_service.py` | 替换导入 |
| `models/document_loader.py` | `models/document_loader.py` | 添加 `schema="hub"` |
| `models/chunking_strategy.py` | `models/chunking_strategy.py` | 同上 |
| `models/vector_database.py` | `models/vector_database.py` | 同上 |
| `models/collection_metadata.py` | `models/collection_metadata.py` | 同上 |
| `schemas/pipeline/dto/loaded_document_dto.py` | `schemas/pipeline/dto/loaded_document_dto.py` | 替换 `from src.` 导入 |
| `schemas/pipeline/dto/chunked_document_dto.py` | `schemas/pipeline/dto/chunked_document_dto.py` | 同上 |
| `schemas/pipeline/dto/embedded_document_dto.py` | `schemas/pipeline/dto/embedded_document_dto.py` | 同上 |
| `schemas/pipeline/dto/document_structure_dto.py` | `schemas/pipeline/dto/document_structure_dto.py` | 同上 |
| `schemas/pipeline/dto/loader_config_dto.py` | `schemas/pipeline/dto/loader_config_dto.py` | 同上 |
| `schemas/pipeline/dto/rerank_dto.py` | `schemas/pipeline/dto/rerank_dto.py` | 同上 |
| `schemas/pipeline/req/similarity_search_req.py` | `schemas/pipeline/req/similarity_search_req.py` | 同上 |
| `schemas/pipeline/resp/loaded_document_resp.py` | `schemas/pipeline/resp/loaded_document_resp.py` | 同上 |
| `schemas/pipeline/resp/chunked_document_resp.py` | `schemas/pipeline/resp/chunked_document_resp.py` | 同上 |
| `schemas/pipeline/resp/embedded_document_resp.py` | `schemas/pipeline/resp/embedded_document_resp.py` | 同上 |
| `schemas/pipeline/resp/similarity_search_resp.py` | `schemas/pipeline/resp/similarity_search_resp.py` | 同上 |
| `schemas/resource/dto/document_loader_dto.py` | `schemas/configuration/dto/document_loader_dto.py` | 同上 |
| `schemas/resource/dto/chunking_strategy_dto.py` | `schemas/configuration/dto/chunking_strategy_dto.py` | 同上 |
| `schemas/resource/dto/vector_database_dto.py` | `schemas/configuration/dto/vector_database_dto.py` | 同上 |
| `schemas/resource/req/document_loader_req.py` | `schemas/configuration/req/document_loader_req.py` | 同上 |
| `schemas/resource/req/chunking_strategy_req.py` | `schemas/configuration/req/chunking_strategy_req.py` | 同上 |
| `schemas/resource/req/vector_database_req.py` | `schemas/configuration/req/vector_database_req.py` | 同上 |
| `schemas/resource/req/collection_req.py` | `schemas/configuration/req/collection_req.py` | 同上 |
| `schemas/resource/req/vector_data_req.py` | `schemas/resource/req/vector_data_req.py` | 同上 |
| `schemas/resource/resp/document_loader_resp.py` | `schemas/configuration/resp/document_loader_resp.py` | 同上 |
| `schemas/resource/resp/chunking_strategy_resp.py` | `schemas/configuration/resp/chunking_strategy_resp.py` | 同上 |
| `schemas/resource/resp/vector_database_resp.py` | `schemas/configuration/resp/vector_database_resp.py` | 同上 |
| `schemas/resource/resp/collection_resp.py` | `schemas/configuration/resp/collection_resp.py` | 同上 |
| `schemas/resource/resp/vector_data_resp.py` | `schemas/resource/resp/vector_data_resp.py` | 同上 |
| `services/common/base_service.py` | `services/base_service.py` | 复制（各包自带，不依赖 `app`）|
| `services/configuration/document_loaders_service.py` | `services/document_loader_service.py` | 替换导入 |
| `services/configuration/chunk_strategy_service.py` | `services/chunking_strategy_service.py` | 同上 |
| `services/configuration/vector_database_service.py` | `services/vector_database_service.py` | 同上 |
| `services/resource/collection_manage_service.py` | `services/collection_service.py` | 同上 |
| `utils/collection_metadata_utils.py` | `utils/collection_metadata_utils.py` | 替换导入 |
| `utils/file_utils.py` | `utils/file_utils.py` | 替换导入 |
| `utils/vector_db_env.py` | `utils/vector_db_env.py` | 替换导入 |
| `controller/configuration/document_loaders_api.py` | `controller/configuration/document_loader_api.py` | 替换导入 |
| `controller/configuration/chunk_strategy_api.py` | `controller/configuration/chunk_strategy_api.py` | 替换导入 |
| `controller/configuration/vector_database_api.py` | `controller/configuration/vector_database_api.py` | 替换导入 |
| `controller/pipeline/load_document_api.py` | `controller/pipeline/load_document_api.py` | 替换导入 |
| `controller/pipeline/chunk_document_api.py` | `controller/pipeline/chunk_document_api.py` | 替换导入 |
| `controller/pipeline/embedding_document_api.py` | `controller/pipeline/embedding_document_api.py` | 替换导入 |
| `controller/pipeline/collection_func_api.py` | `controller/pipeline/collection_func_api.py` | 替换导入 |
| `controller/pipeline/vector_store_api.py` | `controller/pipeline/vector_store_api.py` | 替换导入 |
| `controller/pipeline/similarity_search_api.py` | `controller/pipeline/similarity_search_api.py` | 替换导入 |
| `controller/resource/loaded_document_api.py` | `controller/resource/loaded_document_api.py` | 替换导入 |
| `controller/resource/chunked_document_api.py` | `controller/resource/chunked_document_api.py` | 替换导入 |
| `controller/resource/embedded_document_api.py` | `controller/resource/embedded_document_api.py` | 替换导入 |
| `controller/resource/collection_manage_api.py` | `controller/resource/collection_manage_api.py` | 替换导入 |
| `controller/resource/vector_data_manage_api.py` | `controller/resource/vector_data_manage_api.py` | 替换导入 |
| —（新增）| `models/datahub_document.py` | DataHubDocument，schema="hub" |
| —（新增）| `models/datahub_chunk.py` | DataHubChunk，schema="hub" |
| —（新增）| `models/ingestion_job.py` | IngestionJob（FSM phase），schema="hub" |
| —（新增）| `ingest/ingest_service.py` | Ingest FSM 编排 |

#### import 替换规则（完整映射）

迁移进 `lite_knowledge_layer` 的所有文件，统一执行以下替换：

**包内路径（engine / services / schemas）**

| 替换前（`from src.`…）| 替换后 |
|---|---|
| `src.services.pipeline.engine.loaders.base` | `lite_knowledge_layer.engine.loaders.base` |
| `src.services.pipeline.engine.loaders.factory` | `lite_knowledge_layer.engine.loaders.factory` |
| `src.services.pipeline.engine.loaders.strategies.` | `lite_knowledge_layer.engine.loaders.strategies.` |
| `src.services.pipeline.engine.chunks.base` | `lite_knowledge_layer.engine.chunks.base` |
| `src.services.pipeline.engine.chunks.factory` | `lite_knowledge_layer.engine.chunks.factory` |
| `src.services.pipeline.engine.chunks.strategies.` | `lite_knowledge_layer.engine.chunks.strategies.` |
| `src.services.pipeline.engine.collection.base` | `lite_knowledge_layer.engine.collection.base` |
| `src.services.pipeline.engine.collection.factory` | `lite_knowledge_layer.engine.collection.factory` |
| `src.services.pipeline.engine.collection.strategies.` | `lite_knowledge_layer.engine.collection.strategies.` |
| `src.services.pipeline.engine.vector_store.base` | `lite_knowledge_layer.engine.vector_store.base` |
| `src.services.pipeline.engine.vector_store.factory` | `lite_knowledge_layer.engine.vector_store.factory` |
| `src.services.pipeline.engine.vector_store.strategies.` | `lite_knowledge_layer.engine.vector_store.strategies.` |
| `src.services.pipeline.similarity_search_service` | `lite_knowledge_layer.search.search_service` |
| `src.services.pipeline.load_document_service` | `lite_knowledge_layer.services.load_document_service` |
| `src.services.pipeline.embedding_document_service` | `lite_knowledge_layer.services.embedding_document_service` |
| `src.services.pipeline.vector_store_service` | `lite_knowledge_layer.services.vector_store_service` |
| `src.services.resource.collection_metadata_service` | `lite_knowledge_layer.services.collection_metadata_service` |
| `src.services.resource.loaded_document_service` | `lite_knowledge_layer.services.loaded_document_service` |
| `src.services.resource.chunked_document_service` | `lite_knowledge_layer.services.chunked_document_service` |
| `src.services.resource.embedded_document_service` | `lite_knowledge_layer.services.embedded_document_service` |
| `src.services.resource.vector_data_manage_service` | `lite_knowledge_layer.services.vector_data_manage_service` |
| `src.services.resource.collection_manage_service` | `lite_knowledge_layer.services.collection_service` |
| `src.services.configuration.document_loaders_service` | `lite_knowledge_layer.services.document_loader_service` |
| `src.services.configuration.chunk_strategy_service` | `lite_knowledge_layer.services.chunking_strategy_service` |
| `src.services.configuration.vector_database_service` | `lite_knowledge_layer.services.vector_database_service` |
| `src.services.common.base_service` | `lite_knowledge_layer.services.base_service` |
| `src.models.document_loader` | `lite_knowledge_layer.models.document_loader` |
| `src.models.chunking_strategy` | `lite_knowledge_layer.models.chunking_strategy` |
| `src.models.vector_database` | `lite_knowledge_layer.models.vector_database` |
| `src.models.collection_metadata` | `lite_knowledge_layer.models.collection_metadata` |
| `src.schemas.pipeline.dto.loaded_document_dto` | `lite_knowledge_layer.schemas.pipeline.dto.loaded_document_dto` |
| `src.schemas.pipeline.dto.chunked_document_dto` | `lite_knowledge_layer.schemas.pipeline.dto.chunked_document_dto` |
| `src.schemas.pipeline.dto.embedded_document_dto` | `lite_knowledge_layer.schemas.pipeline.dto.embedded_document_dto` |
| `src.schemas.pipeline.dto.document_structure_dto` | `lite_knowledge_layer.schemas.pipeline.dto.document_structure_dto` |
| `src.schemas.pipeline.dto.loader_config_dto` | `lite_knowledge_layer.schemas.pipeline.dto.loader_config_dto` |
| `src.schemas.pipeline.dto.rerank_dto` | `lite_knowledge_layer.schemas.pipeline.dto.rerank_dto` |
| `src.schemas.pipeline.req.similarity_search_req` | `lite_knowledge_layer.schemas.pipeline.req.similarity_search_req` |
| `src.schemas.pipeline.resp.loaded_document_resp` | `lite_knowledge_layer.schemas.pipeline.resp.loaded_document_resp` |
| `src.schemas.pipeline.resp.chunked_document_resp` | `lite_knowledge_layer.schemas.pipeline.resp.chunked_document_resp` |
| `src.schemas.pipeline.resp.embedded_document_resp` | `lite_knowledge_layer.schemas.pipeline.resp.embedded_document_resp` |
| `src.schemas.pipeline.resp.similarity_search_resp` | `lite_knowledge_layer.schemas.pipeline.resp.similarity_search_resp` |
| `src.schemas.resource.dto.document_loader_dto` | `lite_knowledge_layer.schemas.configuration.dto.document_loader_dto` |
| `src.schemas.resource.dto.chunking_strategy_dto` | `lite_knowledge_layer.schemas.configuration.dto.chunking_strategy_dto` |
| `src.schemas.resource.dto.vector_database_dto` | `lite_knowledge_layer.schemas.configuration.dto.vector_database_dto` |
| `src.schemas.resource.req.document_loader_req` | `lite_knowledge_layer.schemas.configuration.req.document_loader_req` |
| `src.schemas.resource.req.chunking_strategy_req` | `lite_knowledge_layer.schemas.configuration.req.chunking_strategy_req` |
| `src.schemas.resource.req.vector_database_req` | `lite_knowledge_layer.schemas.configuration.req.vector_database_req` |
| `src.schemas.resource.req.collection_req` | `lite_knowledge_layer.schemas.configuration.req.collection_req` |
| `src.schemas.resource.req.vector_data_req` | `lite_knowledge_layer.schemas.resource.req.vector_data_req` |
| `src.schemas.resource.resp.document_loader_resp` | `lite_knowledge_layer.schemas.configuration.resp.document_loader_resp` |
| `src.schemas.resource.resp.chunking_strategy_resp` | `lite_knowledge_layer.schemas.configuration.resp.chunking_strategy_resp` |
| `src.schemas.resource.resp.vector_database_resp` | `lite_knowledge_layer.schemas.configuration.resp.vector_database_resp` |
| `src.schemas.resource.resp.collection_resp` | `lite_knowledge_layer.schemas.configuration.resp.collection_resp` |
| `src.schemas.resource.resp.vector_data_resp` | `lite_knowledge_layer.schemas.resource.resp.vector_data_resp` |
| `src.utils.collection_metadata_utils` | `lite_knowledge_layer.utils.collection_metadata_utils` |
| `src.utils.file_utils` | `lite_knowledge_layer.utils.file_utils` |
| `src.utils.vector_db_env` | `lite_knowledge_layer.utils.vector_db_env` |

**跨包引用（Phase C 在 lite_knowledge_layer 内调用 lite_model_layer）**

| 替换前（`from src.`…）| 替换后 |
|---|---|
| `src.services.pipeline.engine.llm.factory` | `lite_model_layer.providers.llm.factory` |
| `src.services.pipeline.engine.embedding.base` | `lite_model_layer.providers.embedding.base` |
| `src.services.pipeline.engine.embedding.factory` | `lite_model_layer.providers.embedding.factory` |
| `src.models.embedding_model` | `lite_model_layer.models.embedding_model` |
| `src.models.rerank_config` | `lite_model_layer.models.rerank_config` |

**基础设施替换**

| 替换前 | 替换后 |
|---|---|
| `from src.core.logging import` … `logger = …` | `import logging` + `logger = logging.getLogger(__name__)` |
| `from src.core.runtime_paths import` | `from app.core.runtime_paths import` |
| `from src.core.database import get_session` | 通过上层 DI 注入；不在库代码内直接 import |

#### 关键改造 1：`semantic_chunk` 的 `embed_fn` 参数注入

```python
# lite_knowledge_layer/src/lite_knowledge_layer/chunks/strategies/semantic_chunk.py
class SemanticChunkStrategy(BaseChunkStrategy):
    def __init__(self, config: dict, embed_fn: Callable | None = None):
        """embed_fn: texts -> List[List[float]]；为 None 时退化为 fixed-size split"""
        self.embed_fn = embed_fn
```

调用方负责构造并传入 `embed_fn`：

```python
from lite_model_layer import EmbeddingFactory
from lite_knowledge_layer import ChunkFactory

embed_fn = EmbeddingFactory.create(embedding_model).embed_documents
chunker  = ChunkFactory.create("semantic", config, embed_fn=embed_fn)
```

#### 关键改造 2：`SearchService` 接受 `embed_fn` 参数

```python
# lite_knowledge_layer/src/lite_knowledge_layer/search/search_service.py
class SearchService:
    def __init__(
        self,
        vector_db_config: dict,
        embed_fn: Callable[[list[str]], list[list[float]]],
        rerank_fn: Callable | None = None,
    ):
        self._vector_store = VectorStoreStrategyFactory.create(vector_db_config)
        self._embed_fn     = embed_fn
        self._rerank_fn    = rerank_fn

    async def search(
        self, query: str, collection_name: str,
        top_k: int = 5, mode: str = "hybrid",
        similarity_threshold: float = 0.0,
        **kwargs,
    ) -> list[VectorSearchResult]:
        ...

    @classmethod
    def create_embed_fn(cls, embedding_model) -> Callable:
        from lite_model_layer import EmbeddingFactory
        return EmbeddingFactory.create(embedding_model).embed_documents
```

#### 新增：`IngestService`（摄入有限状态机）

```python
class IngestPhase(str, Enum):
    PENDING = "PENDING"; PARSED = "PARSED"; CHUNKED = "CHUNKED"
    EMBEDDED = "EMBEDDED"; UPSERTED = "UPSERTED"; DONE = "DONE"; FAILED = "FAILED"

class IngestService:
    """FSM 编排：PENDING → PARSED → CHUNKED → EMBEDDED → UPSERTED → DONE"""
    async def start(self, session, file_path, collection_id, loader_cfg, chunk_cfg, embed_fn):
        job = await self._create_job(session, collection_id)
        await self._run(session, job, file_path, loader_cfg, chunk_cfg, embed_fn)
        return job
```

**验收：**

```bash
cd lite_knowledge_layer && uv sync --extra dev
uv run pytest tests/ -q  # ✅ 全绿

uv run python -c "
from lite_knowledge_layer import SearchService, IngestService, LoaderFactory, ChunkFactory
print('OK')
"
```

**实际完成状态（2026-05-26）：**
- ✅ 全部 137 个 `.py` 文件创建完毕（engine/loaders/chunks/collection/vector_store + services + schemas + controller）
- ✅ `from lite_knowledge_layer.router import router` 加载 **47 条路由**，无报错
- ✅ `app.main.create_app()` 启动挂载 **75 条路由**（auth + studio + hub）
- ✅ 无 `from src.*` 残留导入
- ✅ 新增 3 个 hub schema 模型（`DatahubDocument`、`DatahubChunk`、`IngestionJob`）
- ✅ `semantic_chunk` 改造：移除 DB 查询，改为 `embed_fn` 参数注入
- ✅ `onnxruntime<1.20.0` 固定（macOS Intel x86_64 无 1.26 wheel 问题）
- ✅ `python-multipart>=0.0.9` 加入依赖（file upload Form 支持）

---

### Phase D — `lite_graph_rag_app` 迁移（+ KnowledgeBase）

**目标：** RAG 业务逻辑迁移，LLM / Embedding / Rerank / Search 全部改为调用基础设施包，引入 KnowledgeBase 实体。

**前置条件：** Phase B + Phase C 完成。

#### 文件迁移清单

| 源文件（`lite_original/api/src/`）| 目标（`lite_graph_rag_app/src/lite_graph_rag_app/`）| 改动说明 |
|---|---|---|
| `services/graph/state.py` | `graph/state.py` | 替换 `from src.` 导入 |
| `services/graph/nodes.py` | `graph/nodes.py` | **重大改造**（LLM 调用改为 `LLMFactory`）|
| `services/graph/graph.py` | `graph/graph.py` | 替换导入 |
| `services/graph/router.py` | `graph/router.py` | 替换导入 |
| `services/chat/memory/builder.py` | `memory/builder.py` | `embed_fn` 改为 `EmbeddingFactory.create()` |
| `services/chat/memory/formatter.py` | `memory/formatter.py` | 替换导入 |
| `services/chat/memory/summary.py` | `memory/summary.py` | LLM 调用改为 `LLMFactory.create()` |
| `services/chat/chat_task_manager.py` | `services/chat_task_manager.py` | 替换 `from src.core.` 导入；Redis 依赖保持 |
| `services/common/base_service.py` | `services/base_service.py` | 复制（各包自带，不依赖 `app`）|
| `services/chat/chat_session_service.py` | `services/chat_service.py` | 替换导入 |
| `services/chat/chat_qa_service.py` | `services/qa_service.py` | **重大改造**（LLM/Search 改为调包）|
| `services/configuration/qa_config_resolver.py` | `config/qa_config_resolver.py` | 替换导入 |
| `services/configuration/qa_config_defaults_service.py` | `config/qa_config_defaults_service.py` | 替换导入 |
| `services/configuration/prompt_template_manage_service.py` | `config/prompt_template_service.py` | 替换导入 |
| `schemas/configuration/dto/_migrate.py` | `config/_migrate.py` | 替换导入；QA 配置版本迁移工具 |
| `models/chat_session.py` | `models/chat_session.py` | 添加 `schema="rag"` |
| `models/message.py` | `models/message.py` | 同上 |
| `models/message_retrieval_detail.py` | `models/message_retrieval_detail.py` | 同上 |
| `models/qa_config_defaults.py` | `models/qa_config_defaults.py` | 同上 |
| `models/prompt_template.py` | `models/prompt_template.py` | 同上（RAG 专属模板）|
| `schemas/configuration/dto/qa_config_sections_dto.py` | `schemas/configuration/dto/qa_config_sections_dto.py` | 替换导入 |
| `schemas/configuration/dto/prompt_template_dto.py` | `schemas/configuration/dto/prompt_template_dto.py` | 替换导入 |
| `schemas/configuration/req/qa_config_defaults_req.py` | `schemas/configuration/req/qa_config_defaults_req.py` | 替换导入 |
| `schemas/configuration/req/prompt_template_req.py` | `schemas/configuration/req/prompt_template_req.py` | 替换导入 |
| `schemas/configuration/resp/qa_config_defaults_resp.py` | `schemas/configuration/resp/qa_config_defaults_resp.py` | 替换导入 |
| `schemas/configuration/resp/prompt_template_resp.py` | `schemas/configuration/resp/prompt_template_resp.py` | 替换导入 |
| `schemas/chat/dto/document_qa_dto.py` | `schemas/chat/dto/document_qa_dto.py` | 替换导入 |
| `schemas/chat/req/chat_session_req.py` | `schemas/chat/req/chat_session_req.py` | 替换导入 |
| `schemas/chat/req/document_qa_req.py` | `schemas/chat/req/document_qa_req.py` | 替换导入 |
| `schemas/chat/req/message_req.py` | `schemas/chat/req/message_req.py` | 替换导入 |
| `schemas/chat/resp/chat_session_resp.py` | `schemas/chat/resp/chat_session_resp.py` | 替换导入 |
| `schemas/chat/resp/document_qa_resp.py` | `schemas/chat/resp/document_qa_resp.py` | 替换导入 |
| `schemas/chat/resp/message_resp.py` | `schemas/chat/resp/message_resp.py` | 替换导入 |
| `controller/chat/chat_api.py` | `controller/chat/chat_api.py` | 替换导入 |
| `controller/chat/document_qa_api.py` | `controller/chat/document_qa_api.py` | 替换导入 |
| `controller/configuration/qa_config_defaults_api.py` | `controller/configuration/qa_config_defaults_api.py` | 替换导入 |
| `controller/configuration/prompt_template_manage_api.py` | `controller/configuration/prompt_template_manage_api.py` | 替换导入 |
| `controller/configuration/rag_graph_api.py` | `controller/configuration/rag_graph_api.py` | 替换导入 |
| —（新增）| `models/knowledge_base.py` | KnowledgeBase，schema="rag" |
| —（新增）| `knowledge_base/kb_service.py` | KnowledgeBase CRUD |
| —（新增）| `retrieval/retrieval_service.py` | 编排检索全链路（见下）|

#### import 替换规则（完整映射）

迁移进 `lite_graph_rag_app` 的所有文件，统一执行以下替换：

**包内路径**

| 替换前（`from src.`…）| 替换后 |
|---|---|
| `src.services.graph.state` | `lite_graph_rag_app.graph.state` |
| `src.services.graph.nodes` | `lite_graph_rag_app.graph.nodes` |
| `src.services.graph.graph` | `lite_graph_rag_app.graph.graph` |
| `src.services.graph.router` | `lite_graph_rag_app.graph.router` |
| `src.services.chat.memory.builder` | `lite_graph_rag_app.memory.builder` |
| `src.services.chat.memory.formatter` | `lite_graph_rag_app.memory.formatter` |
| `src.services.chat.memory.summary` | `lite_graph_rag_app.memory.summary` |
| `src.services.chat.chat_task_manager` | `lite_graph_rag_app.services.chat_task_manager` |
| `src.services.chat.chat_session_service` | `lite_graph_rag_app.services.chat_service` |
| `src.services.chat.chat_qa_service` | `lite_graph_rag_app.services.qa_service` |
| `src.services.configuration.qa_config_resolver` | `lite_graph_rag_app.config.qa_config_resolver` |
| `src.services.configuration.qa_config_defaults_service` | `lite_graph_rag_app.config.qa_config_defaults_service` |
| `src.services.configuration.prompt_template_manage_service` | `lite_graph_rag_app.config.prompt_template_service` |
| `src.services.common.base_service` | `lite_graph_rag_app.services.base_service` |
| `src.models.chat_session` | `lite_graph_rag_app.models.chat_session` |
| `src.models.message` | `lite_graph_rag_app.models.message` |
| `src.models.message_retrieval_detail` | `lite_graph_rag_app.models.message_retrieval_detail` |
| `src.models.qa_config_defaults` | `lite_graph_rag_app.models.qa_config_defaults` |
| `src.models.prompt_template` | `lite_graph_rag_app.models.prompt_template` |
| `src.schemas.chat.dto.document_qa_dto` | `lite_graph_rag_app.schemas.chat.dto.document_qa_dto` |
| `src.schemas.chat.req.chat_session_req` | `lite_graph_rag_app.schemas.chat.req.chat_session_req` |
| `src.schemas.chat.req.document_qa_req` | `lite_graph_rag_app.schemas.chat.req.document_qa_req` |
| `src.schemas.chat.req.message_req` | `lite_graph_rag_app.schemas.chat.req.message_req` |
| `src.schemas.chat.resp.chat_session_resp` | `lite_graph_rag_app.schemas.chat.resp.chat_session_resp` |
| `src.schemas.chat.resp.document_qa_resp` | `lite_graph_rag_app.schemas.chat.resp.document_qa_resp` |
| `src.schemas.chat.resp.message_resp` | `lite_graph_rag_app.schemas.chat.resp.message_resp` |
| `src.schemas.configuration.dto.qa_config_sections_dto` | `lite_graph_rag_app.schemas.configuration.dto.qa_config_sections_dto` |
| `src.schemas.configuration.dto.prompt_template_dto` | `lite_graph_rag_app.schemas.configuration.dto.prompt_template_dto` |
| `src.schemas.configuration.req.qa_config_defaults_req` | `lite_graph_rag_app.schemas.configuration.req.qa_config_defaults_req` |
| `src.schemas.configuration.req.prompt_template_req` | `lite_graph_rag_app.schemas.configuration.req.prompt_template_req` |
| `src.schemas.configuration.resp.qa_config_defaults_resp` | `lite_graph_rag_app.schemas.configuration.resp.qa_config_defaults_resp` |
| `src.schemas.configuration.resp.prompt_template_resp` | `lite_graph_rag_app.schemas.configuration.resp.prompt_template_resp` |

**跨包引用（Phase D 在 lite_graph_rag_app 内调用 lite_model_layer / lite_knowledge_layer）**

| 替换前（`from src.`…）| 替换后 |
|---|---|
| `src.services.pipeline.engine.llm.chat_model` | `lite_model_layer.providers.llm.chat_model` |
| `src.services.pipeline.engine.llm.factory` | `lite_model_layer.providers.llm.factory` |
| `src.services.pipeline.engine.llm.runnable` | `lite_model_layer.providers.llm.runnable` |
| `src.services.pipeline.engine.llm.types` | `lite_model_layer.providers.llm.types` |
| `src.services.pipeline.engine.embedding.base` | `lite_model_layer.providers.embedding.base` |
| `src.services.pipeline.engine.embedding.factory` | `lite_model_layer.providers.embedding.factory` |
| `src.services.pipeline.engine.rerank.base` | `lite_model_layer.providers.rerank.base` |
| `src.services.pipeline.engine.rerank.factory` | `lite_model_layer.providers.rerank.factory` |
| `src.models.llm_config` | `lite_model_layer.models.llm_config` |
| `src.models.embedding_model` | `lite_model_layer.models.embedding_model` |
| `src.models.rerank_config` | `lite_model_layer.models.rerank_config` |
| `src.services.pipeline.similarity_search_service` | `lite_knowledge_layer.search.search_service` |
| `src.models.collection_metadata` | `lite_knowledge_layer.models.collection_metadata` |
| `src.models.vector_database` | `lite_knowledge_layer.models.vector_database` |

**基础设施替换**

| 替换前 | 替换后 |
|---|---|
| `from src.core.cache import get_redis` | `from app.core.cache import get_redis`（或通过 DI 注入）|
| `from src.core.logging import` … `logger = …` | `import logging` + `logger = logging.getLogger(__name__)` |
| `from src.core.database import get_session` | 通过上层 DI 注入；不在库代码内直接 import |

#### 关键改造 1：`retrieval_service.py`（新增）

```python
# lite_graph_rag_app/src/lite_graph_rag_app/retrieval/retrieval_service.py
from lite_model_layer import EmbeddingFactory, RerankFactory
from lite_model_layer.models import EmbeddingModel, RerankConfig
from lite_knowledge_layer import SearchService
from lite_knowledge_layer.models import VectorDatabase, CollectionMetadata

class RetrievalService:
    def __init__(self, session: AsyncSession, config: "RetrievalConfig"):
        self._session = session
        self._config  = config

    async def retrieve(self, question: str, collection_ids: list[str]) -> list:
        emb_model = await self._session.get(EmbeddingModel, self._config.embedding_model_id)
        embed_fn  = EmbeddingFactory.create(emb_model).embed_documents
        vector_db = await self._session.get(VectorDatabase, self._config.vector_db_id)
        search_svc = SearchService(vector_db.to_config(), embed_fn)
        results    = []
        for cid in collection_ids:
            hits = await search_svc.search(
                question, cid,
                top_k=self._config.retrieve_n,
                mode="hybrid" if self._config.enable_bm25 else "semantic",
                similarity_threshold=self._config.similarity_threshold,
            )
            results.extend(hits)
        merged = rrf_merge(results) if len(collection_ids) > 1 else results
        if self._config.enable_rerank:
            rerank_cfg = await self._session.get(RerankConfig, self._config.rerank_config_id)
            reranker   = RerankFactory.create(rerank_cfg)
            merged     = await reranker.rerank(question, merged, self._config.rerank_top_n)
        return merged[:self._config.top_k]
```

#### 关键改造 2：`graph/nodes.py` LLM 调用替换

```python
from lite_model_layer import LLMFactory
from lite_model_layer.models import LLMConfig

async def rewrite_query(state: RAGState, session: AsyncSession) -> dict:
    llm_cfg  = await session.get(LLMConfig, state["resolved_config"].fast_llm.llm_config_id)
    runnable = LLMRunnable(LLMFactory.create(llm_cfg))
    rewritten = await runnable.ainvoke(build_rewrite_prompt(state["question"]))
    return {"retrieval_query": rewritten, "rewrite_applied": True}
```

#### 关键改造 3：`memory/builder.py` embed_fn 替换

```python
from lite_model_layer import EmbeddingFactory
from lite_model_layer.models import EmbeddingModel

class MemoryBuilder:
    def __init__(self, turns, config: MemoryConfig, embedding_model: EmbeddingModel | None = None):
        self._embed_fn = EmbeddingFactory.create(embedding_model).embed_documents \
                         if embedding_model else None
```

#### 新增：`KnowledgeBase` 模型与服务

```python
# lite_graph_rag_app/src/lite_graph_rag_app/models/knowledge_base.py
class KnowledgeBase(SQLModel, table=True):
    __tablename__  = "knowledge_bases"
    __table_args__ = {"schema": "rag"}

    id             : int | None = Field(default=None, primary_key=True)
    name           : str        = Field(index=True)
    owner_id       : int        = Field(foreign_key="public.users.id")
    collection_ids : List[str]  = Field(sa_column=Column(JSON), default=[])
    settings       : dict       = Field(sa_column=Column(JSON), default={})
    deleted_flag   : bool       = Field(default=False)
```

**验收：**

```bash
cd lite_graph_rag_app && uv sync --extra dev
uv run pytest tests/ -q  # ✅ 全绿

# 端到端验证（需 app 启动）
cd app && uv sync
uv run uvicorn app.main:app --port 8080
# ✅ POST /api/v1/chat/sessions 返回正常
# ✅ POST /api/v1/document-qa SSE 流式推送正常
# ✅ GET  /api/v1/knowledge-bases 返回 KB 列表
# ✅ GET  /api/v1/rag-graph 返回 LangGraph DAG 节点元数据
```

**实际完成状态（2026-05-26）：**
- ✅ 全部核心文件迁移完毕（models / schemas / services / graph / memory / config）
- ✅ 新增 `controller/chat/`（chat_api.py、document_qa_api.py）31 条路由
- ✅ 新增 `controller/configuration/`（qa_config_defaults_api.py、prompt_template_manage_api.py、rag_graph_api.py、knowledge_base_api.py）
- ✅ 新增 `retrieval/retrieval_service.py`（embed→search→rerank 编排，多 collection RRF 合并）
- ✅ 新增 `knowledge_base/kb_service.py`（KnowledgeBase CRUD）
- ✅ `router.py` 聚合所有子路由
- ✅ `app/models/__init__.py` 加入 lite_model_layer + lite_graph_rag_app 全部模型（init_db 可创建所有表）
- ✅ `app/main.py` 取消 Phase D 注释，rag_router 已挂载
- ✅ 全部新文件语法检查通过，无 `from src.*` 残留

---

### Phase E — Advanced RAG 架构预留

> Phase E 仅设计接口和 DB Schema，Phase D 建表时一并创建（空表），业务实现按需填充。

#### E1 — Parent-Child Chunking

**设计思路：** `lite_graph_rag_app` 调 `LoaderFactory` 拿原文，本地切分父/子块，子块 embed 后 upsert，`metadata` 携带 `pipeline_chunk_id`；检索命中子块后回查本地 `pipeline_chunks` 取父块内容注入 LLM。

```python
class PipelineChunk(SQLModel, table=True):
    __tablename__  = "pipeline_chunks"
    __table_args__ = {"schema": "rag"}

    id                : int | None = Field(default=None, primary_key=True)
    kb_id             : int
    parent_chunk_id   : int | None = None
    level             : int        = 0
    text              : str
    metadata          : dict       = Field(sa_column=Column(JSON), default={})
    datahub_chunk_id  : str | None = None
```

**预留接口：**
```
POST /api/v1/knowledge-bases/{kb_id}/ingest/parent-child
  Body: {collection_id, child_size, parent_size}
```

#### E2 — RAPTOR（递归摘要索引）

**预留接口：**
```
POST /api/v1/knowledge-bases/{kb_id}/ingest/raptor
  Body: {collection_id, cluster_size, summary_llm_config_id}
```

#### E3 — Graph RAG（知识图谱增强）

```python
class GraphNode(SQLModel, table=True):
    __tablename__  = "graph_nodes"
    __table_args__ = {"schema": "rag"}
    id         : int | None = Field(default=None, primary_key=True)
    kb_id      : int
    node_type  : str
    name       : str
    properties : dict = Field(sa_column=Column(JSON), default={})

class GraphEdge(SQLModel, table=True):
    __tablename__  = "graph_edges"
    __table_args__ = {"schema": "rag"}
    id          : int | None = Field(default=None, primary_key=True)
    kb_id       : int
    src_node_id : int
    dst_node_id : int
    relation    : str
```

---

## 9. 新应用接入示例（`lite_self_rag`）

```python
# lite_self_rag/src/lite_self_rag/services/self_rag_service.py
from lite_model_layer import LLMFactory, EmbeddingFactory
from lite_knowledge_layer import SearchService

class SelfRAGService:
    def __init__(self, session, llm_cfg, emb_model, vector_db):
        self.llm    = LLMFactory.create(llm_cfg)
        embed_fn    = EmbeddingFactory.create(emb_model).embed_documents
        self.search = SearchService(vector_db.to_config(), embed_fn)

    async def run(self, question: str, collection_id: str) -> str:
        docs = await self.search.search(question, collection_id, top_k=10)
        relevant = [d for d in docs if await self._grade(question, d)]
        if not relevant:
            corrected_q = await self._reflect(question)
            relevant    = await self.search.search(corrected_q, collection_id, top_k=5)
        return await self.llm.ainvoke(build_prompt(question, relevant))
```

```toml
# lite_self_rag/pyproject.toml
[project]
name = "lite-self-rag"
dependencies = ["lite-model-layer", "lite-knowledge-layer", "langgraph>=0.4", "fastapi>=0.110"]

[tool.uv.sources]
lite-model-layer = { workspace = true }
lite-knowledge-layer   = { workspace = true }
```

---

## 10. 与 `lite_original` 的协同

两条线**完全独立，互不阻塞**：

| 工作线 | 说明 |
|---|---|
| `lite_original` 功能迭代 | Dense+BM25 并行、HyDE、Corrective RAG 等新功能继续在 `lite_original` 落地 |
| 新包迁移 | Phase A/B/C/D 按序推进，每 Phase 迁移时携带 `lite_original` 当时已有的功能 |

**功能携带原则：** 进入某 Phase 时，将对应模块在 `lite_original` 中的最新版本一并迁移，不遗留旧版本。

---

## 11. 前端迁移策略

本次迁移计划**以后端为主**，前端策略如下：

| 阶段 | 前端位置 | 说明 |
|---|---|---|
| Phase A/B/C/D 期间 | `app/web/`（✅ 已迁移）| 已完成整体复制，按模块重组（pages/llm-studio / data-hub / graph-rag）|
| Phase D 完成时 | `app/web/`（无需再改）| 更新 `services/axios.ts` API base URL（如有变更）|

---

## 12. 当前状态

| 包 | Phase | 状态 | 下一步 |
|---|---|---|---|
| `app/web/` | 前端 ✅ | ✅ **已迁移** | 页面已按模块重组，router 已更新 |
| Phase 0 脚手架 | — | ✅ **已完成** | 清理根目录 `/api/` `/web/` 残留；删除 `lite_model_layer/package.json` |
| `app/core/` | Phase A | ✅ **已完成（2026-05-26）** | 共享基础设施、auth、user 全部就绪 |
| `lite_model_layer` | Phase B | ✅ **已完成（2026-05-26）** | 28 条路由，LLMFactory / EmbeddingFactory / RerankFactory 可用 |
| `lite_knowledge_layer` | Phase C | ✅ **已完成（2026-05-26）** | 47 条路由，SearchService / IngestService 可用 |
| `lite_graph_rag_app` | Phase D | ✅ **已完成（2026-05-26）** | 31 条路由，LangGraph + Memory + KnowledgeBase 全部就绪 |
| `lite_original` | — | ✅ 只读参考 | 不再开发；新功能只在 `app/` 下推进 |
