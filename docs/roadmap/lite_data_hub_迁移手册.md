# lite_data_hub 迁移手册（Phase B）

> 起草时间：2026-05-24
> 范围：rag_workbench → lite_data_hub 的数据原子能力中枢搬迁
> 依赖：lite_llm_studio Phase A 已完成（Python SDK 已发布到内网 PyPI）
> 配套：`docs/roadmap/三仓拆分路线图.md` §1.4 / §2.2 / §4.1 / §4.2 / §5

---

## 1. 用途与范围

### 1.1 读者

- **Phase B 实施工程师**：按本手册逐步搭建 lite_data_hub 仓库，确保契约与三仓路线图一致
- **Phase C 实施工程师**：作为 SDK 契约与 data_hub HTTP 接口的权威参考
- **运维 / SRE**：用于部署、灾备、数据迁移、容灾切换
- **安全 / 合规**：审计 Service Token / VK 链路、对象存储 / 向量库访问边界

### 1.2 Phase B 验收映射

| 路线图验收项 (§3 Phase B) | 本手册对应章节 |
|---|---|
| 14 loader + 4 chunker + 3 vector DB 端到端 ingest 跑通 | §7（services）+ §12（状态机）+ §13（测试） |
| Primitive 接口 `parse` / `upsert` 单独可调用 | §6（schemas/primitives）+ §8（controllers/primitives） |
| Admin UI 覆盖 loader / chunker / vector DB / collection / document / chunk 浏览 | §10（frontend pages） |
| SDK 发布；与 Phase A SDK 联调（semantic chunking 走通） | §7.5（embedding_proxy）+ §9（Python SDK） |
| 大文件（>200MB PDF）异步 ingest job 不阻塞 API | §12（状态机 + 异步策略） |

### 1.3 与 lite_llm_studio SDK 的版本协议

- **SDK 包名**：`lite_llm_studio_sdk`（Phase A 产物）
- **依赖锚定**：`lite_llm_studio_sdk = "==0.1.*"`（pin minor 版本，Phase A 内 patch 版本兼容）
- **调用入口**：仅 `client.embeddings.create(model=..., input=[...])` 一处（data_hub 只代理 embedding，不调用 chat / rerank）
- **鉴权**：data_hub 进程持有一把 Service-side VK（写入 `LITE_LLM_STUDIO_VK` 环境变量），不向上层暴露
- **传播 header**：SDK 调用必须透传 `X-Request-Id`（从 `request_id_var` ContextVar 取）
- **失败语义**：embedding 调用失败时（VK 失效 / provider 故障 / 限流 429），ingest 状态机进入 `FAILED` 并保留断点，**不自动重试**（由上层 retry 接口触发）

---

## 2. 仓初始化

### 2.1 git / 远程仓

```bash
# 创建本地仓
mkdir -p ~/code/lite_data_hub && cd ~/code/lite_data_hub
git init
git branch -M main

# 占位远程仓（由 owner 提前在 github.com/rexlin600 下创建空 repo）
git remote add origin git@github.com:rexlin600/lite_data_hub.git
```

### 2.2 uv 初始化

```bash
# 后端
cd api
uv init --no-readme --python ">=3.10,<3.13"
uv add fastapi==0.104.1 uvicorn[standard]==0.24.0 sqlmodel sqlalchemy asyncpg \
       redis pydantic pydantic-settings python-multipart python-dotenv \
       passlib[bcrypt] python-jose[cryptography] httpx ulid-py \
       lite-llm-studio-sdk==0.1.* langchain-text-splitters \
       boto3 minio python-magic
uv add --optional doc-loaders pymupdf pymupdf4llm pdfplumber python-docx docx2txt \
                              python-pptx pandas openpyxl beautifulsoup4 lxml jq \
                              chardet markdown msoffcrypto-tool langchain-community
uv add --optional vector-stores pymilvus chromadb dashvector
uv add --dev pytest pytest-asyncio pytest-cov httpx[testing] ruff black mypy
```

### 2.3 目录创建脚本

```bash
# 在仓根目录执行
cat <<'EOF' > scripts/init_tree.sh
#!/usr/bin/env bash
set -euo pipefail

mkdir -p api/src/{controller,services,models,schemas,core,utils}
mkdir -p api/src/controller/{ingest,primitives,resource,admin,auth}
mkdir -p api/src/services/{loaders,chunkers,vector_stores,collections,embedding_proxy,ingest,resource,service_token,auth,common}
mkdir -p api/src/services/loaders/{factory,strategies}
mkdir -p api/src/services/chunkers/{factory,strategies}
mkdir -p api/src/services/vector_stores/{factory,strategies}
mkdir -p api/src/services/collections/{factory,strategies}
mkdir -p api/src/schemas/{ingest,primitives,resource,admin,common,auth}
mkdir -p api/tests/{unit,integration,fixtures}
mkdir -p sdk/python/lite_data_hub_sdk
mkdir -p sdk/python/tests
mkdir -p web/src/{pages,components,composables,services,stores,router,styles,types}
mkdir -p web/src/pages/{admin,pipeline,resource,ingest,auth}
mkdir -p migrations docs deploy/{milvus,chroma,minio} scripts/{setup,start,stop,check}

touch api/src/__init__.py api/src/{controller,services,models,schemas,core,utils}/__init__.py
echo "tree initialized"
EOF
chmod +x scripts/init_tree.sh
./scripts/init_tree.sh
```

---

## 3. 完整目录树

```
lite_data_hub/
├── README.md                                              [NEW]
├── Dockerfile                                             [NEW]
├── docker-compose.yml                                     [NEW]
├── pyproject.toml                                         [NEW]
├── .env.example                                           [NEW]
├── .gitignore                                             [NEW]
├── scripts/
│   ├── init_tree.sh                                       [NEW]
│   ├── setup/install.sh                                   [FROM scripts/setup/install.sh]
│   ├── start/start.sh                                     [FROM scripts/start/start.sh]
│   ├── stop/stop.sh                                       [FROM scripts/stop/stop.sh]
│   └── check/check.sh                                     [FROM scripts/check/check.sh]
├── deploy/
│   ├── milvus/docker-compose.yml                          [FROM deploy/milvus/docker-compose.yml]
│   ├── chroma/docker-compose.yml                          [FROM deploy/chroma/docker-compose.yml]
│   └── minio/docker-compose.yml                           [NEW]
├── migrations/
│   ├── 0001_init.sql                                      [NEW]
│   └── 0002_seed_loaders_chunkers_vector_dbs.sql          [NEW]
├── docs/
│   └── api/openapi.json                                   [NEW, 由 FastAPI 自动导出]
│
├── api/
│   ├── pyproject.toml                                     [NEW]
│   ├── tests/
│   │   ├── conftest.py                                    [NEW]
│   │   ├── unit/
│   │   │   ├── test_loaders.py                            [NEW]
│   │   │   ├── test_chunkers.py                           [NEW]
│   │   │   ├── test_vector_stores.py                      [NEW]
│   │   │   ├── test_embedding_proxy.py                    [NEW]
│   │   │   └── test_ingest_orchestrator.py                [NEW]
│   │   ├── integration/
│   │   │   ├── test_ingest_e2e.py                         [NEW]
│   │   │   ├── test_primitives_e2e.py                     [NEW]
│   │   │   ├── test_resource_api.py                       [NEW]
│   │   │   └── test_service_token.py                      [NEW]
│   │   └── fixtures/
│   │       ├── auth.py                                    [FROM api/tests/conftest.py 抽取 bypass fixture]
│   │       └── docs/{sample.pdf,sample.docx,...}          [NEW]
│   │
│   └── src/
│       ├── __init__.py
│       ├── main.py                                        [FROM api/src/main.py, 删 RAG 路由]
│       ├── core/
│       │   ├── __init__.py
│       │   ├── config.py                                  [FROM api/src/core/config.py, 增 MinIO + Studio SDK + Service Token]
│       │   ├── database.py                                [FROM api/src/core/database.py]
│       │   ├── logging.py                                 [FROM api/src/core/logging.py]
│       │   ├── security.py                                [FROM api/src/core/security.py]
│       │   ├── auth_middleware.py                         [FROM api/src/core/auth_middleware.py, 增 Service Token 校验]
│       │   ├── cache.py                                   [FROM api/src/core/cache.py]
│       │   ├── init_data.py                               [NEW: 仅 seed loaders/chunkers/vector_dbs]
│       │   └── runtime_paths.py                           [FROM api/src/core/runtime_paths.py, slug 改 lite-data-hub]
│       │
│       ├── models/
│       │   ├── __init__.py                                [NEW, 显式 import 所有 model]
│       │   ├── user.py                                    [FROM api/src/models/user.py]
│       │   ├── document_loader.py                         [FROM api/src/models/document_loader.py]
│       │   ├── chunking_strategy.py                       [FROM api/src/models/chunking_strategy.py]
│       │   ├── vector_database.py                         [FROM api/src/models/vector_database.py]
│       │   ├── collection_metadata.py                     [FROM api/src/models/collection_metadata.py]
│       │   ├── data_hub_file.py                           [NEW]
│       │   ├── data_hub_document.py                       [NEW]
│       │   ├── data_hub_chunk.py                          [NEW]
│       │   ├── data_hub_ingestion_job.py                  [NEW]
│       │   └── service_token.py                           [NEW]
│       │
│       ├── schemas/
│       │   ├── __init__.py
│       │   ├── common/
│       │   │   ├── __init__.py
│       │   │   ├── document_dto.py                        [FROM api/src/schemas/common/dto/document_dto.py]
│       │   │   ├── pagination.py                          [FROM api/src/schemas/common/resp/pagination_resp.py]
│       │   │   └── errors.py                              [NEW]
│       │   ├── auth.py                                    [FROM api/src/schemas/auth.py]
│       │   ├── ingest/
│       │   │   ├── __init__.py
│       │   │   ├── job.py                                 [NEW]
│       │   │   └── upload.py                              [NEW]
│       │   ├── primitives/
│       │   │   ├── __init__.py
│       │   │   ├── parse.py                               [NEW]
│       │   │   ├── chunk.py                               [NEW]
│       │   │   ├── embed.py                               [NEW]
│       │   │   ├── upsert.py                              [NEW]
│       │   │   ├── search.py                              [NEW]
│       │   │   └── hybrid_search.py                       [NEW]
│       │   ├── resource/
│       │   │   ├── __init__.py
│       │   │   ├── collection.py                          [FROM api/src/schemas/resource/{req,resp}/collection_*.py]
│       │   │   ├── document.py                            [NEW]
│       │   │   └── chunk.py                               [NEW]
│       │   └── admin/
│       │       ├── __init__.py
│       │       ├── loader.py                              [FROM api/src/schemas/resource/req/document_loader_req.py]
│       │       ├── chunker.py                             [FROM api/src/schemas/resource/req/chunk_strategy_req.py]
│       │       ├── vector_database.py                     [FROM api/src/schemas/resource/req/vector_database_req.py]
│       │       └── service_token.py                       [NEW]
│       │
│       ├── services/
│       │   ├── __init__.py
│       │   ├── common/
│       │   │   ├── base_service.py                        [FROM api/src/services/common/base_service.py]
│       │   │   └── api_logger.py                          [FROM api/src/core/api_logger/]
│       │   ├── loaders/
│       │   │   ├── __init__.py
│       │   │   ├── factory/
│       │   │   │   ├── base.py                            [FROM api/src/services/pipeline/engine/loaders/base.py]
│       │   │   │   └── factory.py                         [FROM api/src/services/pipeline/engine/loaders/factory.py]
│       │   │   └── strategies/
│       │   │       ├── csv_loader.py                      [FROM .../loaders/strategies/langchain/csv_loader.py]
│       │   │       ├── docx2txt_loader.py                 [FROM .../loaders/strategies/langchain/docx2txt_loader.py]
│       │   │       ├── json_loader.py                     [FROM .../loaders/strategies/langchain/json_loader.py]
│       │   │       ├── jsonl_loader.py                    [FROM .../loaders/strategies/langchain/jsonl_loader.py]
│       │   │       ├── pymupdf_loader.py                  [FROM .../loaders/strategies/langchain/pymupdf_loader.py]
│       │   │       ├── text_loader.py                     [FROM .../loaders/strategies/langchain/text_loader.py]
│       │   │       ├── toml_loader.py                     [FROM .../loaders/strategies/langchain/toml_loader.py]
│       │   │       ├── unstructured_excel_loader.py       [FROM .../loaders/strategies/langchain/unstructured_excel_loader.py]
│       │   │       ├── unstructured_markdown_loader.py    [FROM .../loaders/strategies/langchain/unstructured_markdown_loader.py]
│       │   │       ├── unstructured_pdf_loader.py         [FROM .../loaders/strategies/langchain/unstructured_pdf_loader.py]
│       │   │       ├── unstructured_pptx_loader.py        [FROM .../loaders/strategies/langchain/unstructured_pptx_loader.py]
│       │   │       ├── unstructured_rtf_loader.py         [FROM .../loaders/strategies/langchain/unstructured_rtf_loader.py]
│       │   │       ├── unstructured_word_loader.py        [FROM .../loaders/strategies/langchain/unstructured_word_loader.py]
│       │   │       ├── unstructured_xml_loader.py         [FROM .../loaders/strategies/langchain/unstructured_xml_loader.py]
│       │   │       └── pymupdf4llm_loader.py              [FROM .../loaders/strategies/others/pymupdf4llm_loader.py]
│       │   ├── chunkers/
│       │   │   ├── __init__.py
│       │   │   ├── factory/
│       │   │   │   ├── base.py                            [FROM api/src/services/pipeline/engine/chunks/base.py]
│       │   │   │   └── factory.py                         [FROM api/src/services/pipeline/engine/chunks/factory.py]
│       │   │   └── strategies/
│       │   │       ├── simple_chunk.py                    [FROM api/src/services/pipeline/engine/chunks/strategies/simple_chunk.py]
│       │   │       ├── layered_chunk.py                   [FROM api/src/services/pipeline/engine/chunks/strategies/layered_chunk.py]
│       │   │       ├── semantic_chunk.py                  [FROM api/src/services/pipeline/engine/chunks/strategies/semantic_chunk.py, 改 embed 调 embedding_proxy]
│       │   │       └── no_chunk.py                        [FROM api/src/services/pipeline/engine/chunks/strategies/no_chunk.py]
│       │   ├── vector_stores/
│       │   │   ├── __init__.py
│       │   │   ├── factory/
│       │   │   │   ├── base.py                            [FROM api/src/services/pipeline/engine/vector_store/base.py]
│       │   │   │   └── factory.py                         [FROM api/src/services/pipeline/engine/vector_store/factory.py]
│       │   │   └── strategies/
│       │   │       ├── milvus.py                          [FROM api/src/services/pipeline/engine/vector_store/strategies/milvus_standalone.py]
│       │   │       ├── chroma.py                          [FROM api/src/services/pipeline/engine/vector_store/strategies/chroma.py]
│       │   │       └── dashvector.py                      [FROM api/src/services/pipeline/engine/vector_store/strategies/dashvector.py]
│       │   ├── collections/
│       │   │   ├── __init__.py
│       │   │   ├── factory/
│       │   │   │   ├── base.py                            [FROM api/src/services/pipeline/engine/collection/base.py]
│       │   │   │   └── factory.py                         [FROM api/src/services/pipeline/engine/collection/factory.py]
│       │   │   └── strategies/
│       │   │       ├── milvus.py                          [FROM api/src/services/pipeline/engine/collection/strategies/milvus_standalone.py]
│       │   │       ├── chroma.py                          [FROM api/src/services/pipeline/engine/collection/strategies/chroma.py]
│       │   │       └── dashvector.py                      [FROM api/src/services/pipeline/engine/collection/strategies/dashvector.py]
│       │   ├── embedding_proxy/
│       │   │   ├── __init__.py
│       │   │   └── embedding_proxy_service.py             [NEW: 薄包装 lite_llm_studio_sdk]
│       │   ├── ingest/
│       │   │   ├── __init__.py
│       │   │   ├── ingest_orchestrator.py                 [NEW: 状态机]
│       │   │   ├── job_service.py                         [NEW: IngestionJob CRUD]
│       │   │   └── file_storage.py                        [NEW: MinIO/S3 抽象]
│       │   ├── resource/
│       │   │   ├── __init__.py
│       │   │   ├── collection_service.py                  [FROM api/src/services/resource/collection_manage_service.py + collection_metadata_service.py]
│       │   │   ├── document_service.py                    [NEW: 替代 loaded_document_service.py]
│       │   │   ├── chunk_service.py                       [NEW: 替代 chunked_document_service.py]
│       │   │   ├── file_service.py                        [NEW]
│       │   │   ├── loader_admin_service.py                [FROM api/src/services/configuration/document_loaders_service.py]
│       │   │   ├── chunker_admin_service.py               [FROM api/src/services/configuration/chunk_strategy_service.py]
│       │   │   └── vector_database_admin_service.py       [FROM api/src/services/configuration/vector_database_service.py]
│       │   ├── service_token/
│       │   │   ├── __init__.py
│       │   │   └── service_token_service.py               [NEW]
│       │   └── auth/
│       │       ├── __init__.py
│       │       └── auth_service.py                        [FROM api/src/services/auth_service.py]
│       │
│       ├── controller/
│       │   ├── __init__.py
│       │   ├── ingest/
│       │   │   ├── documents_api.py                       [NEW]
│       │   │   └── jobs_api.py                            [NEW]
│       │   ├── primitives/
│       │   │   ├── loaders_api.py                         [NEW]
│       │   │   ├── chunkers_api.py                        [NEW]
│       │   │   ├── embeddings_api.py                      [NEW]
│       │   │   ├── collections_api.py                     [NEW: upsert/search]
│       │   │   └── hybrid_search_api.py                   [NEW]
│       │   ├── resource/
│       │   │   ├── collection_api.py                      [FROM api/src/controller/resource/collection_manage_api.py]
│       │   │   ├── document_api.py                        [FROM api/src/controller/resource/loaded_document_api.py]
│       │   │   └── chunk_api.py                           [FROM api/src/controller/resource/chunked_document_api.py]
│       │   ├── admin/
│       │   │   ├── loader_api.py                          [FROM api/src/controller/configuration/document_loaders_api.py]
│       │   │   ├── chunker_api.py                         [FROM api/src/controller/configuration/chunk_strategy_api.py]
│       │   │   ├── vector_database_api.py                 [FROM api/src/controller/configuration/vector_database_api.py]
│       │   │   └── service_token_api.py                   [NEW]
│       │   └── auth/
│       │       └── auth_api.py                            [FROM api/src/controller/auth/auth_api.py]
│       │
│       └── utils/
│           └── collection_metadata_utils.py               [FROM api/src/utils/collection_metadata_utils.py]
│
├── sdk/
│   └── python/
│       ├── pyproject.toml                                 [NEW]
│       ├── README.md                                      [NEW]
│       ├── lite_data_hub_sdk/
│       │   ├── __init__.py
│       │   ├── client.py                                  [NEW]
│       │   ├── ingest.py                                  [NEW]
│       │   ├── loaders.py                                 [NEW]
│       │   ├── chunkers.py                                [NEW]
│       │   ├── embeddings.py                              [NEW]
│       │   ├── collections.py                             [NEW]
│       │   ├── resource.py                                [NEW]
│       │   ├── types.py                                   [NEW]
│       │   └── exceptions.py                              [NEW]
│       └── tests/
│           └── test_smoke.py                              [NEW]
│
└── web/
    ├── package.json                                       [NEW]
    ├── vite.config.ts                                     [NEW]
    ├── tailwind.config.js                                 [NEW]
    ├── postcss.config.js                                  [NEW]
    ├── tsconfig.json                                      [NEW]
    ├── index.html                                         [NEW]
    └── src/
        ├── main.ts                                        [NEW]
        ├── App.vue                                        [FROM web/src/App.vue]
        ├── env.d.ts                                       [FROM web/src/env.d.ts]
        ├── router/
        │   └── index.ts                                   [NEW: 仅保留 data hub 相关路由]
        ├── services/
        │   ├── axios.ts                                   [FROM web/src/services/axios.ts]
        │   ├── chatApi.ts                                 → 删除
        │   ├── documentLoaderApi.ts                       [FROM web/src/services/]
        │   ├── chunkingStrategyApi.ts                     [FROM web/src/services/]
        │   ├── vectorDatabaseApi.ts                       [FROM web/src/services/]
        │   ├── collectionApi.ts                           [FROM web/src/services/]
        │   ├── ingestJobApi.ts                            [NEW]
        │   └── serviceTokenApi.ts                         [NEW]
        ├── pages/
        │   ├── auth/Login.vue                             [FROM web/src/pages/auth/Login.vue]
        │   ├── admin/
        │   │   ├── Loaders.vue                            [FROM web/src/pages/configuration/Loaders.vue]
        │   │   ├── ChunkingStrategies.vue                 [FROM web/src/pages/configuration/ChunkingStrategies.vue]
        │   │   ├── VectorDatabases.vue                    [FROM web/src/pages/configuration/VectorDatabases.vue]
        │   │   └── ServiceTokens.vue                      [NEW]
        │   ├── pipeline/
        │   │   ├── DocumentLoad.vue                       [FROM web/src/pages/pipeline/DocumentLoad.vue]
        │   │   ├── DocumentChunk.vue                      [FROM web/src/pages/pipeline/DocumentChunk.vue]
        │   │   ├── DocumentEmbed.vue                      [FROM web/src/pages/pipeline/DocumentEmbed.vue]
        │   │   ├── VectorStore.vue                        [FROM web/src/pages/pipeline/VectorStore.vue]
        │   │   └── CollectionFunc.vue                     [FROM web/src/pages/pipeline/CollectionFunc.vue]
        │   ├── resource/
        │   │   ├── LoadedDocuments.vue                    [FROM web/src/pages/resource/LoadedDocuments.vue]
        │   │   ├── ChunkedDocuments.vue                   [FROM web/src/pages/resource/ChunkedDocuments.vue]
        │   │   ├── EmbeddedDocuments.vue                  [FROM web/src/pages/resource/EmbeddedDocuments.vue]
        │   │   ├── CollectionManage.vue                   [FROM web/src/pages/resource/CollectionManage.vue]
        │   │   └── VectorStores.vue                       [FROM web/src/pages/resource/VectorStores.vue]
        │   └── ingest/
        │       └── IngestionJobs.vue                      [NEW]
        ├── stores/
        │   └── auth.ts                                    [FROM web/src/stores/auth.ts]
        ├── components/                                    [FROM web/src/components/, 删除 chat / qa 相关]
        └── styles/
            └── main.css                                   [FROM web/src/styles/main.css]
```

