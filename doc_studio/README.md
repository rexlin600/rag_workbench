# DocStudio — 文档工作室

文档加工平台：文档加载 / 切块 / 嵌入（向量化）/ 入库 / 资源管理。

## 服务定位

只做两件事：

1. **数据加工** — 文档加载 → 切块 → 嵌入 → 入库
2. **资源管理** — 集合 / 切片 / 文档 / 向量数据的查看和管理

不承担对话、检索、Rerank、评估 —— 那是 `graphrag_app` 的职责。

## 目录结构

```
doc_studio/
├── src/doc_studio/                      # ★ Python src layout（pyproject.toml / uv.lock / setup.sh 在此）
│   ├── main.py                          # FastAPI 入口（port 8080）
│   ├── core/                            # config, database, cache, auth, logger
│   ├── models/                          # ORM: user, embedding_model, vector_database,
│   │                                    #       document_loader, chunking_strategy, collection_metadata,
│   │                                    #       llm_config
│   ├── schemas/                         # Pydantic: auth/, configuration/, pipeline/, resource/
│   ├── routers/                         # 路由: auth/, configuration/, pipeline/, resource/
│   ├── services/                        # 业务: auth, configuration, pipeline (engine/embed/loader/chunk/collection)
│   └── utils/                           # 工具: tokenizer_util, runtime_paths_util, ...
├── web/                                 # Vue 3 前端
├── sql/init.sql                         # 6 张表 + 种子数据
├── setup.sh                             # 一键安装脚本
└── backup.sh                            # 数据库备份脚本（写入 init.sql）
```

## 快速开始

### 后端

```bash
cd doc_studio/src/doc_studio
uv sync                                  # 安装主依赖
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload --timeout-graceful-shutdown 3
```

### 前端

```bash
cd doc_studio/web
npm install && npm run dev
```

### 数据库初始化

```bash
createdb doc_studio
psql -d doc_studio -f doc_studio/sql/init.sql
```

> `init.sql` 包含 `COPY ... FROM stdin` 语法，必须用 `psql` 命令行执行；DBeaver / Navicat 等 GUI 不支持，会报 *"COPY commands are only supported using the CopyManager API"*。

### 备份数据库

```bash
cd doc_studio
./backup.sh
```

会用 `pg_dump --clean --if-exists` 重写 `sql/init.sql`，保留全部表结构和种子数据。

## 运行时目录

模型缓存、临时文件、日志、文档落地默认走平台用户目录，可通过环境变量覆盖：

| 环境变量 | 用途 | 默认（macOS）|
|---|---|---|
| `RAGWB_DATA_DIR` | 加载/切块/嵌入中间文件、collection metadata、文档落地 | `~/Library/Application Support/RAG Workbench` |
| `RAGWB_CACHE_DIR` | tokenizer / HuggingFace 模型缓存、临时 IO | `~/Library/Caches/RAG Workbench` |
| `RAGWB_LOG_DIR` | API 日志、脚本日志 | `~/Library/Logs/RAG Workbench` |
| `TOKENIZER_CACHE_DIR` | （可选）显式指定 tokenizer 缓存路径 | 默认在 `RAGWB_CACHE_DIR/tokenizer/` |
| `HF_ENDPOINT` | HuggingFace 镜像（国内推荐 `https://hf-mirror.com`） | `https://huggingface.co` |

HuggingFace 相关环境变量（`HF_HOME` / `HF_HUB_CACHE` / `SENTENCE_TRANSFORMERS_HOME`）由 `main.py` 在所有 HF 库 import 之前自动设置到 `RAGWB_CACHE_DIR/huggingface/`，避免模型下载到工程目录。

## Tokenizer 策略

**在线 provider（DashScope / Z.ai / OpenAI 等）零 HuggingFace 依赖**：

- 所有在线模型的 `tokenizer_path = cl100k_base`，走 tiktoken 估算（毫秒级，零下载）
- 本地 HuggingFace embedding（如 `bge-m3`）仍走真 tokenizer，必要时下载推理权重
- factory 已按需 import：选择阿里云/智谱时不会触发 `transformers / torch` 加载

CJK 上 cl100k_base 与厂商真 tokenizer 有 ~10% 偏差，对切块预算 / 批处理上限足够安全。

## 嵌入流式接口

`POST /api/v1/embed-document/stream` 返回 SSE，事件类型：

| 类型 | 字段 | 说明 |
|---|---|---|
| `started` | `total`, `provider`, `model`, `dimension` | 进入耗时阶段前推送，前端立即从 0/0 转为 0/total |
| `preprocessing` | `current`, `total` | 预处理（token 计数 + 截断），每 500 条推一次 |
| `batch` | `batch_index`, `current`, `total`, `batch_size`, `sub_range`, `latency_ms` | 每完成一个子批立即推送（乱序到达） |
| `done` / `error` | - | 终态 |

策略侧：

- 阿里云 DashScope text-embedding-v3/v4 默认 `api_batch_size=25`、`concurrent_threads=3`
- 429 限流：基础等待 30s × 2^attempt + jitter，避免雷霆群
- 子批粒度乱序 yield，UI 进度条实时刷新

## 向量存储流式接口

`POST /api/v1/vector-store/stream` 返回 SSE，事件类型：

| 类型 | 字段 |
|---|---|
| `batch` | `batch_index`, `stored_count`, `total_count`, `batch_size` |
| `done` | `stored_count`, `total_count`, `failed_count`, `duration` |
| `error` | `message` |

前端 `VectorStore.vue` 已切到此接口，存储进度实时显示。

## 数据模型（schema: `platform`，7 张表）

| 表 | 用途 |
|---|---|
| `users` | 用户 / 鉴权 |
| `embedding_models` | embedding 模型注册表（含 `tokenizer_path` / `is_local`） |
| `vector_database` | 向量数据库连接配置（Milvus / Chroma / DashVector） |
| `document_loaders` | 文档加载器策略注册（15 种格式） |
| `chunking_strategies` | 切块策略注册（simple / layered / semantic / parent_child / no_chunk） |
| `collection_metadata` | Collection 与 embedding 模型的绑定关系（含 `enable_hybrid_search` / `enable_parent_child`） |
| `llm_config` | LLM 配置管理（provider / model_name / parameters，支持 OpenAI / Anthropic / Doubao / DeepSeek / AliCloud 等） |

## 鉴权

- Bearer JWT，每次认证请求服务端**滑动续期**：签发新 token 经 `X-Access-Token` 响应头返回，前端 axios 拦截器自动写入 `localStorage`
- 旧 token 在 Redis 保留 30s 宽限期，避免并发请求 race
- CORS `expose_headers` 显式声明 `X-Access-Token`，浏览器允许 JS 读取

## 开发命令

```bash
uv sync --extra dev                      # 安装开发依赖
uv run pytest                            # 运行测试
uv run ruff check .                      # 代码检查
uv run black .                           # 格式化

# 前端
cd web
npm run dev                              # 开发服务器
npm run build                            # 生产构建
npm run lint                             # 代码检查
```

## 安全注意事项

- 生产环境必须改 `JWT_SECRET_KEY`
- `.env` 不要提交到版本控制
- `pyproject.toml` 已不区分 optional extras，`uv sync` 一次装齐
