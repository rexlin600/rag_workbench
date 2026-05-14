# RAG Workbench

RAG Workbench 是一个可视化的检索增强生成（Retrieval-Augmented Generation）工作台，用于构建、测试和管理完整的 RAG 流水线。支持文档加载、切块策略、向量嵌入、相似度检索、LLM 问答等全流程操作，提供可插拔的架构设计，方便扩展各类策略组件。

## 技术栈

| 层级 | 技术 |
|------|------|
| **后端框架** | Python 3.10+ / FastAPI / SQLModel / Uvicorn |
| **前端框架** | Vue 3 / Vite / TypeScript / Tailwind CSS |
| **数据库** | PostgreSQL（asyncpg）+ Redis |
| **向量数据库** | Milvus（默认）/ Chroma / DashVector |
| **包管理器** | uv（后端）/ npm（前端） |
| **认证** | JWT + Redis Token 管理 |

## 快速开始

### 环境要求

- Python 3.10 ~ 3.12
- Node.js 16+
- PostgreSQL
- Redis
- Docker & Docker Compose（用于运行向量数据库）

### 一键启动（推荐）

```bash
# Unix/macOS
./scripts/start/start.sh

# Windows
scripts\start\start.bat
```

### 运行时目录

应用运行时数据默认写入系统推荐目录，而不是仓库：

- `RAGWB_DATA_DIR`: 持久数据，默认如 macOS `~/Library/Application Support/RAG Workbench`
- `RAGWB_CACHE_DIR`: 缓存与临时文件，默认如 macOS `~/Library/Caches/RAG Workbench`
- `RAGWB_LOG_DIR`: 日志，默认如 macOS `~/Library/Logs/RAG Workbench`

如果需要覆盖默认位置，可在启动前设置这 3 个环境变量。Milvus/Chroma 的 Docker 挂载目录也应指向这些外部目录。

### 手动启动

```bash
# 1. 启动向量数据库（以 Milvus 为例）
cd deploy/milvus && docker-compose up -d && cd ../..

# 2. 启动后端
cd api
cp .env.example .env          # 编辑 .env 配置数据库和 API Key
uv sync                       # 安装依赖
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload

# 3. 启动前端
cd web
npm install
npm run dev
```

### 访问地址

| 服务 | 地址 |
|------|------|
| 前端界面 | http://localhost:9999 |
| API 服务 | http://localhost:8080 |
| API 文档 | http://localhost:8080/docs |
| 健康检查 | http://localhost:8080/health |

## 项目架构

### 顶层目录结构

```
rag_workbench/
├── api/                    # 后端 API 服务
├── web/                    # 前端 Web 应用
├── deploy/                 # Docker Compose 部署配置
│   ├── milvus/             # Milvus + Attu
│   └── chroma/             # Chroma
├── scripts/                # 开发运维脚本
│   ├── start/              # 启动脚本
│   ├── stop/               # 停止脚本
│   ├── setup/              # 环境安装脚本
│   ├── check/              # 环境检查脚本
│   ├── clean/              # 清理脚本
│   └── backup/             # 数据库备份脚本
└── AGENTS.md               # 仓库协作说明
```

### 后端架构（api/）