---

## 4. 基线文件完整可粘贴内容

### 4.1 `pyproject.toml`（根目录）

```toml
[project]
name = "lite-data-hub"
version = "0.1.0"
description = "Data atomics hub for the lite_* stack: loaders / chunkers / vector stores / ingest"
readme = "README.md"
requires-python = ">=3.10,<3.13"

[tool.uv.workspace]
members = ["api", "sdk/python"]
```

### 4.2 `api/pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=61.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "lite-data-hub-api"
version = "0.1.0"
description = "lite_data_hub backend API"
requires-python = ">=3.10,<3.13"
license = { text = "MIT" }

dependencies = [
    "fastapi==0.104.1",
    "uvicorn[standard]==0.24.0",
    "python-multipart==0.0.6",
    "pydantic>=2.7.0",
    "pydantic-settings>=2.2.0",
    "python-dotenv>=1.0.1",
    "email-validator>=2.1.0",
    "sqlmodel>=0.0.14",
    "sqlalchemy>=2.0.0",
    "asyncpg>=0.28.0",
    "psycopg2-binary>=2.9.0",
    "passlib[bcrypt]>=1.7.4",
    "python-jose[cryptography]>=3.3.0",
    "redis>=5.0.0",
    "httpx>=0.27.0",
    "orjson>=3.9.15",
    "ulid-py>=1.1.0",
    # Studio SDK (Phase A)
    "lite-llm-studio-sdk==0.1.*",
    # 对象存储
    "boto3>=1.34.0",
    "minio>=7.2.0",
    "python-magic>=0.4.27",
    # 文本切割工具（仅 chunkers 内部使用，不暴露给上层）
    "langchain-text-splitters>=0.0.1",
]

[project.optional-dependencies]
doc-loaders = [
    "jq>=1.2.0",
    "beautifulsoup4>=4.12.0",
    "chardet>=5.0.0",
    "markdown>=3.4.0",
    "lxml>=4.9.0",
    "pymupdf>=1.23.0",
    "pdfplumber>=0.10.0",
    "pdfminer.six>=20221105",
    "pymupdf4llm>=0.1.13",
    "python-docx>=1.0.0",
    "docx2txt>=0.8",
    "python-pptx>=0.6.0",
    "pandas>=2.0.0",
    "openpyxl>=3.1.0",
    "xlrd>=2.0.1",
    "msoffcrypto-tool>=5.0.0",
    "langchain-community>=0.0.20",
]
vector-stores = [
    "pymilvus>=2.4.0",
    "chromadb>=0.5.0",
    "dashvector>=1.0.0",
]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=5.0.0",
    "ruff>=0.5.0",
    "black>=24.0.0",
    "mypy>=1.10.0",
]

[tool.ruff]
line-length = 120
target-version = "py310"

[tool.black]
line-length = 120
```

### 4.3 `.gitignore`

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
.venv/
venv/
env/
.eggs/
*.egg-info/
build/
dist/

# uv / pip
.uv/
uv.lock

# IDE
.idea/
.vscode/
*.swp

# Env
.env
.env.local
*.env

# Runtime data
runtime_data/
runtime_cache/
runtime_logs/
*.log

# Frontend
web/node_modules/
web/dist/
web/.vite/

# Testing
.coverage
.pytest_cache/
htmlcov/

# OS
.DS_Store
Thumbs.db
```

### 4.4 `.env.example`

```dotenv
# ============================================
# lite_data_hub 环境变量示例
# 复制为 .env 并按需修改
# ============================================

# ---- 应用基础 ----
DEBUG=false                              # 调试模式（启用 uvicorn reload）
HOST=0.0.0.0                             # 监听地址
PORT=8100                                # data_hub 默认 8100（rag=8000, studio=8200）
APP_NAME=lite_data_hub                   # 应用名
APP_VERSION=0.1.0                        # 版本号

# ---- PostgreSQL（仅连 data_hub_db）----
DB_HOST=localhost                        # PG 主机
DB_PORT=5432                             # PG 端口
DB_USER=data_hub                         # 仅授权 data_hub_db 的独立 user
DB_PASSWORD=changeme                     # PG 密码（生产必须改）
DB_NAME=data_hub_db                      # 数据库名（路线图 §1.5 约定）
DB_POOL_SIZE=10                          # 连接池大小
DB_MAX_OVERFLOW=20                       # 连接池溢出上限
DB_POOL_RECYCLE=3600                     # 连接回收秒
DB_ECHO=false                            # 是否打印 SQL

# ---- Redis（token 黑名单、限流计数）----
REDIS_HOST=localhost                     # Redis 主机
REDIS_PORT=6379                          # Redis 端口
REDIS_DB=2                               # 与 studio/rag 错开 DB index
REDIS_PASSWORD=                          # Redis 密码（如无可留空）
REDIS_MAX_CONNECTIONS=200                # 连接池上限

# ---- Admin JWT ----
JWT_SECRET_KEY=                          # 必填；缺失时进程拒启动
JWT_ALGORITHM=HS256                      # JWT 算法
JWT_EXPIRE_MINUTES=120                   # JWT 过期分钟
JWT_REFRESH_THRESHOLD_MINUTES=5          # 临近过期续签阈值

# ---- 鉴权白名单（fnmatch glob）----
AUTH_EXEMPT_PATHS=/health,/docs,/openapi.json,/api/v1/auth/*   # 完全免鉴权
SERVICE_TOKEN_PATHS=/api/v1/ingest/*,/api/v1/loaders/*,/api/v1/chunkers/*,/api/v1/embeddings/*,/api/v1/collections/*  # 走 Service Token 而非 JWT
ROLE_USER_API_WHITELIST=/api/v1/resource/*  # admin JWT 中 role=user 可访问的路径

# ---- 对象存储（MinIO / S3）----
S3_ENDPOINT=http://localhost:9000        # MinIO endpoint；S3 留空走 AWS 默认
S3_ACCESS_KEY=minio                      # access key
S3_SECRET_KEY=minio12345                 # secret key
S3_BUCKET=data-hub-files                 # 桶名（启动时自动创建）
S3_REGION=us-east-1                      # 区域（S3 必填）
S3_SECURE=false                          # 是否走 HTTPS

# ---- lite_llm_studio SDK ----
LITE_LLM_STUDIO_BASE_URL=http://localhost:8200   # studio 服务地址
LITE_LLM_STUDIO_VK=                              # 必填：data_hub 持有的 service-side VK
LITE_LLM_STUDIO_TIMEOUT=60                       # 单次请求超时秒
LITE_LLM_STUDIO_MAX_RETRIES=2                    # 自动重试次数

# ---- 向量数据库默认值（可选；优先以 vector_database 表为准）----
MILVUS_HOST=localhost                    # Milvus 主机
MILVUS_PORT=19530                        # Milvus 端口
MILVUS_USER=                             # Milvus 用户名
MILVUS_PASSWORD=                         # Milvus 密码
MILVUS_DB_NAME=default                   # Milvus database
MILVUS_TIMEOUT=10                        # 客户端超时秒
MILVUS_INDEX_TYPE=HNSW                   # 默认索引类型

CHROMA_MODE=client                       # client / persistent
CHROMA_DATA_PATH=                        # persistent 模式的本地目录
CHROMA_HOST=localhost                    # client 模式 host
CHROMA_PORT=8001                         # client 模式 port

# ---- 运行时目录（默认按平台规则）----
LITEDH_DATA_DIR=                         # 数据目录（覆盖默认）
LITEDH_CACHE_DIR=                        # 缓存目录
LITEDH_LOG_DIR=                          # 日志目录

# ---- 日志 ----
LOG_LEVEL=INFO                           # DEBUG / INFO / WARNING / ERROR
API_LOG_MAX_LENGTH=500                   # 单条日志正文最大字符数

# ---- CORS ----
CORS_ORIGINS=http://localhost:9998,http://127.0.0.1:9998       # 多 origin 用逗号
```

### 4.5 `README.md`

```markdown
# lite_data_hub

数据原子能力中枢：Loader / Chunker / Vector DB / Collection / Document / 文件存储。
三仓拆分中的 infra 层之一（见 `docs/roadmap/三仓拆分路线图.md`）。

## 快速启动

```bash
# 1. 准备依赖
cp .env.example .env  # 按提示填写
docker-compose up -d  # 启 PG + Redis + MinIO + Milvus

# 2. 后端
cd api && uv sync --extra doc-loaders --extra vector-stores
uv run uvicorn src.main:app --host 0.0.0.0 --port 8100 --reload

# 3. 前端
cd web && npm install && npm run dev  # 默认 9998 端口
```

API 文档：http://localhost:8100/docs

## 端口约定

| 服务 | 端口 |
|---|---|
| lite_data_hub api | 8100 |
| lite_data_hub web | 9998 |
| lite_llm_studio api | 8200 |
| lite_graph_rag api | 8000 |

## 边界

本仓**只**承担：
- 文档原始文件存储（MinIO / S3）
- 文档解析（14 种 loader）
- 切块（4 种 built-in chunker）
- 向量库 collection / upsert / search primitives
- 资源浏览（document / chunk / collection）

本仓**不**承担：
- LLM / Embedding / Rerank（→ lite_llm_studio）
- 多轮对话 / RAG 编排 / 评估（→ lite_graph_rag）
- 自定义高级切块（Parent-Child / RAPTOR / GraphRAG）（→ lite_graph_rag hybrid plugin）
```

### 4.6 `Dockerfile`

```dockerfile
FROM python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 系统依赖（PDF / Office / libmagic / build tools）
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpoppler-cpp-dev \
    libmagic1 \
    libreoffice \
    poppler-utils \
    libgl1 \
    libglib2.0-0 \
    curl \
 && rm -rf /var/lib/apt/lists/*

# uv
RUN pip install uv==0.4.* && uv --version

COPY api/pyproject.toml ./api/pyproject.toml
RUN cd api && uv sync --frozen --extra doc-loaders --extra vector-stores

COPY api ./api

ENV PYTHONPATH=/app/api

EXPOSE 8100

CMD ["uv", "run", "--directory", "api", "uvicorn", "src.main:app", \
     "--host", "0.0.0.0", "--port", "8100", "--workers", "2"]
```

### 4.7 `docker-compose.yml`

```yaml
version: "3.9"

services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: ${DB_USER:-data_hub}
      POSTGRES_PASSWORD: ${DB_PASSWORD:-changeme}
      POSTGRES_DB: ${DB_NAME:-data_hub_db}
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    command: ["redis-server", "--appendonly", "yes"]
    volumes:
      - redisdata:/data

  minio:
    image: minio/minio:RELEASE.2024-08-29T01-40-52Z
    environment:
      MINIO_ROOT_USER: ${S3_ACCESS_KEY:-minio}
      MINIO_ROOT_PASSWORD: ${S3_SECRET_KEY:-minio12345}
    command: server /data --console-address ":9001"
    ports:
      - "9000:9000"
      - "9001:9001"
    volumes:
      - miniodata:/data

  # 可选：本地起 Milvus（生产建议独立 deploy/milvus/docker-compose.yml）
  milvus-standalone:
    profiles: ["milvus"]
    image: milvusdb/milvus:v2.4.4
    command: ["milvus", "run", "standalone"]
    environment:
      ETCD_USE_EMBED: "true"
      ETCD_DATA_DIR: /var/lib/milvus/etcd
      COMMON_STORAGETYPE: local
    ports:
      - "19530:19530"
    volumes:
      - milvusdata:/var/lib/milvus

  # 可选：Chroma 单机
  chroma:
    profiles: ["chroma"]
    image: chromadb/chroma:0.5.5
    ports:
      - "8001:8000"
    volumes:
      - chromadata:/chroma/chroma

  api:
    build: .
    depends_on:
      - postgres
      - redis
      - minio
    env_file: .env
    environment:
      DB_HOST: postgres
      REDIS_HOST: redis
      S3_ENDPOINT: http://minio:9000
    ports:
      - "8100:8100"

volumes:
  pgdata: {}
  redisdata: {}
  miniodata: {}
  milvusdata: {}
  chromadata: {}
```

### 4.8 `api/src/main.py`

