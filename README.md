# RAG Workbench

可视化 RAG 系统，支持文档处理、知识问答、多轮对话、检索增强生成。

## 项目结构

```
rag_workbench/
├── doc_studio/      ← 文档工作室 — 文档加载/切块/嵌入/入库   （详见 doc_studio/README.md）
└── graphrag_app/    ← RAG 应用 — 对话/检索/多轮记忆/评估      （详见 graphrag_app/README.md）
```

两个服务**完全独立**：各自拥有数据库、前端、engine 运行时，可单独部署，互不依赖。

服务级文档：
- [doc_studio/README.md](./doc_studio/README.md) — 文档加工平台
- [graphrag_app/README.md](./graphrag_app/README.md) — RAG 应用

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.10+ / FastAPI / SQLModel / PostgreSQL / Redis |
| 前端 | Vue 3 / Vite / TypeScript / Tailwind CSS / Pinia |
| 向量数据库 | Milvus / Chroma / DashVector |
| 包管理 | uv（后端）/ npm（前端）|

## 快速开始

### 环境要求

- Python >= 3.10
- Node.js >= 20
- PostgreSQL 13+
- Redis 6+
- [uv](https://docs.astral.sh/uv/)（Python 包管理器）

### 一键安装

```bash
# DocStudio
cd doc_studio/src/doc_studio && ./setup.sh

# Graphrag App
cd graphrag_app/src/graphrag_app && ./setup.sh
```

### 数据库初始化

```bash
# DocStudio（7 张表 + 种子数据）
createdb doc_studio
psql -d doc_studio -f doc_studio/sql/init.sql

# Graphrag App（17 张表 + 种子数据）
createdb graphrag_app
psql -d graphrag_app -f graphrag_app/sql/init.sql
```

### 启动服务

```bash
# DocStudio
cd doc_studio/src/doc_studio
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload

# Graphrag App
cd graphrag_app/src/graphrag_app
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

### 启动前端

```bash
# DocStudio
cd doc_studio/web && npm run dev

# Graphrag App
cd graphrag_app/web && npm run dev
```

## 访问地址

| 服务 | API | API 文档 |
|------|-----|----------|
| DocStudio | http://localhost:8080 | http://localhost:8080/docs |
| Graphrag App | http://localhost:8080 | http://localhost:8080/docs |

> 两个服务默认均使用 port 8080，独立部署时互不影响。

## 服务职责

### DocStudio — 文档工作室

文档加工平台，只做两件事：

1. **数据加工** — 文档加载 → 切块 → 嵌入（向量化）→ 入库
2. **资源管理** — 集合/切片/文档/向量数据的查看和管理

数据库：`doc_studio`（7 张表：users, embedding_models, vector_database, document_loaders, chunking_strategies, collection_metadata, llm_config）

### Graphrag App — RAG 应用

独立 RAG 应用：

- 拥有自己的用户、认证、LLM/Embedding/Rerank/Search 配置
- 多轮对话、多轮记忆、流式输出
- LangGraph DAG 编排
- 内嵌 engine 运行时，不依赖 DocStudio 的任何 API
- 检索管线：查询扩展（独立 LLM）→ 多路并行向量召回 → RRF 融合 → Rerank → Top-N → 长上下文重排（V 形 / LITM）→ LLM 生成 → Self-RAG 自检

数据库：`graphrag_app`（17 张表：users, llm_config, embedding_config, rerank_config, prompt_template, qa_config_defaults, chat_sessions, messages, message_retrieval_details, user_memory_profiles, vector_database, web_search_config, eval_sets, eval_set_items, eval_config, eval_runs, eval_run_items）

## 开发指南

### 后端

```bash
cd doc_studio/src/doc_studio      # 或 graphrag_app/src/graphrag_app
uv sync --extra dev               # 安装开发依赖
uv run pytest                     # 运行测试
uv run ruff check .               # 代码检查
uv run black .                    # 格式化
```

### 前端

```bash
cd doc_studio/web                 # 或 graphrag_app/web
npm install
npm run dev                       # 开发服务器
npm run build                     # 生产构建
npm run lint                      # 代码检查
```

## 运行时目录（公共约定）

两个服务共享以下环境变量约定：

| 变量 | 用途 | 默认（macOS） |
|---|---|---|
| `RAGWB_DATA_DIR` | DB 落地 / 文档落地 / 中间文件 | `~/Library/Application Support/RAG Workbench` |
| `RAGWB_CACHE_DIR` | tokenizer / HuggingFace 模型缓存 | `~/Library/Caches/RAG Workbench` |
| `RAGWB_LOG_DIR` | API 日志 / 脚本日志 | `~/Library/Logs/RAG Workbench` |
| `HF_ENDPOINT` | HuggingFace 镜像，国内推荐 `https://hf-mirror.com` | `https://huggingface.co` |

Linux 默认目录分别为 `~/.local/share/rag-workbench`、`~/.cache/rag-workbench`、`~/.local/state/rag-workbench`。

`main.py` 启动时自动把 `HF_HOME` / `HF_HUB_CACHE` / `SENTENCE_TRANSFORMERS_HOME` 重定向到 `RAGWB_CACHE_DIR/huggingface/`，避免模型下载到工程目录。

## Tokenizer 策略

- **在线 provider（DashScope / Z.ai / OpenAI 等）零 HuggingFace 依赖** — 全部走 tiktoken `cl100k_base`
- 本地 HuggingFace embedding 仍走真 tokenizer（需要推理权重）
- Factory 按需 import：选择阿里云时不会触发 `transformers / torch` 加载
- Embedding/LLM/Rerank 的 tokenizer_path 均以 DB 配置为准，NULL 退化到 `cl100k_base`

## 鉴权

- Bearer JWT，每次认证请求服务端**滑动续期**，新 token 经 `X-Access-Token` 响应头返回，axios 拦截器自动写入 `localStorage`
- 旧 token 在 Redis 保留 30s 宽限期，避免并发 race
- CORS `expose_headers` 显式声明 `X-Access-Token`，浏览器允许 JS 读取

## 安全注意事项

生产环境部署前必须修改：
- `JWT_SECRET_KEY` — 使用强随机密钥
- `.env` 文件不要提交到版本控制

## 许可证

MIT