```
api/src/
├── main.py                         # FastAPI 应用入口
├── controller/                     # API 路由层（接收请求，返回响应）
│   ├── auth_api.py                # 认证接口（登录/注册）
│   ├── config/                    # 配置管理接口
│   │   ├── chunk_strategy_api.py       # 切块策略
│   │   ├── document_loaders_api.py     # 文档加载器
│   │   ├── embedding_model_api.py      # 嵌入模型
│   │   ├── llm_config_api.py           # LLM 配置
│   │   ├── prompt_template_manage_api.py # 提示词模板
│   │   ├── qa_config_defaults_api.py   # 问答默认配置
│   │   ├── rerank_config_api.py        # Rerank 模型
│   │   └── vector_database_api.py      # 向量数据库
│   ├── resource/                  # 资源管理接口
│   │   ├── chunked_document_api.py     # 切块文档
│   │   ├── collection_manage_api.py    # 集合管理
│   │   ├── embedded_document_api.py    # 嵌入文档
│   │   ├── loaded_document_api.py      # 加载文档
│   │   └── vector_data_manage_api.py   # 向量数据
│   └── workflow/                  # 文档加工 & RAG 流程接口
│       ├── chat_api.py                # 对话接口
│       ├── chunk_document_api.py      # 文档切块
│       ├── collection_func_api.py     # 集合功能
│       ├── document_qa_api.py         # 文档问答
│       ├── embedding_document_api.py  # 文档嵌入
│       ├── load_document_api.py       # 文档加载
│       ├── similarity_search_api.py   # 相似度检索
│       └── vector_store_api.py        # 向量存储
├── services/                       # 业务逻辑层
│   ├── config/                    # 配置管理服务
│   ├── resource/                  # 资源管理服务
│   └── workflow/                  # 核心工作流服务
│       ├── chunks/                # 切块策略（工厂模式）
│       │   ├── factory/           #   base.py + factory.py
│       │   └── strategies/       #   simple / layered / semantic / no_chunk
│       ├── collection/            # 向量数据库策略（工厂模式）
│       │   ├── factory/
│       │   └── strategies/       #   milvus / chroma / dashvector
│       ├── embedding/             # 嵌入策略（工厂模式）
│       │   ├── factory/
│       │   └── strategies/       #   huggingface / alibaba_cloud / zhipuai
│       ├── loaders/               # 文档加载策略（工厂模式）
│       │   ├── factory/
│       │   └── strategies/       #   PDF / DOCX / CSV / JSON / TXT / PPT 等
│       ├── llm/                   # LLM 策略
│       │   └── strategies/       #   openai / deepseek / alibaba / zhipuai / bytedance
│       ├── rerank/                # 重排序策略（工厂模式）
│       │   ├── factory/
│       │   └── strategies/       #   alibaba / zhipuai / local
│       └── store/                 # 文档存储策略（工厂模式）
├── models/                         # SQLModel 数据库模型
├── schemas/                        # Pydantic v2 请求/响应模型
│   ├── config/                    # 配置相关
│   ├── document/                  # 文档处理相关
│   ├── workflow/                  # 工作流相关
│   └── common/                    # 公共模型
├── core/                           # 核心模块
│   ├── config.py                  # 应用配置
│   ├── database.py                # 数据库连接管理
│   ├── auth_middleware.py         # JWT 认证中间件
│   ├── security.py                # 安全工具
│   ├── logging.py                 # 日志配置（loguru）
│   ├── cache.py                   # 缓存
│   └── init_data.py               # 初始化数据
└── utils/                          # 工具函数
```

### 前端架构（web/）

```
web/src/
├── main.ts                         # 应用入口
├── App.vue                         # 根组件
├── pages/                          # 页面组件（按路由组织）
│   ├── auth/                      # 登录 / 注册
│   ├── workflow/                  # 文档加工流程页面
│   │   ├── DocumentLoad.vue           # 文档加载
│   │   ├── DocumentChunk.vue          # 文档切块
│   │   ├── DocumentEmbed.vue          # 文档嵌入
│   │   ├── CollectionFunc.vue         # 集合功能
│   │   ├── VectorStore.vue            # 向量存储
│   │   ├── VectorRetrieval.vue        # 相似度检索
│   │   └── DocumentRetrieval.vue      # 知识问答
│   ├── resource/                  # 资源管理页面
│   │   ├── LoadedDocuments.vue        # 加载文档管理
│   │   ├── ChunkedDocuments.vue       # 切块文档管理
│   │   ├── EmbeddedDocuments.vue      # 嵌入文档管理
│   │   ├── CollectionManage.vue       # 集合资源管理
│   │   └── VectorStores.vue           # 向量存储管理
│   └── config/                    # 配置管理页面
│       ├── Loaders.vue                # 加载器管理
│       ├── ChunkingStrategies.vue     # 切块策略管理
│       ├── EmbeddingModels.vue        # 嵌入模型管理
│       ├── RerankModels.vue           # Rerank 模型管理
│       ├── VectorDatabases.vue        # 向量数据库管理
│       ├── LLMConfig.vue              # LLM 模型管理
│       ├── PromptTemplateManage.vue   # 提示词模板管理
│       └── QAConfigDefaults.vue       # 知识问答配置
├── components/                     # 可复用组件
│   ├── layouts/                   # 布局组件（MainLayout / Menu）
│   ├── ui/                        # 通用 UI 组件（Dialog / Toast / JsonEditor）
│   ├── workflow/                  # 工作流组件（AnswerRenderer / StreamItem 等）
│   ├── editors/                   # 编辑器组件（MarkdownEditor）
│   └── collection/                # 集合组件（CreateCollectionWizard）
├── services/                       # API 请求层（基于 Axios 封装）
├── router/                         # 路由配置
├── composables/                    # Vue Composables
├── utils/                          # 工具函数
├── types/                          # TypeScript 类型定义
└── styles/                         # 全局样式
```

### 前端路由设计