```python
"""
lite_data_hub 入口
基于 rag_workbench api/src/main.py 改造：删 RAG 路由 + 新增 ingest/primitives/admin 路由。
"""

import os
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import json
import uuid
import warnings
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask as _BackgroundTask

from src.core.auth_middleware import AuthMiddleware
from src.core.config import (
    API_V1_PREFIX, APP_NAME, APP_VERSION, CORS_ORIGINS, DEBUG, HOST, PORT,
)
from src.core.database import check_db_connection, close_database, init_db
from src.core.logging import setup_logger, configure_third_party_loggers, request_id_var

import src.models  # noqa: F401, 触发所有 model 注册到 SQLModel.metadata

warnings.filterwarnings("ignore", category=UserWarning)
logger = setup_logger(__name__)


class CustomJSONResponse(JSONResponse):
    """允许 NaN/Infinity 序列化，与 rag_workbench 行为对齐。"""

    def render(self, content) -> bytes:
        return json.dumps(
            content, ensure_ascii=False, allow_nan=True,
            indent=None, separators=(",", ":"),
        ).encode("utf-8")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    configure_third_party_loggers()
    if os.getenv("TESTING") != "true":
        try:
            await asyncio.sleep(0.3)
            if await check_db_connection(retry=2, timeout=5.0):
                await init_db()
                logger.info("[启动] data_hub 数据库连接成功")
                # init seed: loaders / chunkers / vector_dbs
                from src.core.init_data import seed_defaults
                await seed_defaults()
                # 启动时确保 MinIO 桶存在
                from src.services.ingest.file_storage import FileStorage
                await FileStorage().ensure_bucket()
            else:
                logger.warning("[启动] data_hub 数据库连接失败")
        except Exception as e:
            logger.error(f"[启动] 失败 错误={e}")
    try:
        yield
    except asyncio.CancelledError:
        return
    try:
        await close_database()
    except Exception as e:
        logger.error(f"[关闭] 数据库关闭失败 错误={e}")
    try:
        from src.core.cache import get_redis
        await get_redis().aclose()
    except Exception as e:
        logger.error(f"[关闭] Redis 关闭失败 错误={e}")


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="lite_data_hub Data Atomics API",
    default_response_class=CustomJSONResponse,
    lifespan=lifespan,
)


@app.middleware("http")
async def _request_id_middleware(request: Request, call_next):
    # 优先复用上游传入的 X-Request-Id，没有则生成
    req_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())[:8]
    token = request_id_var.set(req_id)
    try:
        response = await call_next(request)
    except Exception:
        request_id_var.reset(token)
        raise
    response.headers["X-Request-Id"] = req_id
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
    expose_headers=["X-Access-Token", "X-Request-Id"],
)

# ---- 路由注册 ----
from src.controller.auth import auth_api
from src.controller.admin import (
    loader_api, chunker_api, vector_database_api, service_token_api,
)
from src.controller.resource import collection_api, document_api, chunk_api
from src.controller.ingest import documents_api as ingest_documents_api, jobs_api as ingest_jobs_api
from src.controller.primitives import (
    loaders_api as p_loaders_api,
    chunkers_api as p_chunkers_api,
    embeddings_api as p_embeddings_api,
    collections_api as p_collections_api,
    hybrid_search_api as p_hybrid_search_api,
)

app.include_router(auth_api.router, prefix=API_V1_PREFIX)

app.include_router(loader_api.router, prefix=API_V1_PREFIX + "/admin")
app.include_router(chunker_api.router, prefix=API_V1_PREFIX + "/admin")
app.include_router(vector_database_api.router, prefix=API_V1_PREFIX + "/admin")
app.include_router(service_token_api.router, prefix=API_V1_PREFIX + "/admin")

app.include_router(collection_api.router, prefix=API_V1_PREFIX + "/resource")
app.include_router(document_api.router, prefix=API_V1_PREFIX + "/resource")
app.include_router(chunk_api.router, prefix=API_V1_PREFIX + "/resource")

app.include_router(ingest_documents_api.router, prefix=API_V1_PREFIX + "/ingest")
app.include_router(ingest_jobs_api.router, prefix=API_V1_PREFIX + "/ingest")

app.include_router(p_loaders_api.router, prefix=API_V1_PREFIX)
app.include_router(p_chunkers_api.router, prefix=API_V1_PREFIX)
app.include_router(p_embeddings_api.router, prefix=API_V1_PREFIX)
app.include_router(p_collections_api.router, prefix=API_V1_PREFIX)
app.include_router(p_hybrid_search_api.router, prefix=API_V1_PREFIX)


@app.get("/")
async def root():
    return {"message": f"{APP_NAME} API", "version": APP_VERSION, "docs": "/docs"}


@app.get("/health")
async def health_check():
    db_ok = await check_db_connection()
    return {"status": "healthy" if db_ok else "unhealthy", "database": "ok" if db_ok else "down"}


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, reload=DEBUG)
```

### 4.9 `api/src/core/config.py`（Pydantic Settings）

```python
"""
data_hub 配置（Pydantic Settings）
环境变量来源：api/.env（参考 .env.example）
"""

from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.core.runtime_paths import (
    LOG_DIR, RUNTIME_CACHE_ROOT, RUNTIME_DATA_ROOT, RUNTIME_LOG_ROOT, TEMP_DIR,
)


def _split(value: str) -> List[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


class Settings(BaseSettings):
    """data_hub 全局配置。任何敏感字段缺失时显式抛错（fail-fast）。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # 应用
    APP_NAME: str = "lite_data_hub"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    HOST: str = "0.0.0.0"
    PORT: int = 8100
    API_V1_PREFIX: str = "/api/v1"
    API_LOG_MAX_LENGTH: int = 500

    # DB
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "data_hub"
    DB_PASSWORD: str = ""
    DB_NAME: str = "data_hub_db"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 3600
    DB_POOL_TIMEOUT: int = 30
    DB_ECHO: bool = False

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 2
    REDIS_PASSWORD: str | None = None
    REDIS_MAX_CONNECTIONS: int = 200

    # JWT
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 120
    JWT_REFRESH_THRESHOLD_MINUTES: int = 5

    # 鉴权白名单
    AUTH_EXEMPT_PATHS_RAW: str = Field(default="", alias="AUTH_EXEMPT_PATHS")
    SERVICE_TOKEN_PATHS_RAW: str = Field(default="", alias="SERVICE_TOKEN_PATHS")
    ROLE_USER_API_WHITELIST_RAW: str = Field(default="", alias="ROLE_USER_API_WHITELIST")

    # CORS
    CORS_ORIGINS_RAW: str = Field(
        default="http://localhost:9998,http://127.0.0.1:9998", alias="CORS_ORIGINS"
    )

    # S3 / MinIO
    S3_ENDPOINT: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_BUCKET: str = "data-hub-files"
    S3_REGION: str = "us-east-1"
    S3_SECURE: bool = False

    # Studio SDK
    LITE_LLM_STUDIO_BASE_URL: str = "http://localhost:8200"
    LITE_LLM_STUDIO_VK: str = ""
    LITE_LLM_STUDIO_TIMEOUT: int = 60
    LITE_LLM_STUDIO_MAX_RETRIES: int = 2

    # 向量库默认（兜底）
    MILVUS_HOST: str | None = None
    MILVUS_PORT: int | None = None
    MILVUS_USER: str | None = None
    MILVUS_PASSWORD: str | None = None
    MILVUS_DB_NAME: str | None = None
    MILVUS_INDEX_TYPE: str | None = None
    CHROMA_MODE: str | None = None
    CHROMA_DATA_PATH: str | None = None
    CHROMA_HOST: str | None = None
    CHROMA_PORT: int | None = None

    @property
    def DATABASE_URL(self) -> str:
        if self.DB_PASSWORD:
            return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        return f"postgresql+asyncpg://{self.DB_USER}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def AUTH_EXEMPT_PATHS(self) -> List[str]: return _split(self.AUTH_EXEMPT_PATHS_RAW)

    @property
    def SERVICE_TOKEN_PATHS(self) -> List[str]: return _split(self.SERVICE_TOKEN_PATHS_RAW)

    @property
    def ROLE_USER_API_WHITELIST(self) -> List[str]: return _split(self.ROLE_USER_API_WHITELIST_RAW)

    @property
    def CORS_ORIGINS(self) -> List[str]: return _split(self.CORS_ORIGINS_RAW)


settings = Settings()

# fail-fast 校验
if not settings.JWT_SECRET_KEY:
    raise RuntimeError("Missing JWT_SECRET_KEY in .env — refusing to start")
if not settings.LITE_LLM_STUDIO_VK:
    raise RuntimeError("Missing LITE_LLM_STUDIO_VK — embedding_proxy will not work")
if not settings.AUTH_EXEMPT_PATHS:
    raise RuntimeError("Missing AUTH_EXEMPT_PATHS in .env")

# 兼容模块级常量（旧引用）
APP_NAME = settings.APP_NAME
APP_VERSION = settings.APP_VERSION
DEBUG = settings.DEBUG
HOST = settings.HOST
PORT = settings.PORT
API_V1_PREFIX = settings.API_V1_PREFIX
CORS_ORIGINS = settings.CORS_ORIGINS
DATABASE_URL = settings.DATABASE_URL
DB_POOL_SIZE = settings.DB_POOL_SIZE
DB_MAX_OVERFLOW = settings.DB_MAX_OVERFLOW
DB_POOL_RECYCLE = settings.DB_POOL_RECYCLE
DB_POOL_TIMEOUT = settings.DB_POOL_TIMEOUT
DB_ECHO = settings.DB_ECHO
REDIS_HOST = settings.REDIS_HOST
REDIS_PORT = settings.REDIS_PORT
REDIS_DB = settings.REDIS_DB
REDIS_PASSWORD = settings.REDIS_PASSWORD
REDIS_MAX_CONNECTIONS = settings.REDIS_MAX_CONNECTIONS
JWT_SECRET_KEY = settings.JWT_SECRET_KEY
JWT_ALGORITHM = settings.JWT_ALGORITHM
JWT_EXPIRE_MINUTES = settings.JWT_EXPIRE_MINUTES
JWT_REFRESH_THRESHOLD_MINUTES = settings.JWT_REFRESH_THRESHOLD_MINUTES
AUTH_EXEMPT_PATHS = settings.AUTH_EXEMPT_PATHS
SERVICE_TOKEN_PATHS = settings.SERVICE_TOKEN_PATHS
ROLE_USER_API_WHITELIST = settings.ROLE_USER_API_WHITELIST
```

### 4.10 `api/src/core/database.py`

> 完全复用 rag_workbench `api/src/core/database.py`，仅 `DATABASE_URL` 来源换为 `src.core.config.settings.DATABASE_URL`。代码保持不变（异步引擎、`get_session()` 依赖、`init_db()`、`check_db_connection()`、`get_sync_db()`）。

### 4.11 `api/src/core/logging.py`

> 完全复用 rag_workbench `api/src/core/logging.py`，包括 `request_id_var: ContextVar`、`_RequestIdFilter`、`_AlignedFormatter`、`_ColorFormatter`、`configure_third_party_loggers()`、`setup_logger()`。**唯一修改**：`_build_file_handler()` 中文件名由 `rag_workbench.log` 改为 `lite_data_hub.log`。

### 4.12 `api/src/core/security.py`

> 完全复用 rag_workbench `api/src/core/security.py`：`hash_password` / `verify_password` / `create_access_token` / `decode_access_token` / `is_token_invalid`。

### 4.13 `api/src/core/auth_middleware.py`

```python
"""
data_hub 鉴权中间件
- /admin/* → Admin JWT（沿用 rag_workbench 逻辑）
- /ingest/* /loaders/* /chunkers/* /embeddings/* /collections/* → Service Token
- /auth/* /health /docs /openapi.json → 免鉴权
"""
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional
import fnmatch

from fastapi import Request
from fastapi.responses import JSONResponse
from jose import JWTError
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.cache import get_redis
from src.core.config import (
    API_V1_PREFIX, AUTH_EXEMPT_PATHS, ROLE_USER_API_WHITELIST, SERVICE_TOKEN_PATHS,
    JWT_EXPIRE_MINUTES, JWT_REFRESH_THRESHOLD_MINUTES,
)
from src.core.database import AsyncSessionLocal
from src.core.logging import setup_logger
from src.core.security import decode_access_token, create_access_token
from src.models.user import User
from src.models.service_token import ServiceToken
from src.services.common.base_service import SoftDeleteMixin

logger = setup_logger(__name__)


class AuthMiddleware(BaseHTTPMiddleware):
    """统一鉴权：根据路径决定走 Service Token 还是 JWT。"""

    def __init__(self, app: Callable):
        super().__init__(app)
        self.redis = get_redis()

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path
        if self._matches(path, AUTH_EXEMPT_PATHS):
            return await call_next(request)

        # Service Token 路径
        if self._matches(path, SERVICE_TOKEN_PATHS):
            resp = await self._verify_service_token(request)
            if resp:
                return resp
            return await call_next(request)

        # Admin JWT 路径
        return await self._verify_jwt(request, call_next)

    async def _verify_service_token(self, request: Request) -> Optional[JSONResponse]:
        """校验 X-Service-Token header；命中后写 request.state.service_token。"""
        token = request.headers.get("X-Service-Token", "").strip()
        if not token:
            return JSONResponse(status_code=401, content={"detail": "Missing X-Service-Token"})
        hashed = hashlib.sha256(token.encode("utf-8")).hexdigest()
        async with AsyncSessionLocal() as session:
            from sqlalchemy import select
            stmt = select(ServiceToken).where(ServiceToken.hashed_token == hashed)
            stmt = SoftDeleteMixin.filter_not_deleted(stmt, ServiceToken)
            result = await session.execute(stmt)
            st = result.scalar_one_or_none()
        if not st:
            return JSONResponse(status_code=401, content={"detail": "Invalid service token"})
        request.state.service_token = st
        return None

    async def _verify_jwt(self, request: Request, call_next: Callable):
        # 沿用 rag_workbench AuthMiddleware._verify_jwt 完整逻辑（略），含：
        # - Authorization: Bearer 解析
        # - JWT 解码 + Redis 校验
        # - 用户加载（SoftDelete 过滤）
        # - role=user 白名单
        # - 临近过期续签（HSET 单字段写入 user_key / token_key）
        ...

    async def _refresh_token_if_needed(self, user_id, token, payload):
        # 与 rag_workbench 一致，但 HSET 改为多次 `HSET key field value` 单字段调用
        ...

    @staticmethod
    def _matches(path: str, patterns) -> bool:
        for p in patterns:
            if any(ch in p for ch in ("*", "?", "[")):
                if fnmatch.fnmatch(path, p):
                    return True
            elif path.startswith(p):
                return True
        return False
```

### 4.14 `api/src/core/cache.py`

> 完全复用 rag_workbench `api/src/core/cache.py`。

### 4.15 `api/src/core/init_data.py`

```python
"""
启动时种子数据：
- 仅 seed loaders / chunkers / vector_databases / 默认 admin user
- 不再 seed llm/embedding/rerank（已迁出到 lite_llm_studio）
"""
from src.core.database import AsyncSessionLocal
from src.core.logging import setup_logger

logger = setup_logger(__name__)


async def seed_defaults() -> None:
    """以幂等方式写入 14 种 loader / 4 种 chunker / 3 种 vector_database 默认行。"""
    async with AsyncSessionLocal() as session:
        await _seed_loaders(session)
        await _seed_chunkers(session)
        await _seed_vector_databases(session)
        await _seed_admin_user(session)
        await session.commit()
    logger.info("[启动] seed_defaults 完成")


async def _seed_loaders(session): ...
async def _seed_chunkers(session): ...
async def _seed_vector_databases(session): ...
async def _seed_admin_user(session): ...
```

> 具体 seed 数据 SQL 见 `migrations/0002_seed_loaders_chunkers_vector_dbs.sql`，由 SQLModel 启动后 upsert 复用。

### 4.16 `api/src/core/runtime_paths.py`

> 复用 rag_workbench `api/src/core/runtime_paths.py`，仅修改：
> - `APP_NAME = "Lite Data Hub"`
> - `APP_SLUG = "lite-data-hub"`
> - 环境变量名：`RAGWB_DATA_DIR` → `LITEDH_DATA_DIR`，其余同名替换

### 4.17 `web/package.json`

```json
{
  "name": "lite-data-hub-web",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite --port 9998",
    "build": "vite build",
    "preview": "vite preview --port 9998",
    "lint": "eslint . --fix"
  },
  "dependencies": {
    "@vueuse/core": "^10.11.0",
    "axios": "^1.6.2",
    "class-variance-authority": "^0.7.0",
    "clsx": "^2.1.0",
    "lucide-vue-next": "^0.344.0",
    "pinia": "^3.0.4",
    "radix-vue": "^1.9.0",
    "tailwind-merge": "^2.2.0",
    "vue": "^3.5.0",
    "vue-router": "^4.3.0",
    "vue-virtual-scroller": "^2.0.0-beta.8"
  },
  "devDependencies": {
    "@eslint/js": "^9.15.0",
    "@types/node": "^20.11.0",
    "@vitejs/plugin-vue": "^5.0.0",
    "@vue/eslint-config-typescript": "^14.6.0",
    "autoprefixer": "^10.4.16",
    "eslint": "^9.15.0",
    "eslint-plugin-vue": "^9.28.0",
    "postcss": "^8.4.35",
    "tailwindcss": "^3.4.1",
    "typescript": "^5.4.0",
    "vite": "^5.1.0",
    "vue-tsc": "^2.0.0"
  }
}
```

### 4.18 `web/vite.config.ts`

```typescript
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import path from "node:path";

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
  },
  server: {
    port: 9998,
    proxy: {
      "/api": { target: "http://localhost:8100", changeOrigin: true },
    },
  },
});
```

### 4.19 `web/tailwind.config.js`

```javascript
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{vue,js,ts,jsx,tsx}"],
  theme: { extend: {} },
  plugins: [],
};
```

### 4.20 `web/postcss.config.js`

```javascript
export default {
  plugins: { tailwindcss: {}, autoprefixer: {} },
};
```

### 4.21 `web/tsconfig.json`

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "strict": true,
    "jsx": "preserve",
    "sourceMap": true,
    "resolveJsonModule": true,
    "esModuleInterop": true,
    "isolatedModules": true,
    "skipLibCheck": true,
    "baseUrl": ".",
    "paths": { "@/*": ["src/*"] },
    "types": ["vite/client", "node"]
  },
  "include": ["src/**/*.ts", "src/**/*.tsx", "src/**/*.vue", "src/env.d.ts"]
}
```

### 4.22 `web/index.html`

```html
<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Lite Data Hub</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
```

### 4.23 `web/src/main.ts`

```typescript
import { createApp } from "vue";
import { createPinia } from "pinia";
import App from "./App.vue";
import router from "./router";
import "./styles/main.css";