| 模块 | 路径 | 说明 |
|------|------|------|
| **文档加工** | `/function/*` | 文档加载 → 切块 → 嵌入 → 存储检索 → 问答 |
| **资源管理** | `/resource/*` | 管理各阶段产出的文档和数据 |
| **配置管理** | `/config/*` | 管理加载器、切块策略、模型等配置 |

## 核心设计模式

## 迁移说明

如果你之前已经在仓库内运行过旧版本，可按需手动迁移：

- `data/db/` -> `$RAGWB_DATA_DIR/db/`
- `data/docs/` -> `$RAGWB_DATA_DIR/docs/`
- `data/collection_meta/` -> `$RAGWB_DATA_DIR/collection_meta/`
- `data/temp/` 建议直接删除，不必迁移
- `api/tokenizer/` 建议删除后按需重新下载，或移动到 `$RAGWB_CACHE_DIR/tokenizer/`

### 工厂模式（策略注册）

所有可插拔组件（加载器、切块器、嵌入器、向量数据库、Rerank 模型）均采用工厂模式，实现统一接口、动态注册：

```
strategy_type/
├── factory/
│   ├── base.py          # 抽象基类，定义统一接口
│   └── factory.py       # 工厂类，负责注册和获取策略实例
└── strategies/
    ├── strategy_a.py    # 具体策略实现 A
    └── strategy_b.py    # 具体策略实现 B
```

**新增策略步骤：**
1. 在 `strategies/` 下创建策略类，继承 `factory/base.py` 中的基类
2. 在 `factory/factory.py` 中注册新策略
3. 在 `schemas/document/` 中添加对应的参数模型

### Controller-Service 分层

- **Controller 层**（`controller/`）：处理 HTTP 请求参数解析与响应封装
- **Service 层**（`services/`）：包含核心业务逻辑，调用策略工厂和数据库模型
- **全异步**：所有数据库和 I/O 操作强制使用 async/await

## 支持的策略组件

### 文档加载器

| 加载器 | 格式 |
|--------|------|
| PyMuPDF | PDF |
| python-docx / docx2txt | DOCX |
| python-pptx / UnstructuredPPTX | PPTX |
| UnstructuredExcel / CSV | Excel / CSV |
| JSON / JSONL | JSON |
| Text | TXT |
| PyMuPDF4LLM | PDF（Markdown 转换） |

### 切块策略

| 策略 | 说明 |
|------|------|
| Simple Chunk | 按固定大小和重叠切块 |
| Layered Chunk | 分层切块（标题 / 段落级别） |
| Semantic Chunk | 基于语义相似度切块 |
| No Chunk | 不切块，保留原文 |

### 嵌入模型

| 模型 | 说明 |
|------|------|
| HuggingFace | 本地模型，支持 BGE 等开源模型 |
| Alibaba Cloud (DashScope) | 阿里云通义嵌入 |
| ZhipuAI | 智谱 AI 嵌入 |

### 向量数据库

| 数据库 | 说明 |
|--------|------|
| Milvus Standalone | 默认，高性能分布式向量数据库 |
| Chroma | 轻量级嵌入式向量数据库 |
| DashVector | 阿里云向量检索服务 |

### LLM 提供商

| 提供商 | 说明 |
|--------|------|
| OpenAI | GPT 系列 |
| DeepSeek | DeepSeek 系列 |
| Alibaba (DashScope) | 通义千问 |
| ZhipuAI | 智谱 GLM 系列 |
| ByteDance | 豆包系列 |

### Rerank 模型

| 模型 | 说明 |
|------|------|
| Alibaba Rerank | 阿里云重排序 |
| ZhipuAI Rerank | 智谱重排序 |
| Local Rerank | 本地模型重排序 |

## 开发指南

### 代码质量

```bash
# 后端 Lint
cd api
uv run ruff check src/
uv run black src/

# 前端 Lint & 构建
cd web
npm run lint
npm run build
```

### 环境配置

**后端（api/.env）：**
```bash
cp api/.env.example api/.env
# 配置数据库连接、Redis、各云服务 API Key
```

**前端（web/.env）：**
```bash
cp web/.env.example web/.env
# 默认配置 VITE_API_URL=http://localhost:8080
```

### 运维脚本

```bash
# 环境检查
./scripts/check/check.sh

# PyTorch 安装（自动识别平台）
./scripts/setup/install.sh

# 数据库备份
./scripts/backup/backup_db.sh

# 停止所有服务
./scripts/stop/stop.sh

# 清理临时文件
./scripts/clean/clean.sh
```

## License

MIT