const app = createApp(App);
app.use(createPinia());
app.use(router);
app.mount("#app");
```

### 4.24 `web/src/router/index.ts`

```typescript
import { createRouter, createWebHistory, RouteRecordRaw } from "vue-router";

const routes: RouteRecordRaw[] = [
  { path: "/login", component: () => import("@/pages/auth/Login.vue") },
  {
    path: "/",
    redirect: "/admin/loaders",
    component: () => import("@/components/layouts/MainLayout.vue"),
    children: [
      // admin
      { path: "admin/loaders", component: () => import("@/pages/admin/Loaders.vue") },
      { path: "admin/chunkers", component: () => import("@/pages/admin/ChunkingStrategies.vue") },
      { path: "admin/vector-databases", component: () => import("@/pages/admin/VectorDatabases.vue") },
      { path: "admin/service-tokens", component: () => import("@/pages/admin/ServiceTokens.vue") },
      // pipeline (调试 / 试运行)
      { path: "pipeline/load", component: () => import("@/pages/pipeline/DocumentLoad.vue") },
      { path: "pipeline/chunk", component: () => import("@/pages/pipeline/DocumentChunk.vue") },
      { path: "pipeline/embed", component: () => import("@/pages/pipeline/DocumentEmbed.vue") },
      { path: "pipeline/vector-store", component: () => import("@/pages/pipeline/VectorStore.vue") },
      { path: "pipeline/collection-func", component: () => import("@/pages/pipeline/CollectionFunc.vue") },
      // resource
      { path: "resource/loaded", component: () => import("@/pages/resource/LoadedDocuments.vue") },
      { path: "resource/chunked", component: () => import("@/pages/resource/ChunkedDocuments.vue") },
      { path: "resource/embedded", component: () => import("@/pages/resource/EmbeddedDocuments.vue") },
      { path: "resource/collections", component: () => import("@/pages/resource/CollectionManage.vue") },
      { path: "resource/vector-stores", component: () => import("@/pages/resource/VectorStores.vue") },
      // ingest (job)
      { path: "ingest/jobs", component: () => import("@/pages/ingest/IngestionJobs.vue") },
    ],
  },
];

export default createRouter({ history: createWebHistory(), routes });
```

### 4.25 `web/src/services/axios.ts`

> 完全复用 rag_workbench `web/src/services/axios.ts`，仅 base URL 默认值改为 `/api/v1`（保留 token 拦截器、401 重定向、`X-Access-Token` 续签写回）。

---

## 5. Models（完整 SQLModel）

### 5.1 搬迁模型

> 以下 5 个模型从 rag_workbench 整体复制，不修改字段（兼容现有 SQL）。

- `models/user.py` ← `api/src/models/user.py`（管理员账户）
- `models/document_loader.py` ← `api/src/models/document_loader.py`
- `models/chunking_strategy.py` ← `api/src/models/chunking_strategy.py`
- `models/vector_database.py` ← `api/src/models/vector_database.py`
- `models/collection_metadata.py` ← `api/src/models/collection_metadata.py`

### 5.2 新增模型

#### `models/data_hub_file.py`

```python
"""DataHubFile：上传后的原始文件元数据；正文落 MinIO/S3。"""
from datetime import datetime
from typing import Optional
from sqlalchemy import BigInteger, Boolean, Column, Integer, TIMESTAMP, UniqueConstraint, func
from sqlmodel import Field, SQLModel, Text


class DataHubFile(SQLModel, table=True):
    __tablename__ = "data_hub_files"
    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    storage_key: str = Field(max_length=512, description="MinIO/S3 对象键", index=True, unique=True)
    original_name: str = Field(max_length=255, description="上传时的原始文件名")
    mime: Optional[str] = Field(default=None, max_length=128)
    sha256: str = Field(max_length=64, description="内容 SHA256（用于去重）", index=True)
    size_bytes: int = Field(sa_column=Column(BigInteger, nullable=False))
    uploaded_by: Optional[int] = Field(default=None, description="user_id 或 service_token_id")
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    __table_args__ = (UniqueConstraint("sha256", name="uk_file_sha256"),)
```

#### `models/data_hub_document.py`

```python
"""DataHubDocument：一次 ingest 写入到指定 collection 的文档实体。"""
from datetime import datetime
from typing import Any, Dict, Optional
from sqlalchemy import BigInteger, Boolean, Column, Integer, TIMESTAMP, func
from sqlmodel import JSON, Field, SQLModel


class DataHubDocument(SQLModel, table=True):
    __tablename__ = "data_hub_documents"
    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    file_id: int = Field(sa_column=Column(BigInteger, nullable=False), index=True)
    collection_id: int = Field(sa_column=Column(BigInteger, nullable=False), index=True)
    loader_code: str = Field(max_length=100, description="loader_id（来自 document_loaders.loader_code）")
    status: str = Field(default="pending", max_length=24, description="pending|parsed|chunked|embedded|upserted|done|failed")
    raw_meta: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    page_count: Optional[int] = Field(default=None)
    chunk_count: Optional[int] = Field(default=None)
    error_message: Optional[str] = Field(default=None, max_length=2000)
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(),
                         onupdate=func.current_timestamp(), nullable=False),
    )
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
```

#### `models/data_hub_chunk.py`

```python
"""DataHubChunk：切块后的 chunk 实体，是否进入向量库取决于 vector_id 是否为空。"""
from datetime import datetime
from typing import Any, Dict, Optional
from sqlalchemy import BigInteger, Boolean, Column, Integer, TIMESTAMP, func
from sqlmodel import JSON, Field, SQLModel, Text


class DataHubChunk(SQLModel, table=True):
    __tablename__ = "data_hub_chunks"
    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    document_id: int = Field(sa_column=Column(BigInteger, nullable=False), index=True)
    collection_id: int = Field(sa_column=Column(BigInteger, nullable=False), index=True)
    ordinal: int = Field(sa_column=Column(Integer, nullable=False), description="同 document 内顺序")
    text: str = Field(sa_column=Column(Text, nullable=False))
    word_count: int = Field(default=0)
    chunk_metadata: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    vector_id: Optional[str] = Field(default=None, max_length=128, description="向量库内对应 ID", index=True)
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
```

#### `models/data_hub_ingestion_job.py`

```python
"""DataHubIngestionJob：状态机持久化；支持断点续跑、进度查询。"""
from datetime import datetime
from typing import Any, Dict, Optional
from sqlalchemy import BigInteger, Boolean, Column, Integer, TIMESTAMP, func
from sqlmodel import JSON, Field, SQLModel, Text


class DataHubIngestionJob(SQLModel, table=True):
    __tablename__ = "data_hub_ingestion_jobs"
    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    idempotency_key: Optional[str] = Field(default=None, max_length=128, index=True, unique=True)
    collection_id: int = Field(sa_column=Column(BigInteger, nullable=False), index=True)
    document_id: Optional[int] = Field(default=None, sa_column=Column(BigInteger), index=True)
    file_id: Optional[int] = Field(default=None, sa_column=Column(BigInteger))
    loader_code: str = Field(max_length=100)
    chunker_code: str = Field(max_length=50)
    phase: str = Field(default="PENDING", max_length=24,
                       description="PENDING|PARSED|CHUNKED|EMBEDDED|UPSERTED|DONE|FAILED")
    progress: int = Field(default=0, description="0-100")
    parsed_count: int = Field(default=0)
    chunked_count: int = Field(default=0)
    embedded_count: int = Field(default=0)
    upserted_count: int = Field(default=0)
    error: Optional[str] = Field(default=None, sa_column=Column(Text))
    context: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False),
                                    description="断点续跑所需的中间状态（cursor / chunk batch index）")
    started_at: Optional[datetime] = Field(default=None, sa_column=Column(TIMESTAMP))
    finished_at: Optional[datetime] = Field(default=None, sa_column=Column(TIMESTAMP))
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
```

#### `models/service_token.py`

```python
"""ServiceToken：用于 data_hub /v1/* 接口的服务间凭据。"""
from datetime import datetime
from typing import Any, List, Optional
from sqlalchemy import BigInteger, Boolean, Column, Integer, TIMESTAMP, UniqueConstraint, func
from sqlmodel import JSON, Field, SQLModel


class ServiceToken(SQLModel, table=True):
    __tablename__ = "service_tokens"
    id: Optional[int] = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    name: str = Field(max_length=128, description="人类可读的标识")
    hashed_token: str = Field(max_length=64, description="SHA256(token)", index=True, unique=True)
    allowed_collections: List[int] = Field(default_factory=list, sa_column=Column(JSON, nullable=False),
                                           description="允许访问的 collection_id 列表；空数组=不限")
    scopes: List[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False),
                              description="ingest / parse / chunk / embed / upsert / search 子集")
    last_used_at: Optional[datetime] = Field(default=None, sa_column=Column(TIMESTAMP))
    expires_at: Optional[datetime] = Field(default=None, sa_column=Column(TIMESTAMP))
    created_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    __table_args__ = (UniqueConstraint("hashed_token", name="uk_service_token_hash"),)
```

---

## 6. Schemas（Pydantic v2）

> 所有 schema 使用 Pydantic v2 风格（`model_config`、`Field` 默认值、类型严格）。文件均位于 `api/src/schemas/`。

### 6.1 `common/`

- `document_dto.py`（搬迁）
  ```python
  from typing import Any, Dict
  from pydantic import BaseModel, Field

  class Document(BaseModel):
      """与 rag_workbench DTO 完全一致：page_content + metadata。"""
      page_content: str
      metadata: Dict[str, Any] = Field(default_factory=dict)
  ```
- `pagination.py`：`PaginationInfo(page, page_size, total, total_pages)`
- `errors.py`：`ErrorResponse(code: str, message: str, request_id: str | None = None)`

### 6.2 `auth.py`

```python
from pydantic import BaseModel, Field

class LoginRequest(BaseModel):
    account: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # 秒
    role: str
```

### 6.3 `ingest/`

#### `ingest/upload.py`

```python
from typing import Optional
from pydantic import BaseModel, Field

class IngestUploadRequest(BaseModel):
    """multipart form 部分；文件通过 UploadFile 单独传。"""
    collection_id: int
    loader_code: str = Field(description="document_loaders.loader_code")
    chunker_code: str = Field(description="chunking_strategies.strategy_code")
    chunker_params: dict = Field(default_factory=dict)
    embedding_model: str = Field(description="lite_llm_studio 已配置的 embedding model id")
    idempotency_key: Optional[str] = Field(default=None, max_length=128)

class IngestUploadResponse(BaseModel):
    job_id: int
    document_id: Optional[int] = None
    file_id: int
    phase: str
```

#### `ingest/job.py`

```python
from datetime import datetime
from typing import Optional
from pydantic import BaseModel

class IngestionJobInfo(BaseModel):
    id: int
    collection_id: int
    document_id: Optional[int]
    file_id: Optional[int]
    loader_code: str
    chunker_code: str
    phase: str
    progress: int
    parsed_count: int
    chunked_count: int
    embedded_count: int
    upserted_count: int
    error: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    created_at: datetime

class IngestionJobListResponse(BaseModel):
    items: list[IngestionJobInfo]
    total: int
    page: int
    page_size: int
```

### 6.4 `primitives/`

#### `primitives/parse.py`

```python
from typing import Optional
from pydantic import BaseModel
from src.schemas.common.document_dto import Document

class ParseRequest(BaseModel):
    """通过 file_id 引用已上传文件，或直接 multipart 上传。"""
    file_id: Optional[int] = None
    loader_code: str
    loader_params: dict = {}

class ParseResponse(BaseModel):
    documents: list[Document]
    file_id: int
```

#### `primitives/chunk.py`

```python
from pydantic import BaseModel
from src.schemas.common.document_dto import Document

class ChunkRequest(BaseModel):
    documents: list[Document]
    chunker_code: str  # simple|layered|semantic|no_chunk
    chunker_params: dict = {}

class ChunkResponse(BaseModel):
    chunks: list[Document]
```

#### `primitives/embed.py`

```python
from typing import List
from pydantic import BaseModel

class EmbedRequest(BaseModel):
    embedding_model: str
    inputs: List[str]

class EmbedResponse(BaseModel):
    vectors: List[List[float]]
    dimension: int
    prompt_tokens: int
```

#### `primitives/upsert.py`

```python
from typing import Any, Dict, List
from pydantic import BaseModel

class UpsertItem(BaseModel):
    vector: List[float]
    text: str
    metadata: Dict[str, Any] = {}

class UpsertRequest(BaseModel):
    items: List[UpsertItem]
    document_id: int | None = None

class UpsertResponse(BaseModel):
    inserted: int
    vector_ids: List[str]
```

#### `primitives/search.py`

```python
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class SearchRequest(BaseModel):
    query_vector: List[float]
    top_k: int = 10
    filter_expr: Optional[str] = None
    output_fields: Optional[List[str]] = None

class SearchHit(BaseModel):
    id: str
    text: str
    score: float
    rank: int
    metadata: Dict[str, Any] = {}

class SearchResponse(BaseModel):
    hits: List[SearchHit]
    total: int
```

#### `primitives/hybrid_search.py`

```python
from typing import List, Optional
from pydantic import BaseModel
from src.schemas.primitives.search import SearchHit

class HybridSearchRequest(BaseModel):
    query_text: str
    query_vector: List[float]
    top_k: int = 10
    rrf_k: int = 60
    filter_expr: Optional[str] = None

class HybridSearchResponse(BaseModel):
    hits: List[SearchHit]
    total: int
    dense_count: int
    sparse_count: int
```

### 6.5 `resource/`

#### `resource/collection.py`

```python
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class CollectionCreate(BaseModel):
    provider: str
    vector_db_name: str
    collection_name: str
    dimension: int
    embedding_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    embedding_model_name: Optional[str] = None
    metric_type: str = "COSINE"
    extra_fields: List[Dict[str, Any]] = []

class CollectionInfo(BaseModel):
    id: Optional[int]
    provider: str
    vector_db_name: str
    collection_name: str
    dimension: int
    metric_type: Optional[str] = None
    row_count: Optional[int] = None
    embedding_model: Optional[str] = None
    metadata: Dict[str, Any] = {}

class CollectionListResponse(BaseModel):
    items: List[CollectionInfo]
    total: int
    page: int
    page_size: int
```

#### `resource/document.py`

```python
from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel

class DocumentInfo(BaseModel):
    id: int
    file_id: int
    collection_id: int
    loader_code: str
    status: str
    page_count: Optional[int]
    chunk_count: Optional[int]
    raw_meta: Dict[str, Any]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime

class DocumentListResponse(BaseModel):
    items: list[DocumentInfo]
    total: int
    page: int
    page_size: int
```

#### `resource/chunk.py`

```python
from typing import Any, Dict, Optional
from pydantic import BaseModel

class ChunkInfo(BaseModel):
    id: int
    document_id: int
    collection_id: int
    ordinal: int
    text: str
    word_count: int
    metadata: Dict[str, Any]
    vector_id: Optional[str]

class ChunkListResponse(BaseModel):
    items: list[ChunkInfo]
    total: int
    page: int
    page_size: int
```

### 6.6 `admin/`

#### `admin/loader.py`（搬迁）

```python
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class DocumentLoaderCreate(BaseModel):
    loader_code: str
    display_name: str
    description: Optional[str] = None
    class_path: str
    is_enable: bool = True
    parameters: Optional[List[Dict[str, Any]]] = None

class DocumentLoaderUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    class_path: Optional[str] = None
    is_enable: Optional[bool] = None
    parameters: Optional[List[Dict[str, Any]]] = None
```

#### `admin/chunker.py`（搬迁）

```python
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class ChunkingStrategyCreate(BaseModel):
    strategy_code: str
    category: Optional[str] = None
    display_name: str
    icon: Optional[str] = None
    description: Optional[str] = None
    use_cases: Optional[List[str]] = None
    class_path: Optional[str] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    is_enable: bool = True

class ChunkingStrategyUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    is_enable: Optional[bool] = None
```

#### `admin/vector_database.py`（搬迁）

```python
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class VectorDatabaseCreate(BaseModel):
    provider: str
    provider_display_name: str
    vector_db_name: str
    vector_db_display_name: str
    description: Optional[str] = None
    is_local: bool = True
    parameters: List[Dict[str, Any]] = []
    enable: bool = True

class VectorDatabaseUpdate(BaseModel):
    provider_display_name: Optional[str] = None
    vector_db_display_name: Optional[str] = None
    description: Optional[str] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    enable: Optional[bool] = None
```

#### `admin/service_token.py`

```python
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

class ServiceTokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    allowed_collections: List[int] = []
    scopes: List[str] = Field(default_factory=lambda: ["ingest", "parse", "chunk", "embed", "upsert", "search"])
    expires_at: Optional[datetime] = None

class ServiceTokenCreateResponse(BaseModel):
    id: int
    name: str
    token: str  # 明文，仅本次返回
    expires_at: Optional[datetime]

class ServiceTokenInfo(BaseModel):
    id: int
    name: str
    allowed_collections: List[int]
    scopes: List[str]
    last_used_at: Optional[datetime]
    expires_at: Optional[datetime]
    created_at: datetime
```

---

## 7. Services（接口骨架）

> 约定：每个 service 类继承 `BaseService`（来自 `services/common/base_service.py`，搬迁自 rag_workbench）；DB I/O 全部 `async`；factory 使用延迟初始化 + 实例缓存（与 rag_workbench 一致）。

### 7.1 `loaders/`

#### `loaders/factory/base.py`

> **完整搬迁**自 `api/src/services/pipeline/engine/loaders/base.py`，无字段改动。`BaseLoader` 接口：`load(file_path, **kwargs) -> List[Document]` + 抽象 `_load_impl`。

#### `loaders/factory/factory.py`

```python
"""LoaderFactory：延迟注册 14 种 loader，按 loader_code 实例化。"""
from typing import Any, Dict, List, Optional, Type, Union
from src.schemas.primitives.parse import ParseRequest  # 仅类型提示
from .base import BaseLoader

class LoaderFactory:
    _loader_registry: Optional[Dict[str, Type[BaseLoader]]] = None

    @classmethod
    def _init_registry(cls) -> None:
        """延迟导入 + 注册 14 种 loader（与 rag_workbench LoaderFactory 注册表一致）。"""
        ...

    @classmethod
    def create(cls, loader_id: str, loader_config) -> BaseLoader:
        """按 loader_id 创建实例，检查 is_enable。"""
        ...

    @classmethod
    def list_loaders(cls) -> List[str]: ...

    @classmethod
    def is_registered(cls, loader_id: str) -> bool: ...

    @classmethod
    def get_loaders_for_extension(cls, ext: str) -> List[str]: ...
```

> **搬迁来源**：`api/src/services/pipeline/engine/loaders/factory.py`。注册表照搬。

#### `loaders/strategies/*.py`（14 个）

| 文件 | 类名 | 来源 |
|---|---|---|
| `csv_loader.py` | `CSVLoader(BaseLoader)` | `…/strategies/langchain/csv_loader.py` |
| `docx2txt_loader.py` | `Docx2txtLoader(BaseLoader)` | `…/strategies/langchain/docx2txt_loader.py` |
| `json_loader.py` | `JSONLoader(BaseLoader)` | `…/strategies/langchain/json_loader.py` |
| `jsonl_loader.py` | `JSONLLoader(BaseLoader)` | `…/strategies/langchain/jsonl_loader.py` |
| `pymupdf_loader.py` | `PyMuPDFLoader(BaseLoader)` | `…/strategies/langchain/pymupdf_loader.py` |
| `text_loader.py` | `TextLoader(BaseLoader)` | `…/strategies/langchain/text_loader.py` |
| `toml_loader.py` | `TOMLLoader(BaseLoader)` | `…/strategies/langchain/toml_loader.py` |
| `unstructured_excel_loader.py` | `UnstructuredExcelLoader(BaseLoader)` | `…/strategies/langchain/unstructured_excel_loader.py` |
| `unstructured_markdown_loader.py` | `UnstructuredMarkdownLoader(BaseLoader)` | `…/strategies/langchain/unstructured_markdown_loader.py` |
| `unstructured_pdf_loader.py` | `UnstructuredPDFLoader(BaseLoader)` | `…/strategies/langchain/unstructured_pdf_loader.py` |
| `unstructured_pptx_loader.py` | `UnstructuredPowerPointLoader(BaseLoader)` | `…/strategies/langchain/unstructured_pptx_loader.py` |
| `unstructured_rtf_loader.py` | `UnstructuredRTFLoader(BaseLoader)` | `…/strategies/langchain/unstructured_rtf_loader.py` |
| `unstructured_word_loader.py` | `UnstructuredWordDocumentLoader(BaseLoader)` | `…/strategies/langchain/unstructured_word_loader.py` |
| `unstructured_xml_loader.py` | `UnstructuredXMLLoader(BaseLoader)` | `…/strategies/langchain/unstructured_xml_loader.py` |
| `pymupdf4llm_loader.py` | `PyMuPDF4LLMLoader(BaseLoader)` | `…/strategies/others/pymupdf4llm_loader.py` |

> 14 个 strategy 文件**整体搬迁**，无字段调整。每个文件实现 `_load_impl(self, file_path: str, **kwargs) -> List[Document]` + `classmethod file_types() -> List[str]`。

### 7.2 `chunkers/`

#### `chunkers/factory/base.py`

> **完整搬迁**自 `api/src/services/pipeline/engine/chunks/base.py`。`BaseChunkStrategy` 接口：`chunk(documents, params) -> List[Document]` + 抽象 `_chunk_impl`。

#### `chunkers/factory/factory.py`

```python
"""ChunkerFactory：仅注册 4 种 built-in 策略。"""
from typing import Dict, Optional, Type
from .base import BaseChunkStrategy

class ChunkerFactory:
    _registry: Optional[Dict[str, Type[BaseChunkStrategy]]] = None

    @classmethod
    def _init_registry(cls):
        from src.services.chunkers.strategies.simple_chunk import SimpleChunkStrategy
        from src.services.chunkers.strategies.layered_chunk import LayeredChunkStrategy
        from src.services.chunkers.strategies.semantic_chunk import SemanticChunkStrategy
        from src.services.chunkers.strategies.no_chunk import NoChunkStrategy
        cls._registry = {
            "simple": SimpleChunkStrategy,
            "layered": LayeredChunkStrategy,
            "semantic": SemanticChunkStrategy,
            "no_chunk": NoChunkStrategy,
        }

    @classmethod
    def create(cls, code: str, config: dict) -> BaseChunkStrategy:
        """按 strategy_code 实例化（不缓存：每次 ingest 独占）。"""
        ...

    @classmethod
    def list_strategies(cls) -> list[str]: ...
```

> **搬迁来源**：`api/src/services/pipeline/engine/chunks/factory.py`，**剔除**所有 advanced 策略（仅保留 4 种 built-in）。

#### `chunkers/strategies/*.py`

| 文件 | 类名 | 来源 | 改造点 |
|---|---|---|---|
| `simple_chunk.py` | `SimpleChunkStrategy(BaseChunkStrategy)` | `…/chunks/strategies/simple_chunk.py` | 无 |
| `layered_chunk.py` | `LayeredChunkStrategy(BaseChunkStrategy)` | `…/chunks/strategies/layered_chunk.py` | 无 |
| `semantic_chunk.py` | `SemanticChunkStrategy(BaseChunkStrategy)` | `…/chunks/strategies/semantic_chunk.py` | embed 调用改走 `embedding_proxy_service.embed(...)`，不再直接 import HF/Alibaba/ZhipuAI strategy |
| `no_chunk.py` | `NoChunkStrategy(BaseChunkStrategy)` | `…/chunks/strategies/no_chunk.py` | 无 |

### 7.3 `vector_stores/`

#### `vector_stores/factory/base.py`

> **完整搬迁**自 `api/src/services/pipeline/engine/vector_store/base.py`，含 `RESERVED_FIELD_NAMES`、`flatten_metadata`、`VectorDataQueryResult`、`VectorDataListResponse`、`VectorSearchResult`、`VectorSearchResponse`、`BaseVectorStoreStrategy` 抽象接口（`batch_insert_vectors` / `query_vectors` / `get_vector_by_id` / `delete_vectors` / `flush` / `similarity_search`）。

#### `vector_stores/factory/factory.py`

```python
"""VectorStoreStrategyFactory：按 provider 路由到具体 driver。"""
from typing import Any, Dict, Optional, Type
from .base import BaseVectorStoreStrategy

class VectorStoreStrategyFactory:
    _registry: Optional[Dict[str, Type[BaseVectorStoreStrategy]]] = None
    _cache: Dict[str, BaseVectorStoreStrategy] = {}

    @classmethod
    def _init_registry(cls):
        from src.services.vector_stores.strategies.milvus import MilvusVectorStore
        from src.services.vector_stores.strategies.chroma import ChromaVectorStore
        from src.services.vector_stores.strategies.dashvector import DashVectorStore
        cls._registry = {
            "milvus": MilvusVectorStore,
            "chroma": ChromaVectorStore,
            "dashvector": DashVectorStore,
        }

    @classmethod
    def get_or_create(cls, provider: str, provider_config: Dict[str, Any]) -> BaseVectorStoreStrategy:
        """实例缓存：相同 provider+config_hash 复用同一连接。"""
        ...
```

> **搬迁来源**：`api/src/services/pipeline/engine/vector_store/factory.py`。

#### `vector_stores/strategies/*.py`

| 文件 | 类名 | 来源 |
|---|---|---|
| `milvus.py` | `MilvusVectorStore(BaseVectorStoreStrategy)` | `…/vector_store/strategies/milvus_standalone.py` |
| `chroma.py` | `ChromaVectorStore(BaseVectorStoreStrategy)` | `…/vector_store/strategies/chroma.py` |
| `dashvector.py` | `DashVectorStore(BaseVectorStoreStrategy)` | `…/vector_store/strategies/dashvector.py` |

> 三个策略**整体搬迁**。无字段改造（接口已对齐 data_hub primitives 需求）。

### 7.4 `collections/`

#### `collections/factory/base.py`

> **完整搬迁**自 `api/src/services/pipeline/engine/collection/base.py`。`BaseCollectionStrategy` 接口：`list_collections` / `create_collection` / `delete_collection` / `get_collection` / `check_connection`。

#### `collections/factory/factory.py`

```python
"""CollectionStrategyFactory：按 provider 选择 driver；实例缓存。"""
from typing import Any, Dict, Optional, Type
from .base import BaseCollectionStrategy

class CollectionStrategyFactory:
    _registry: Optional[Dict[str, Type[BaseCollectionStrategy]]] = None
    _cache: Dict[str, BaseCollectionStrategy] = {}

    @classmethod
    def _init_registry(cls):
        from src.services.collections.strategies.milvus import MilvusCollectionStrategy
        from src.services.collections.strategies.chroma import ChromaCollectionStrategy
        from src.services.collections.strategies.dashvector import DashVectorCollectionStrategy
        cls._registry = {
            "milvus": MilvusCollectionStrategy,
            "chroma": ChromaCollectionStrategy,
            "dashvector": DashVectorCollectionStrategy,
        }

    @classmethod
    def get_or_create(cls, provider: str, provider_config: Dict[str, Any]) -> BaseCollectionStrategy: ...
```

> **搬迁来源**：`api/src/services/pipeline/engine/collection/factory.py`。

#### `collections/strategies/*.py`

| 文件 | 类名 | 来源 |
|---|---|---|
| `milvus.py` | `MilvusCollectionStrategy(BaseCollectionStrategy)` | `…/collection/strategies/milvus_standalone.py` |
| `chroma.py` | `ChromaCollectionStrategy(BaseCollectionStrategy)` | `…/collection/strategies/chroma.py` |
| `dashvector.py` | `DashVectorCollectionStrategy(BaseCollectionStrategy)` | `…/collection/strategies/dashvector.py` |

### 7.5 `embedding_proxy/embedding_proxy_service.py`（NEW）

```python
"""
EmbeddingProxyService
- 薄包装 lite_llm_studio_sdk，统一注入 Service-side VK
- 暴露给：semantic chunker / ingest_orchestrator / /v1/embeddings/embed
- 单例：避免每次构造 SDK client
"""
from functools import lru_cache
from typing import List
from contextvars import copy_context

from lite_llm_studio_sdk import StudioClient

from src.core.config import (
    LITE_LLM_STUDIO_BASE_URL, LITE_LLM_STUDIO_VK,
    LITE_LLM_STUDIO_TIMEOUT, LITE_LLM_STUDIO_MAX_RETRIES,
)
from src.core.logging import setup_logger, request_id_var

logger = setup_logger(__name__)


@lru_cache(maxsize=1)
def _client() -> StudioClient:
    """单例 StudioClient；底层连接池由 SDK 维护。"""
    return StudioClient(
        base_url=LITE_LLM_STUDIO_BASE_URL,
        api_key=LITE_LLM_STUDIO_VK,
        timeout=LITE_LLM_STUDIO_TIMEOUT,
        max_retries=LITE_LLM_STUDIO_MAX_RETRIES,
    )


class EmbeddingProxyService:
    """对外只暴露 embed 一个方法。"""

    async def embed(self, model: str, inputs: List[str]) -> tuple[List[List[float]], int, int]:
        """
        调 studio /v1/embeddings 取向量。

        Args:
            model: studio 已配置的 embedding model id（如 bge-m3）
            inputs: 待编码文本列表

        Returns:
            (vectors, dimension, prompt_tokens)
        """
        # 透传 request_id 到下游 SDK
        headers = {"X-Request-Id": request_id_var.get()}
        resp = await _client().embeddings.acreate(model=model, input=inputs, extra_headers=headers)
        vectors = [d.embedding for d in resp.data]
        return vectors, len(vectors[0]) if vectors else 0, resp.usage.prompt_tokens
```

### 7.6 `ingest/ingest_orchestrator.py`（NEW）

```python
"""
IngestOrchestrator
- 状态机：PENDING → PARSED → CHUNKED → EMBEDDED → UPSERTED → DONE
- 任意阶段失败：phase=FAILED，error 落库；保留 context 供 resume() 重入
- 异步执行：FastAPI background task 启动；不阻塞 API 响应

流程见 §12。
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.models.data_hub_ingestion_job import DataHubIngestionJob

logger = setup_logger(__name__)


class IngestOrchestrator:
    """单一文档 ingest 编排器；状态全部落 DataHubIngestionJob。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def start(self, *, file_id: int, collection_id: int, loader_code: str,
                    chunker_code: str, chunker_params: dict, embedding_model: str,
                    idempotency_key: Optional[str] = None) -> DataHubIngestionJob:
        """创建 job，状态置 PENDING；返回 job_id 以便 caller 立即响应。"""
        ...

    async def run(self, job_id: int) -> None:
        """顺序执行 parse → chunk → embed → upsert → done。失败时落 phase=FAILED + error。"""
        ...

    async def resume(self, job_id: int) -> None:
        """从 job.context 恢复中间状态，重入未完成的 phase。"""
        ...

    async def _phase_parse(self, job: DataHubIngestionJob) -> None: ...
    async def _phase_chunk(self, job: DataHubIngestionJob) -> None: ...
    async def _phase_embed(self, job: DataHubIngestionJob) -> None: ...
    async def _phase_upsert(self, job: DataHubIngestionJob) -> None: ...
    async def _mark_failed(self, job: DataHubIngestionJob, err: Exception) -> None: ...
```

### 7.7 `ingest/job_service.py`（NEW）

```python
"""IngestionJob CRUD：分页查询、详情、取消、重跑。"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.data_hub_ingestion_job import DataHubIngestionJob


class JobService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_jobs(self, *, collection_id: Optional[int] = None,
                        phase: Optional[str] = None, page: int = 1, page_size: int = 20): ...

    async def get_job(self, job_id: int) -> Optional[DataHubIngestionJob]: ...

    async def find_by_idempotency_key(self, key: str) -> Optional[DataHubIngestionJob]: ...

    async def cancel(self, job_id: int) -> bool: ...

    async def soft_delete(self, job_id: int) -> bool: ...
```

### 7.8 `ingest/file_storage.py`（NEW）

```python
"""MinIO/S3 文件存储抽象。"""
from typing import BinaryIO

class FileStorage:
    """统一 put / get / delete / ensure_bucket。"""

    async def ensure_bucket(self) -> None: ...
    async def put(self, key: str, fp: BinaryIO, content_type: str | None = None) -> str: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    async def presigned_get_url(self, key: str, expires: int = 3600) -> str: ...
```

### 7.9 `resource/`

#### `resource/collection_service.py`

```python
"""
Collection 资源管理（搬迁 + 合并）
搬迁来源：
- api/src/services/resource/collection_manage_service.py
- api/src/services/resource/collection_metadata_service.py
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.schemas.resource.collection import CollectionCreate, CollectionInfo, CollectionListResponse


class CollectionService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_collections(self, *, page: int = 1, page_size: int = 20,
                               provider: Optional[str] = None) -> CollectionListResponse: ...

    async def get_collection(self, collection_id: int) -> Optional[CollectionInfo]: ...

    async def create_collection(self, data: CollectionCreate) -> CollectionInfo:
        """1) 写 vector_database driver 创建物理 collection；2) 落 collection_metadata。"""
        ...

    async def delete_collection(self, collection_id: int) -> bool:
        """事务：先调 driver.delete → 再删 metadata + cascading documents/chunks（soft delete）。"""
        ...
```

#### `resource/document_service.py`（NEW，替代 loaded_document_service.py）

```python
"""
DataHubDocument 管理
- 列表 / 详情 / 软删除
- 删除时级联：DataHubChunk + 向量库 vector_id（batch delete）+ 文件未被其他 doc 引用则一并删
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.schemas.resource.document import DocumentInfo, DocumentListResponse


class DocumentService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_documents(self, *, collection_id: int,
                             page: int = 1, page_size: int = 20,
                             search: Optional[str] = None) -> DocumentListResponse: ...

    async def get_document(self, document_id: int) -> Optional[DocumentInfo]: ...

    async def delete_document(self, document_id: int) -> bool:
        """级联删 chunks + 向量库；详见 §12.7 删除事务。"""
        ...

    async def get_document_file_stream(self, document_id: int):
        """通过 file_id → MinIO 获取原始文件流（用于下载/预览）。"""
        ...
```

#### `resource/chunk_service.py`（NEW，替代 chunked_document_service.py）

```python
"""DataHubChunk 浏览：按 document 列表 / 详情；不支持外部修改（chunks 由 ingest 写入）。"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.schemas.resource.chunk import ChunkInfo, ChunkListResponse


class ChunkService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_chunks(self, *, document_id: int, page: int = 1, page_size: int = 50) -> ChunkListResponse: ...

    async def get_chunk(self, chunk_id: int) -> Optional[ChunkInfo]: ...
```

#### `resource/file_service.py`（NEW）

```python
"""DataHubFile：去重上传 + 元数据查询。"""
from sqlalchemy.ext.asyncio import AsyncSession
from typing import BinaryIO

from src.models.data_hub_file import DataHubFile


class FileService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def upload(self, fp: BinaryIO, original_name: str, mime: str | None) -> DataHubFile:
        """计算 sha256，若已存在则复用；否则写入 MinIO + 落 DataHubFile。"""
        ...

    async def get_file(self, file_id: int) -> DataHubFile | None: ...

    async def delete_file_if_orphan(self, file_id: int) -> bool:
        """无 document 引用时硬删 MinIO 对象 + 软删 DataHubFile。"""
        ...
```

#### `resource/loader_admin_service.py`

> **搬迁**自 `api/src/services/configuration/document_loaders_service.py`。方法保持：`get_document_loaders_paginated`、`get_document_loaders_grouped`、`create_document_loader`、`update_document_loader`、`delete_document_loader`。

#### `resource/chunker_admin_service.py`

> **搬迁**自 `api/src/services/configuration/chunk_strategy_service.py`。方法保持：`get_strategies_paginated`、`get_strategies_grouped`、`create_strategy`、`update_strategy`、`delete_strategy`。**改造点**：写入 / 校验仅允许 `strategy_code` ∈ {`simple`,`layered`,`semantic`,`no_chunk`}。

#### `resource/vector_database_admin_service.py`

> **搬迁**自 `api/src/services/configuration/vector_database_service.py`。方法保持。

### 7.10 `service_token/service_token_service.py`（NEW）

```python
"""ServiceToken CRUD + 校验。"""
import secrets, hashlib
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.service_token import ServiceToken
from src.schemas.admin.service_token import ServiceTokenCreate, ServiceTokenInfo


class ServiceTokenService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, data: ServiceTokenCreate) -> tuple[ServiceToken, str]:
        """生成 48 字符 url-safe token，落 sha256；明文仅在响应中返回一次。"""
        token = secrets.token_urlsafe(36)
        ...

    async def list_tokens(self, page: int = 1, page_size: int = 20) -> list[ServiceTokenInfo]: ...

    async def revoke(self, token_id: int) -> bool: ...

    async def authorize(self, st: ServiceToken, *, scope: str, collection_id: Optional[int]) -> bool:
        """校验 scope 与 allowed_collections（空 list = 允许全部）。"""
        ...
```

### 7.11 `auth/auth_service.py`

> **搬迁**自 `api/src/services/auth_service.py`。仅管理 admin 用户 login / logout。方法保持：`authenticate(account, password)`、`logout(token)`、`change_password(...)`。

---

## 8. Controllers（路由 + 鉴权）

> 约定：
> - 所有 controller 复用 `src.core.api_logger.log_api_call` 装饰器（搬迁自 rag_workbench `api/src/core/api_logger/`）
> - 鉴权策略由 `auth_middleware` 根据路径自动判定（见 §4.13）：`/admin/*` → JWT；`/ingest/*`、`/loaders/*`、`/chunkers/*`、`/embeddings/*`、`/collections/*` → Service Token
> - 所有异步 endpoint 使用 `AsyncSession = Depends(get_session)`
> - 错误处理统一 `HTTPException`，正文走 `ErrorResponse` schema

### 8.1 `controller/ingest/`

#### `ingest/documents_api.py`（前缀 `/api/v1/ingest`，Service Token）

| Method | Path | Request | Response | Status | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | `/documents` | multipart: file + IngestUploadRequest fields + header `Idempotency-Key` | `IngestUploadResponse` | 202 | 创建文件 → 创建 job → background task 启动 orchestrator | NEW |
| POST | `/documents/{document_id}/reingest` | `{chunker_code, chunker_params, embedding_model}` | `IngestUploadResponse` | 202 | 复用既有 file_id 重跑 | NEW |

#### `ingest/jobs_api.py`（前缀 `/api/v1/ingest`，Service Token）

| Method | Path | Request | Response | Status | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | `/jobs` | `?collection_id=&phase=&page=&page_size=` | `IngestionJobListResponse` | 200 | 分页 | NEW |
| GET | `/jobs/{job_id}` | — | `IngestionJobInfo` | 200 | 详情 | NEW |
| POST | `/jobs/{job_id}/resume` | — | `IngestionJobInfo` | 202 | 触发 orchestrator.resume() | NEW |
| POST | `/jobs/{job_id}/cancel` | — | `IngestionJobInfo` | 200 | 仅标记 FAILED，已写向量不回滚 | NEW |
| DELETE | `/jobs/{job_id}` | — | — | 204 | 软删 job 记录 | NEW |

### 8.2 `controller/primitives/`

#### `primitives/loaders_api.py`（前缀 `/api/v1/loaders`，Service Token）

| Method | Path | Request | Response | Status | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | `/parse` | multipart: file 或 `{file_id, loader_code, loader_params}` | `ParseResponse` | 200 | 同步解析；大文件强制要求 file_id 模式 | NEW |
| GET | `/` | — | `list[DocumentLoaderInfo]` | 200 | 列出已启用 loader | NEW |
| GET | `/by-extension/{ext}` | — | `list[str]` | 200 | 兼容 rag UI loader 选择 | NEW |

#### `primitives/chunkers_api.py`（前缀 `/api/v1/chunkers`，Service Token）

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| POST | `/chunk` | `ChunkRequest` | `ChunkResponse` | 200 | 同步切块（无 IO） |
| GET | `/` | — | `list[ChunkerInfo]` | 200 | 列出 4 种 built-in |

#### `primitives/embeddings_api.py`（前缀 `/api/v1/embeddings`，Service Token）

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| POST | `/embed` | `EmbedRequest` | `EmbedResponse` | 200 | 代理调 `embedding_proxy_service.embed`，附带 studio usage |

#### `primitives/collections_api.py`（前缀 `/api/v1/collections`，Service Token）

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| POST | `/{collection_id}/upsert` | `UpsertRequest` + header `Idempotency-Key` | `UpsertResponse` | 200 | 批量写向量库 + 落 DataHubChunk |
| POST | `/{collection_id}/search` | `SearchRequest` | `SearchResponse` | 200 | dense + 可选 expr filter |
| DELETE | `/{collection_id}/vectors` | `{ids: list[str]}` | `{deleted: int}` | 200 | 批量删向量；DataHubChunk 同步软删 |

#### `primitives/hybrid_search_api.py`（前缀 `/api/v1/collections`，Service Token）

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| POST | `/{collection_id}/hybrid-search` | `HybridSearchRequest` | `HybridSearchResponse` | 200 | dense + sparse (BM25) + RRF |

### 8.3 `controller/resource/`

#### `resource/collection_api.py`（前缀 `/api/v1/resource/collections`，Service Token）

| Method | Path | Request | Response | Status | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | `` | `?page=&page_size=&provider=` | `CollectionListResponse` | 200 | 列表 | `controller/resource/collection_manage_api.py` |
| GET | `/{id}` | — | `CollectionInfo` | 200 | 详情 | 同上 |
| POST | `` | `CollectionCreate` | `CollectionInfo` | 201 | 创建（事务：driver + metadata） | 同上 |
| DELETE | `/{id}` | — | — | 204 | 级联删 | 同上 |

#### `resource/document_api.py`（前缀 `/api/v1/resource/documents`，Service Token）

| Method | Path | Request | Response | Status | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | `` | `?collection_id=&page=&page_size=&search=` | `DocumentListResponse` | 200 | 列表 | `controller/resource/loaded_document_api.py`（重写以 PG 为源） |
| GET | `/{id}` | — | `DocumentInfo` | 200 | 详情 | 同上 |
| GET | `/{id}/raw` | — | StreamingResponse | 200 | 通过 file_id 返回原始文件流 | NEW |
| DELETE | `/{id}` | — | — | 204 | §12.7 级联事务 | 同上 |

#### `resource/chunk_api.py`（前缀 `/api/v1/resource/chunks`，Service Token）

| Method | Path | Request | Response | Status | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| GET | `` | `?document_id=&page=&page_size=` | `ChunkListResponse` | 200 | 列表 | `controller/resource/chunked_document_api.py`（重写） |
| GET | `/{id}` | — | `ChunkInfo` | 200 | 详情 | 同上 |

### 8.4 `controller/admin/`

#### `admin/loader_api.py`（前缀 `/api/v1/admin/document-loaders`，Admin JWT）

> **搬迁**自 `api/src/controller/configuration/document_loaders_api.py`。endpoint 不变：`GET ""`、`GET "/grouped"`、`GET "/{id}"`、`POST ""`、`PUT "/{id}"`、`DELETE "/{id}"`。

#### `admin/chunker_api.py`（前缀 `/api/v1/admin/chunking-strategies`，Admin JWT）

> **搬迁**自 `api/src/controller/configuration/chunk_strategy_api.py`。**改造**：校验 strategy_code 仅允许 4 种 built-in。

#### `admin/vector_database_api.py`（前缀 `/api/v1/admin/vector-databases`，Admin JWT）

> **搬迁**自 `api/src/controller/configuration/vector_database_api.py`。

#### `admin/service_token_api.py`（前缀 `/api/v1/admin/service-tokens`，Admin JWT）

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| GET | `` | `?page=&page_size=` | `list[ServiceTokenInfo]` | 200 | 列表 |
| POST | `` | `ServiceTokenCreate` | `ServiceTokenCreateResponse` | 201 | 创建，明文仅本次返回 |
| DELETE | `/{id}` | — | — | 204 | 撤销（soft delete） |

### 8.5 `controller/auth/auth_api.py`

> **搬迁**自 `api/src/controller/auth/auth_api.py`。仅管理员登录入口：`POST /login` / `POST /logout` / `POST /change-password`。

---

## 9. Python SDK

### 9.1 `sdk/python/pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=61.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "lite-data-hub-sdk"
version = "0.1.0"
description = "Python SDK for lite_data_hub"
requires-python = ">=3.10"
dependencies = [
    "httpx>=0.27.0",
    "pydantic>=2.7.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0.0", "pytest-asyncio>=0.23.0"]
```

### 9.2 `sdk/python/lite_data_hub_sdk/types.py`

```python
"""SDK 端类型镜像（独立于 backend，避免反向依赖）。"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class SDKDocument(BaseModel):
    page_content: str
    metadata: Dict[str, Any] = {}

class SDKChunk(BaseModel):
    page_content: str
    metadata: Dict[str, Any] = {}

class SDKSearchHit(BaseModel):
    id: str
    text: str
    score: float
    rank: int
    metadata: Dict[str, Any] = {}

class SDKJobInfo(BaseModel):
    id: int
    phase: str
    progress: int
    error: Optional[str] = None
```

### 9.3 `sdk/python/lite_data_hub_sdk/exceptions.py`

```python
"""SDK 异常族。"""

class DataHubError(Exception): ...
class DataHubAuthError(DataHubError): ...      # 401/403
class DataHubNotFoundError(DataHubError): ...  # 404
class DataHubConflictError(DataHubError): ...  # 409 (idempotency 冲突)
class DataHubServerError(DataHubError): ...    # 5xx
```

### 9.4 `sdk/python/lite_data_hub_sdk/client.py`

```python
"""DataHubClient：统一 httpx 客户端，注入 service_token + X-Request-Id。"""
from typing import Any, Optional
import httpx

from .exceptions import (
    DataHubAuthError, DataHubConflictError, DataHubError, DataHubNotFoundError, DataHubServerError,
)


class DataHubClient:
    """SDK 入口；同步 + 异步双接口。"""

    def __init__(self, base_url: str, service_token: str, timeout: float = 60.0):
        self.base_url = base_url.rstrip("/")
        self._headers = {"X-Service-Token": service_token, "User-Agent": "lite-data-hub-sdk/0.1.0"}
        self._sync = httpx.Client(timeout=timeout, headers=self._headers)
        self._async = httpx.AsyncClient(timeout=timeout, headers=self._headers)
        # 注入子模块
        from .ingest import IngestAPI
        from .loaders import LoadersAPI
        from .chunkers import ChunkersAPI
        from .embeddings import EmbeddingsAPI
        from .collections import CollectionsAPI
        from .resource import ResourceAPI
        self.ingest = IngestAPI(self)
        self.loaders = LoadersAPI(self)
        self.chunkers = ChunkersAPI(self)
        self.embeddings = EmbeddingsAPI(self)
        self.collections = CollectionsAPI(self)
        self.resource = ResourceAPI(self)

    def _check(self, r: httpx.Response):
        if r.status_code < 400: return r
        if r.status_code in (401, 403): raise DataHubAuthError(r.text)
        if r.status_code == 404: raise DataHubNotFoundError(r.text)
        if r.status_code == 409: raise DataHubConflictError(r.text)
        if r.status_code >= 500: raise DataHubServerError(r.text)
        raise DataHubError(f"{r.status_code}: {r.text}")

    def request(self, method: str, path: str, **kwargs) -> Any:
        r = self._sync.request(method, self.base_url + path, **kwargs)
        return self._check(r).json()

    async def arequest(self, method: str, path: str, **kwargs) -> Any:
        r = await self._async.request(method, self.base_url + path, **kwargs)
        return self._check(r).json()

    def close(self):
        self._sync.close()
        # async client 需要在 async 上下文 close

    async def aclose(self):
        self._sync.close()
        await self._async.aclose()
```

### 9.5 `sdk/python/lite_data_hub_sdk/ingest.py`

```python
"""高层 ingest 接口：一次上传 + 自动 job 编排。"""
from pathlib import Path
from typing import BinaryIO, Optional, Union

from .types import SDKJobInfo


class IngestAPI:
    def __init__(self, client):
        self._c = client

    def upload(self, *, file: Union[str, Path, BinaryIO], collection_id: int,
               loader_code: str, chunker_code: str, embedding_model: str,
               chunker_params: dict | None = None, original_name: str | None = None,
               idempotency_key: Optional[str] = None) -> SDKJobInfo:
        """同步上传；返回 SDKJobInfo（phase=PENDING）。"""
        ...

    async def aupload(self, *args, **kwargs) -> SDKJobInfo: ...

    def get_job(self, job_id: int) -> SDKJobInfo:
        return SDKJobInfo(**self._c.request("GET", f"/api/v1/ingest/jobs/{job_id}"))

    async def aget_job(self, job_id: int) -> SDKJobInfo:
        return SDKJobInfo(**await self._c.arequest("GET", f"/api/v1/ingest/jobs/{job_id}"))

    def resume(self, job_id: int) -> SDKJobInfo: ...
    def cancel(self, job_id: int) -> SDKJobInfo: ...

    def wait(self, job_id: int, *, poll_interval: float = 2.0, timeout: float = 300.0) -> SDKJobInfo:
        """阻塞轮询直到 DONE/FAILED 或 timeout。"""
        ...
```

### 9.6 `sdk/python/lite_data_hub_sdk/loaders.py`

```python
"""primitive parse 调用。"""
from typing import Any, BinaryIO, Dict, List, Union

from .types import SDKDocument


class LoadersAPI:
    def __init__(self, client):
        self._c = client

    def parse(self, *, file: Union[str, BinaryIO] = None, file_id: int = None,
              loader_code: str, loader_params: Dict[str, Any] | None = None) -> List[SDKDocument]:
        """file 与 file_id 二选一。"""
        ...

    async def aparse(self, **kwargs) -> List[SDKDocument]: ...

    def list_loaders(self) -> List[Dict[str, Any]]: ...
```

### 9.7 `sdk/python/lite_data_hub_sdk/chunkers.py`

```python
"""primitive chunk 调用。"""
from typing import Dict, List
from .types import SDKChunk, SDKDocument


class ChunkersAPI:
    def __init__(self, client):
        self._c = client

    def chunk(self, *, documents: List[SDKDocument], chunker_code: str,
              chunker_params: Dict | None = None) -> List[SDKChunk]: ...

    async def achunk(self, **kwargs) -> List[SDKChunk]: ...

    def list_chunkers(self) -> List[Dict]: ...
```

### 9.8 `sdk/python/lite_data_hub_sdk/embeddings.py`

```python
"""primitive embed 调用（薄包装 studio）。"""
from typing import List


class EmbeddingsAPI:
    def __init__(self, client):
        self._c = client

    def embed(self, *, embedding_model: str, inputs: List[str]) -> tuple[List[List[float]], int]:
        """返回 (vectors, dimension)；prompt_tokens 通过 response.meta 透传。"""
        ...

    async def aembed(self, **kwargs) -> tuple[List[List[float]], int]: ...
```

### 9.9 `sdk/python/lite_data_hub_sdk/collections.py`

```python
"""primitive upsert / search。"""
from typing import Any, Dict, List, Optional
from .types import SDKSearchHit


class CollectionsAPI:
    def __init__(self, client):
        self._c = client

    def upsert(self, *, collection_id: int, items: List[Dict[str, Any]],
               document_id: int | None = None, idempotency_key: str | None = None) -> Dict[str, Any]:
        """items: [{vector, text, metadata}]"""
        ...

    async def aupsert(self, **kwargs) -> Dict[str, Any]: ...

    def search(self, *, collection_id: int, query_vector: List[float],
               top_k: int = 10, filter_expr: Optional[str] = None) -> List[SDKSearchHit]: ...

    async def asearch(self, **kwargs) -> List[SDKSearchHit]: ...

    def hybrid_search(self, *, collection_id: int, query_text: str, query_vector: List[float],
                      top_k: int = 10, rrf_k: int = 60) -> List[SDKSearchHit]: ...

    def delete_vectors(self, *, collection_id: int, ids: List[str]) -> int: ...
```

### 9.10 `sdk/python/lite_data_hub_sdk/resource.py`

```python
"""resource 浏览（collection / document / chunk）。"""
from typing import Any, Dict, Optional


class ResourceAPI:
    def __init__(self, client):
        self._c = client

    def list_collections(self, page: int = 1, page_size: int = 20) -> Dict[str, Any]: ...
    def list_documents(self, *, collection_id: int, page: int = 1, page_size: int = 20) -> Dict[str, Any]: ...
    def list_chunks(self, *, document_id: int, page: int = 1, page_size: int = 50) -> Dict[str, Any]: ...
    def delete_document(self, document_id: int) -> None: ...
```

### 9.11 `sdk/python/lite_data_hub_sdk/__init__.py`

```python
from .client import DataHubClient
from .types import SDKDocument, SDKChunk, SDKSearchHit, SDKJobInfo
from .exceptions import (
    DataHubError, DataHubAuthError, DataHubNotFoundError, DataHubConflictError, DataHubServerError,
)

__all__ = [
    "DataHubClient",
    "SDKDocument", "SDKChunk", "SDKSearchHit", "SDKJobInfo",
    "DataHubError", "DataHubAuthError", "DataHubNotFoundError",
    "DataHubConflictError", "DataHubServerError",
]
__version__ = "0.1.0"
```

### 9.12 `sdk/python/README.md`

````markdown
# lite-data-hub-sdk

Python SDK for [lite_data_hub](https://github.com/rexlin600/lite_data_hub).

## 安装

```bash
pip install lite-data-hub-sdk==0.1.*
```

## 快速使用

```python
from lite_data_hub_sdk import DataHubClient

client = DataHubClient(
    base_url="http://localhost:8100",
    service_token="<your-token>",
)

# 1) 一站式 ingest
job = client.ingest.upload(
    file="./contract.pdf",
    collection_id=1,
    loader_code="pymupdf_loader",
    chunker_code="layered",
    embedding_model="bge-m3",
)
final = client.ingest.wait(job.id, timeout=300)
print(final.phase)  # DONE

# 2) 单独调 parse（hybrid plugin 场景）
docs = client.loaders.parse(file="./contract.pdf", loader_code="pymupdf_loader")

# 3) 自己 embed 后 upsert
vectors, dim = client.embeddings.embed(embedding_model="bge-m3", inputs=[d.page_content for d in docs])
client.collections.upsert(
    collection_id=1,
    items=[
        {"vector": v, "text": d.page_content, "metadata": {"source": "contract.pdf", **d.metadata}}
        for v, d in zip(vectors, docs)
    ],
)

# 4) 检索
hits = client.collections.search(
    collection_id=1,
    query_vector=client.embeddings.embed(embedding_model="bge-m3", inputs=["违约责任"])[0][0],
    top_k=5,
)
for h in hits:
    print(h.score, h.text[:80])
```

## 异步

所有方法都有 `a` 前缀异步版本（`aupload` / `aparse` / `aembed` / `aupsert` / `asearch`），底层 httpx.AsyncClient。
````

---

## 10. Frontend pages

### 10.1 admin（管理员）

| 文件 | 职责 | 主要后端 API | 搬迁来源 |
|---|---|---|---|
| `pages/admin/Loaders.vue` | 14 种 loader 元数据 CRUD（启用/禁用、参数定义） | `/api/v1/admin/document-loaders` | `web/src/pages/configuration/Loaders.vue` |
| `pages/admin/ChunkingStrategies.vue` | 4 种 built-in chunker CRUD（仅允许调整参数 schema、说明） | `/api/v1/admin/chunking-strategies` | `web/src/pages/configuration/ChunkingStrategies.vue`（裁剪 advanced 选项） |
| `pages/admin/VectorDatabases.vue` | Milvus / Chroma / DashVector 连接配置 + 健康检查 | `/api/v1/admin/vector-databases` | `web/src/pages/configuration/VectorDatabases.vue` |
| `pages/admin/ServiceTokens.vue` | Service Token 列表 + 创建（明文仅一次显示）+ 撤销 | `/api/v1/admin/service-tokens` | NEW |

### 10.2 pipeline（试运行 / 调试）

| 文件 | 职责 | 主要后端 API | 搬迁来源 |
|---|---|---|---|
| `pages/pipeline/DocumentLoad.vue` | 上传单个文件 → 调 `/loaders/parse` → 预览解析结果 | `/api/v1/loaders/parse` | `web/src/pages/pipeline/DocumentLoad.vue`（重写 API 调用） |
| `pages/pipeline/DocumentChunk.vue` | 选已解析文档 → 配 chunker → 调 `/chunkers/chunk` → 预览 chunks | `/api/v1/chunkers/chunk` | `web/src/pages/pipeline/DocumentChunk.vue` |
| `pages/pipeline/DocumentEmbed.vue` | 选 chunks → 选 embedding 模型 → 调 `/embeddings/embed` → 展示向量统计 | `/api/v1/embeddings/embed` | `web/src/pages/pipeline/DocumentEmbed.vue`（model 列表改走 studio） |
| `pages/pipeline/VectorStore.vue` | 选 vectors → 选 collection → 调 upsert + 后续查询 | `/api/v1/collections/{id}/upsert` `/api/v1/collections/{id}/search` | `web/src/pages/pipeline/VectorStore.vue` |
| `pages/pipeline/CollectionFunc.vue` | Collection 内置功能调试：相似检索、字段过滤、删除 | `/api/v1/collections/{id}/search` `/api/v1/collections/{id}/vectors` | `web/src/pages/pipeline/CollectionFunc.vue` |

### 10.3 resource（资源浏览）

| 文件 | 职责 | 主要后端 API | 搬迁来源 |
|---|---|---|---|
| `pages/resource/LoadedDocuments.vue` | DataHubDocument 列表（按 collection 过滤）+ 详情 + 原始下载 | `/api/v1/resource/documents` | `web/src/pages/resource/LoadedDocuments.vue` |
| `pages/resource/ChunkedDocuments.vue` | 按 document 查看 chunks 列表 | `/api/v1/resource/chunks?document_id=` | `web/src/pages/resource/ChunkedDocuments.vue` |
| `pages/resource/EmbeddedDocuments.vue` | 查看带 vector_id 的 chunks（已入库），含向量预览 | `/api/v1/resource/chunks?document_id=&embedded=true` | `web/src/pages/resource/EmbeddedDocuments.vue` |
| `pages/resource/CollectionManage.vue` | Collection 列表 / 详情 / 创建 / 删除 | `/api/v1/resource/collections` | `web/src/pages/resource/CollectionManage.vue` |
| `pages/resource/VectorStores.vue` | 物理向量库实例列表（与 admin/VectorDatabases 互链） | `/api/v1/admin/vector-databases`（只读视图） | `web/src/pages/resource/VectorStores.vue` |

### 10.4 ingest（NEW）

| 文件 | 职责 | 主要后端 API |
|---|---|---|
| `pages/ingest/IngestionJobs.vue` | 全量 ingest job 列表 + 进度条 + 失败原因展开 + 一键 resume / cancel | `/api/v1/ingest/jobs` |

### 10.5 auth

| 文件 | 职责 | 主要后端 API | 搬迁来源 |
|---|---|---|---|
| `pages/auth/Login.vue` | 管理员登录 | `/api/v1/auth/login` | `web/src/pages/auth/Login.vue` |

---

## 11. 迁移映射表

### 11.1 Models

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/models/user.py` | `models/user.py` | 无 |
| `api/src/models/document_loader.py` | `models/document_loader.py` | 无 |
| `api/src/models/chunking_strategy.py` | `models/chunking_strategy.py` | 无 |
| `api/src/models/vector_database.py` | `models/vector_database.py` | 无 |
| `api/src/models/collection_metadata.py` | `models/collection_metadata.py` | 无 |
| ❌ `api/src/models/llm_config.py` | — | **不迁入**（→ lite_llm_studio） |
| ❌ `api/src/models/embedding_model.py` | — | **不迁入**（→ lite_llm_studio） |
| ❌ `api/src/models/rerank_config.py` | — | **不迁入**（→ lite_llm_studio） |
| ❌ `api/src/models/prompt_template.py` | — | **不迁入**（→ lite_llm_studio + lite_graph_rag 各一份） |
| ❌ `api/src/models/chat_session.py` `message*.py` `qa_config_defaults.py` `eval_*` | — | **不迁入**（→ lite_graph_rag） |
| — | `models/data_hub_file.py` | NEW |
| — | `models/data_hub_document.py` | NEW |
| — | `models/data_hub_chunk.py` | NEW |
| — | `models/data_hub_ingestion_job.py` | NEW |
| — | `models/service_token.py` | NEW |

### 11.2 Schemas

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/schemas/auth.py` | `schemas/auth.py` | 无 |
| `api/src/schemas/common/dto/document_dto.py` | `schemas/common/document_dto.py` | 无 |
| `api/src/schemas/common/resp/pagination_resp.py` | `schemas/common/pagination.py` | 改名简化 |
| `api/src/schemas/resource/req/document_loader_req.py` | `schemas/admin/loader.py` | 无 |
| `api/src/schemas/resource/req/chunk_strategy_req.py` | `schemas/admin/chunker.py` | 无 |
| `api/src/schemas/resource/req/vector_database_req.py` | `schemas/admin/vector_database.py` | 无 |
| `api/src/schemas/resource/req/collection_req.py` + `resp/collection_resp.py` | `schemas/resource/collection.py` | 合并 req+resp |
| `api/src/schemas/pipeline/dto/loader_config_dto.py` | `schemas/primitives/parse.py` 内部 | 改造为 LoaderConfig DTO（私有） |
| ❌ `api/src/schemas/config/qa_config_sections.py` 等 | — | 不迁入 |
| — | `schemas/ingest/{job,upload}.py` | NEW |
| — | `schemas/primitives/{parse,chunk,embed,upsert,search,hybrid_search}.py` | NEW |
| — | `schemas/resource/{document,chunk}.py` | NEW |
| — | `schemas/admin/service_token.py` | NEW |

### 11.3 Services

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/services/pipeline/engine/loaders/` | `services/loaders/factory/` + `services/loaders/strategies/` | 目录扁平化（去 langchain/others 子目录） |
| `api/src/services/pipeline/engine/chunks/` | `services/chunkers/factory/` + `services/chunkers/strategies/` | 仅保留 4 种 built-in；semantic 调 embedding_proxy |
| `api/src/services/pipeline/engine/vector_store/` | `services/vector_stores/factory/` + `services/vector_stores/strategies/` | 文件改名 `milvus_standalone.py` → `milvus.py` |
| `api/src/services/pipeline/engine/collection/` | `services/collections/factory/` + `services/collections/strategies/` | 同上 |
| `api/src/services/resource/loaded_document_service.py` | `services/resource/document_service.py` | 数据源从文件系统改为 PG (DataHubDocument) |
| `api/src/services/resource/chunked_document_service.py` | `services/resource/chunk_service.py` | 同上（DataHubChunk） |
| `api/src/services/resource/embedded_document_service.py` | 并入 `chunk_service.py` | 通过 `vector_id IS NOT NULL` 过滤 |
| `api/src/services/resource/collection_manage_service.py` + `collection_metadata_service.py` | `services/resource/collection_service.py` | 合并 |
| `api/src/services/resource/vector_data_manage_service.py` | 拆分到 `primitives` 路径下的 collections_api | 仅保留 search/delete/query |
| `api/src/services/configuration/document_loaders_service.py` | `services/resource/loader_admin_service.py` | 无 |
| `api/src/services/configuration/chunk_strategy_service.py` | `services/resource/chunker_admin_service.py` | 校验 4 种 built-in |
| `api/src/services/configuration/vector_database_service.py` | `services/resource/vector_database_admin_service.py` | 无 |
| `api/src/services/auth_service.py` | `services/auth/auth_service.py` | 无 |
| `api/src/services/common/base_service.py` | `services/common/base_service.py` | 无 |
| ❌ `api/src/services/pipeline/engine/{llm,embedding,rerank}/` | — | 不迁入 |
| ❌ `api/src/services/configuration/{llm_config,embedding_model,rerank_config,qa_config_defaults,qa_config_resolver,prompt_template_manage}.py` | — | 不迁入 |
| ❌ `api/src/services/chat/`、`services/graph/`、`services/evaluation/`、`services/memory/` | — | 不迁入 |
| ❌ `api/src/services/pipeline/similarity_search_service.py` | — | 不迁入（→ lite_graph_rag 编排器） |
| — | `services/embedding_proxy/embedding_proxy_service.py` | NEW |
| — | `services/ingest/{ingest_orchestrator,job_service,file_storage}.py` | NEW |
| — | `services/service_token/service_token_service.py` | NEW |
| — | `services/resource/file_service.py` | NEW |

### 11.4 Controllers

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/controller/configuration/document_loaders_api.py` | `controller/admin/loader_api.py` | 前缀加 `/admin` |
| `api/src/controller/configuration/chunk_strategy_api.py` | `controller/admin/chunker_api.py` | 同上 |
| `api/src/controller/configuration/vector_database_api.py` | `controller/admin/vector_database_api.py` | 同上 |
| `api/src/controller/resource/collection_manage_api.py` | `controller/resource/collection_api.py` | 前缀改 `/resource` + 鉴权改 Service Token |
| `api/src/controller/resource/loaded_document_api.py` | `controller/resource/document_api.py` | 数据源改 PG |
| `api/src/controller/resource/chunked_document_api.py` | `controller/resource/chunk_api.py` | 同上 |
| `api/src/controller/resource/embedded_document_api.py` | 并入 chunk_api（with embedded=true）| 同上 |
| `api/src/controller/resource/vector_data_manage_api.py` | `controller/primitives/collections_api.py` | 改 primitives 入口 |
| `api/src/controller/pipeline/load_document_api.py` | `controller/primitives/loaders_api.py` | 接口契约重写为 SDK 友好 |
| `api/src/controller/pipeline/chunk_document_api.py` | `controller/primitives/chunkers_api.py` | 同上 |
| `api/src/controller/pipeline/embedding_document_api.py` | `controller/primitives/embeddings_api.py` | 同上（代理 studio） |
| `api/src/controller/pipeline/{vector_store_api,collection_func_api}.py` | 并入 `controller/primitives/collections_api.py` + `controller/resource/collection_api.py` | 同上 |
| `api/src/controller/pipeline/similarity_search_api.py` | — | 不迁入（→ lite_graph_rag） |
| `api/src/controller/auth/auth_api.py` | `controller/auth/auth_api.py` | 无 |
| ❌ `api/src/controller/configuration/{llm_config,embedding_model,rerank_config,prompt_template_manage,qa_config_defaults,rag_graph}_api.py` | — | 不迁入 |
| ❌ `api/src/controller/chat/`、`controller/evaluation/` | — | 不迁入 |
| — | `controller/ingest/{documents,jobs}_api.py` | NEW |
| — | `controller/primitives/hybrid_search_api.py` | NEW |
| — | `controller/admin/service_token_api.py` | NEW |

### 11.5 Frontend

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `web/src/pages/configuration/Loaders.vue` | `web/src/pages/admin/Loaders.vue` | 无 |
| `web/src/pages/configuration/ChunkingStrategies.vue` | `web/src/pages/admin/ChunkingStrategies.vue` | 隐藏 advanced 策略 |
| `web/src/pages/configuration/VectorDatabases.vue` | `web/src/pages/admin/VectorDatabases.vue` | 无 |
| `web/src/pages/pipeline/{DocumentLoad,DocumentChunk,DocumentEmbed,VectorStore,CollectionFunc}.vue` | `web/src/pages/pipeline/*.vue` | API base + axios 拦截器 |
| `web/src/pages/pipeline/VectorRetrieval.vue` | — | 不迁入（属业务侧） |
| `web/src/pages/resource/*.vue` | `web/src/pages/resource/*.vue` | 数据源改 PG，去掉文件系统列表 |
| `web/src/pages/auth/Login.vue` | `web/src/pages/auth/Login.vue` | 无 |
| `web/src/components/`（chat / qa 子目录） | — | 不迁入 |
| `web/src/composables/useDocumentQAConversation.ts` 等 | — | 不迁入 |
| — | `web/src/pages/admin/ServiceTokens.vue` | NEW |
| — | `web/src/pages/ingest/IngestionJobs.vue` | NEW |

### 11.6 Config

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/.env.example` | `.env.example` | 删 LLM/Embedding/Rerank 相关；新增 MinIO + Studio SDK + Service Token |
| `api/src/core/{config,database,logging,security,cache,runtime_paths,api_logger}.py` | `api/src/core/` 同名 | logging 文件名改 `lite_data_hub.log`，runtime_paths slug 改 |
| `api/src/core/auth_middleware.py` | 同 | 增加 Service Token 分支 |
| `api/src/core/init_data.py`（如有） | `api/src/core/init_data.py` | 仅 seed loader/chunker/vector_db + admin |

### 11.7 Tests

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/tests/conftest.py` 中 auth bypass fixtures | `api/tests/fixtures/auth.py` | 抽取后由 conftest 重新装配，新增 service_token bypass |
| `api/tests/test_loader_*.py`、`test_chunk_*.py`、`test_vector_store*.py` | `api/tests/unit/` 同主题 | 调整 import 路径 |
| `api/tests/test_collection_*.py` | `api/tests/unit/` | 同上 |
| — | `api/tests/integration/test_ingest_e2e.py` | NEW |
| — | `api/tests/integration/test_primitives_e2e.py` | NEW |
| — | `api/tests/integration/test_service_token.py` | NEW |

### 11.8 Docs

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `docs/roadmap/三仓拆分路线图.md` | 仍保留在 rag_workbench 归档库；data_hub `docs/` 内放副本链接 | 仅链接 |
| `docs/roadmap/lite_data_hub_迁移手册.md` | data_hub `docs/migration.md` | 复制本手册即可 |

---

## 12. Ingest 状态机（详细）

### 12.1 状态转移图

```
          ┌────────┐  start()
 client ─►│ PENDING│──────────┐
          └────────┘          │
                              ▼
                       ┌─────────────┐  load + parse 成功
                       │  PARSING    │──────────┐
                       └─────────────┘          │
                              │ fail            ▼
                              ▼          ┌────────────┐  chunk 完成
                       ┌────────────┐    │  PARSED    │──────────┐
                       │  FAILED    │◄───┴────────────┘          │
                       └────────────┘                            ▼
                              ▲                          ┌──────────────┐  embed 完成
                              │ any phase fail           │  CHUNKED     │────────┐
                              │                          └──────────────┘        │
                              │                                                  ▼
                              │                                          ┌──────────────┐  upsert 完成
                              │                                          │  EMBEDDED    │────────┐
                              │                                          └──────────────┘        │
                              │                                                                  ▼
                              │                                                          ┌──────────────┐
                              │                                                          │  UPSERTED    │
                              │                                                          └──────────────┘
                              │                                                                  │
                              │                                                                  ▼
                              │                                                          ┌──────────────┐
                              └──────────────────────────────────────────────────────────│   DONE       │
                                                                                         └──────────────┘
       resume(): 从 FAILED 任意 phase 重入；从 context.last_completed_phase 之后开始
       cancel(): 任意非终态 → FAILED（标记原因 = "cancelled by user"）
```

### 12.2 phase 触发条件与字段写入

| phase | 触发条件 | 写入字段 | 失败回退 |
|---|---|---|---|
| PENDING | `start()` 调用 | `phase=PENDING`、`progress=0`、`started_at=NULL` | — |
| PARSING（瞬态，不落库）| orchestrator 拉取 job 开始执行 | `started_at=now()` | 异常 → FAILED |
| PARSED | `loader.load()` 完成 | `phase=PARSED`、`progress=20`、`parsed_count=len(docs)`、`context.parsed_doc_ids=[...]` | 异常 → FAILED + error |
| CHUNKED | `chunker.chunk()` 完成 + `DataHubChunk` 批量 INSERT 完成 | `phase=CHUNKED`、`progress=40`、`chunked_count=len(chunks)`、`context.chunk_ids=[...]` | 部分写入回滚 PG 事务，phase=FAILED |
| EMBEDDED | `embedding_proxy.embed()` 全部完成（按 batch 调用） | `phase=EMBEDDED`、`progress=70`、`embedded_count=n`、`context.embed_batch_cursor=B` | 单 batch 失败 → 保留 cursor，phase=FAILED；resume 从该 cursor 继续 |
| UPSERTED | `vector_store.batch_insert_vectors()` 完成（按 batch） | `phase=UPSERTED`、`progress=95`、`upserted_count=n`、`context.upsert_batch_cursor=B`、`DataHubChunk.vector_id` 回填 | 部分批失败 → cursor 保留；vector_id 已写入的不重复 |
| DONE | 所有 batch 完成 + `DataHubDocument.status='done'`、`chunk_count` 回写 | `phase=DONE`、`progress=100`、`finished_at=now()` | — |
| FAILED | 任意 phase 异常 | `phase=FAILED`、`error=traceback summary`、`finished_at=now()`、保留 context | 由 `resume(job_id)` 再次进入 |

### 12.3 断点续跑实现要点

- **存储中间状态的字段**：`DataHubIngestionJob.context: dict`（JSON 列），结构：
  ```python
  {
      "last_completed_phase": "EMBEDDED",
      "parsed_doc_ids": [...],         # PARSING 完成后写
      "chunk_ids": [...],              # CHUNKED 完成后写
      "embed_batch_cursor": 5,         # EMBEDDED 阶段，已完成的 batch index
      "embed_batch_size": 100,
      "upsert_batch_cursor": 0,
      "upsert_batch_size": 100,
      "embedding_model": "bge-m3",     # 冗余以避免 caller 漂移
      "loader_params": {...},
      "chunker_params": {...},
  }
  ```
- **resume 入口**：`POST /api/v1/ingest/jobs/{job_id}/resume` → `IngestOrchestrator.resume(job_id)`
- **resume 行为**：根据 `last_completed_phase` 跳过已完成 phase；EMBEDDED / UPSERTED 阶段从 `*_batch_cursor` 继续；其他 phase 整段重做（轻量、幂等）
- **幂等保证**：
  - PARSED：使用同一 `file_id` 重 load 得到相同 docs
  - CHUNKED：检查 `context.chunk_ids` 是否已落库；已落库则跳过
  - UPSERTED：`DataHubChunk.vector_id` 不为空则跳过该 chunk

### 12.4 幂等键（Idempotency-Key header）

- 所有 mutation endpoint（`POST /ingest/documents`、`POST /collections/{id}/upsert`）接受 `Idempotency-Key: <client-uuid>` header
- 服务端逻辑：
  1. 入参时把 key 写入 `DataHubIngestionJob.idempotency_key`（unique 约束）
  2. 重复请求：查到 key 已存在 → 直接返回原 job 信息，**不创建第二个 job**
  3. Upsert primitives：把 key 与本次 batch 关联存 Redis（TTL 24h），冲突时返回 409 `DataHubConflictError`
- key 缺失：服务端不强制（向后兼容），但 SDK `ingest.upload()` 默认自动生成 ULID 写入

### 12.5 大文件异步策略

- 阈值：`file.size_bytes > 200 * 1024 * 1024`（200MB）
- 入口分流：
  - `< 200MB`：FastAPI BackgroundTask 启动 orchestrator（单 worker 进程内异步）
  - `>= 200MB`：必须走 background task；orchestrator 内部对 `loader.load` 采用 `asyncio.to_thread(...)` 包裹（loader 多数是 sync），避免阻塞事件循环
- worker 进程级并发：uvicorn `--workers 2`（生产 4-8）足够支撑日常 ingest；高吞吐场景建议拆出独立 worker 进程（Celery / RQ / Dramatiq）—— Phase B 内**不引入**，记为 Backlog
- 客户端轮询：SDK `ingest.wait(job_id, poll_interval=2.0, timeout=300)` 默认 2 秒 / 5 分钟
- 流式上传：FastAPI `UploadFile` 默认走 spooled temp file，无需额外配置

### 12.6 异常路径与状态语义

| 场景 | 期望行为 |
|---|---|
| loader 抛异常（文件格式错） | `phase=FAILED`、`error="<loader>: <msg>"`、保留 file_id 供下次换 loader 重试 |
| embedding 调 studio 限流 429 | `phase=FAILED`、`error="studio 429 rate limited"`；resume 后从 `embed_batch_cursor` 续跑 |
| vector_store 半批失败 | 已成功批的 `DataHubChunk.vector_id` 已回填；`upsert_batch_cursor` 推进到失败 batch；resume 从该 cursor 继续 |
| MinIO 不可达 | `phase=FAILED`、`error="storage unavailable"`；resume 等 MinIO 恢复后从头重试该 phase |
| orchestrator 进程崩溃 | 重启后 `JobService.list_jobs(phase IN ('PARSING','PENDING')` 过期 30 分钟未完成的 job 自动标 FAILED（启动钩子） |

### 12.7 删除文档级联事务

`DELETE /api/v1/resource/documents/{id}` 实现：

```python
async def delete_document(self, document_id: int) -> bool:
    """级联：
    1. 加载 doc + 所有 chunks（vector_id 列表）
    2. 调 vector_store.delete_vectors(collection, ids) —— 批量 100
    3. PG 事务：soft delete DataHubDocument + DataHubChunk
    4. 检查 file_id 是否还有其他活跃 document 引用；无引用则 file_service.delete_file_if_orphan()
       → MinIO 对象 hard delete；DataHubFile soft delete
    任一步失败：PG 事务回滚；已删除的向量记入审计日志（无法恢复）但不阻塞重试
    """
```

向量库 batch delete 与 PG 事务的一致性是**最终一致**：若向量删除成功但 PG 提交失败（极少见），下次 `DELETE` 重入会发现 chunks `deleted_flag=false`，重新尝试删向量（向量库 delete 幂等）。

---

## 13. 测试要求

### 13.1 pytest fixture（`api/tests/conftest.py`）

```python
"""
关键 fixture：
- async_session：每个测试一个独立 session + transaction rollback
- bypass_jwt_admin：注入伪 admin user 到 request.state
- bypass_service_token：注入伪 ServiceToken 到 request.state
- mock_studio_sdk：mock lite_llm_studio_sdk.StudioClient.embeddings.create
- mock_minio：使用 moto / docker testcontainers 起临时 MinIO
- sample_pdf / sample_docx / sample_xlsx：fixtures/docs/ 下的样本
- milvus_lite：内嵌 Milvus Lite（pymilvus[lite]），避免依赖外部服务
"""
```

### 13.2 必须覆盖场景

| 类别 | 测试文件 | 关键场景 |
|---|---|---|
| Loader 单元 | `unit/test_loaders.py` | 14 种 loader 各跑通 1 个样本，校验 Document.page_content 非空 + metadata 含 source |
| Chunker 单元 | `unit/test_chunkers.py` | 4 种 chunker：simple/no_chunk/layered/semantic 输出数量 + 顺序 |
| Vector store 单元 | `unit/test_vector_stores.py` | Milvus / Chroma / DashVector 各跑 insert → query → similarity_search → delete |
| Embedding proxy 单元 | `unit/test_embedding_proxy.py` | mock studio SDK，断言传参 + X-Request-Id 透传 + usage 解析 |
| Orchestrator 单元 | `unit/test_ingest_orchestrator.py` | 5 phase 顺序；失败后 resume；幂等键复用 |
| 端到端 ingest | `integration/test_ingest_e2e.py` | 上传 PDF → 轮询 job 至 DONE → 资源 API 可查到 doc/chunks → 向量库可检索；用 14 loader × 4 chunker × 3 vector DB 的矩阵子集（核心组合 ≥ 6） |
| Primitive 单调 | `integration/test_primitives_e2e.py` | parse / chunk / embed / upsert / search 各自独立可调；hybrid_search RRF |
| Service Token | `integration/test_service_token.py` | 创建 → 用 token 调 ingest 成功；超 scope/超 allowed_collections 拒绝 |
| Resume / 断点 | `integration/test_ingest_e2e.py::test_resume_from_embedded` | 注入 embed 故障 → job FAILED → resume → DONE，确保 vector 不重复 |
| 删除级联 | `integration/test_resource_api.py::test_delete_document_cascade` | 删 doc → chunks 软删 + 向量库零行 + MinIO orphan 清理 |
| SDK demo smoke | `sdk/python/tests/test_smoke.py` | 启 docker-compose；跑 SDK README 5 个示例全部 OK |

### 13.3 测试目录

```
api/tests/
├── conftest.py                  # session / bypass / mock / 样本 fixture
├── fixtures/
│   ├── auth.py                  # bypass_jwt_admin / bypass_service_token
│   ├── studio.py                # mock_studio_sdk
│   ├── storage.py               # mock_minio (testcontainers)
│   └── docs/
│       ├── sample.pdf
│       ├── sample.docx
│       ├── sample.xlsx
│       ├── sample.json
│       └── ...
├── unit/
│   ├── test_loaders.py
│   ├── test_chunkers.py
│   ├── test_vector_stores.py
│   ├── test_embedding_proxy.py
│   └── test_ingest_orchestrator.py
├── integration/
│   ├── test_ingest_e2e.py
│   ├── test_primitives_e2e.py
│   ├── test_resource_api.py
│   ├── test_service_token.py
│   └── test_admin_api.py
└── README.md                    # 如何起 docker-compose 跑 integration

sdk/python/tests/
└── test_smoke.py
```

运行：
```bash
cd api && uv run pytest -q tests/unit                # 仅单元，无外部依赖
cd api && uv run pytest -q tests/integration          # 需 docker-compose up
cd sdk/python && uv run pytest -q                     # SDK smoke
```

---

## 14. 本地启动 & 验收 checklist

### 14.1 本地启动步骤

```bash
# 1. clone + 准备
git clone git@github.com:rexlin600/lite_data_hub.git
cd lite_data_hub
cp .env.example .env

# 2. 编辑 .env：至少填以下三项
#   JWT_SECRET_KEY=<openssl rand -hex 32>
#   LITE_LLM_STUDIO_BASE_URL=http://localhost:8200
#   LITE_LLM_STUDIO_VK=<去 lite_llm_studio 创建 service-side VK>

# 3. 安装后端依赖
cd api
uv sync --extra doc-loaders --extra vector-stores --extra dev

# 4. 起依赖（PG + Redis + MinIO + Milvus）
cd ..
docker-compose --profile milvus up -d

# 5. 启动 backend
cd api
uv run uvicorn src.main:app --host 0.0.0.0 --port 8100 --reload

# 6. 验证启动日志：
#   - [启动] data_hub 数据库连接成功
#   - [启动] seed_defaults 完成
#   - 默认 admin 已创建：admin / admin123（首次登录强制改密）

# 7. 创建第一把 Service Token（管理员登录后通过 UI 或 curl）
curl -X POST http://localhost:8100/api/v1/admin/service-tokens \
     -H "Authorization: Bearer <admin-jwt>" \
     -H "Content-Type: application/json" \
     -d '{"name":"local-dev","scopes":["ingest","parse","chunk","embed","upsert","search"]}'
# 响应包含明文 token —— 保存好，仅本次返回

# 8. curl ingest demo
curl -X POST http://localhost:8100/api/v1/ingest/documents \
     -H "X-Service-Token: <token>" \
     -H "Idempotency-Key: $(uuidgen)" \
     -F "file=@./sample.pdf" \
     -F "collection_id=1" \
     -F "loader_code=pymupdf_loader" \
     -F "chunker_code=layered" \
     -F "embedding_model=bge-m3"

# 9. 轮询 job
curl http://localhost:8100/api/v1/ingest/jobs/1 \
     -H "X-Service-Token: <token>"

# 10. 启动前端
cd ../web
npm install
npm run dev   # http://localhost:9998

# 11. 跑测试
cd ../api && uv run pytest -q
```

### 14.2 验收 checklist

- [ ] **环境**
  - [ ] `cp .env.example .env` 并填齐必填项；缺 `JWT_SECRET_KEY` 或 `LITE_LLM_STUDIO_VK` 时进程 fail-fast 拒启动
  - [ ] `docker-compose up -d` 起 PG/Redis/MinIO/Milvus 全部 healthy
  - [ ] `uv sync` 顺利完成；无 PyTorch / numpy 冲突（data_hub 不依赖 torch）
- [ ] **后端启动**
  - [ ] uvicorn 启动日志含 `[启动] data_hub 数据库连接成功` + `[启动] seed_defaults 完成`
  - [ ] `GET /health` 返回 `{"status":"healthy","database":"ok"}`
  - [ ] `GET /docs` 可见全部 endpoint 分组（admin / ingest / primitives / resource / auth）
- [ ] **种子数据**
  - [ ] `document_loaders` 表有 14 行
  - [ ] `chunking_strategies` 表有 4 行（simple / layered / semantic / no_chunk）
  - [ ] `vector_database` 表有 3 行（milvus / chroma / dashvector）
  - [ ] `users` 表有 1 行 admin
- [ ] **鉴权**
  - [ ] 不带 Authorization 调 `/admin/*` 返 401
  - [ ] 不带 `X-Service-Token` 调 `/ingest/*` 返 401
  - [ ] Service Token scope 不足时返 403
- [ ] **Ingest 端到端**
  - [ ] 14 种 loader × 4 种 chunker 至少覆盖核心 6 组合（PDF+layered、PDF+semantic、DOCX+simple、Excel+simple、Markdown+layered、Text+no_chunk）全部 DONE
  - [ ] 3 种 vector DB（Milvus / Chroma / DashVector）各跑通至少 1 个端到端 ingest
  - [ ] 大文件 PDF（>200MB）异步处理，API 立即返 202
  - [ ] 中途 kill orchestrator 后重启：未完成 job 自动 FAILED；`POST /resume` 可续跑至 DONE
- [ ] **Primitives 可独立调**
  - [ ] `POST /loaders/parse` 单独跑通
  - [ ] `POST /chunkers/chunk` 单独跑通（不依赖文件存储）
  - [ ] `POST /embeddings/embed` 透传 studio 成功，返回 vectors + prompt_tokens
  - [ ] `POST /collections/{id}/upsert` + `/search` 单独跑通
- [ ] **资源浏览**
  - [ ] Document 列表分页 / 详情 / 原始下载（StreamingResponse）正常
  - [ ] Chunk 列表按 document 过滤；含 vector_id 标记
  - [ ] Collection 列表 / 创建 / 删除（级联）
- [ ] **Admin UI**
  - [ ] Loaders / ChunkingStrategies / VectorDatabases / ServiceTokens 四个页面 CRUD 完整
  - [ ] Pipeline 5 页（Load / Chunk / Embed / VectorStore / CollectionFunc）跑通试运行
  - [ ] Resource 5 页（Loaded / Chunked / Embedded / CollectionManage / VectorStores）可浏览
  - [ ] IngestionJobs.vue 进度条 + resume / cancel 可点
- [ ] **SDK**
  - [ ] `pip install -e sdk/python` 成功
  - [ ] README 5 个示例全部跑通
  - [ ] `sdk/python/tests/test_smoke.py` 全绿
- [ ] **跨仓鉴权链路**
  - [ ] data_hub 向 studio 发请求时携带 `X-Request-Id`（studio 日志可 grep 同 ID）
  - [ ] data_hub 不直接持有任何 Provider key（仅 LITE_LLM_STUDIO_VK）
- [ ] **测试**
  - [ ] `uv run pytest -q tests/unit` 全绿
  - [ ] `uv run pytest -q tests/integration` 全绿（依赖 docker-compose）
  - [ ] `cd sdk/python && uv run pytest -q` 全绿
- [ ] **日志 / 可观测**
  - [ ] 每条日志含 8 位 request_id；同一请求三仓日志可 grep 同 ID
  - [ ] `_RequestIdFilter` 注入正常；后台 task / orchestrator 不丢 ID（参见 rag_workbench `BackgroundTask` 处理）
- [ ] **回退预案**
  - [ ] `data_hub` 单独下线时 `lite_graph_rag` 收到明确 5xx 而非 hang（取决于 SDK timeout 配置）
  - [ ] 删 collection 后 PG / 向量库 / MinIO 三处数据一致

---

> 完。本手册随 Phase B 实施进展持续更新；任何契约变更必须同时更新本文档、SDK、`docs/roadmap/三仓拆分路线图.md`。
