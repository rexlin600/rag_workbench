# Graphrag App — RAG 应用

独立 RAG 应用：知识问答、多轮记忆、流式输出、LangGraph DAG 编排。

## 服务定位

- 拥有自己的用户 / 鉴权 / LLM / Embedding / Rerank / Search 配置（与 doc_studio 完全独立）
- 内嵌 engine 运行时（embed / rerank / search / tokenizer），**不依赖 doc_studio 的任何 API**
- LangGraph DAG：`resolve_config → classify_intent → [early_return | build_memory → rewrite_query → retrieve → END]`

## 目录结构

```
graphrag_app/
├── src/graphrag_app/                    # ★ Python src layout（pyproject.toml / uv.lock / setup.sh 在此）
│   ├── main.py                          # FastAPI 入口（port 8080）
│   ├── core/                            # config, database, cache, auth, logger
│   ├── engine/                          # ★ 内嵌运行时：llm/, embed/, rerank/, search/, tokenizer/
│   ├── models/                          # ORM: user, llm_config, embedding_config, rerank_config,
│   │                                    #       search_config, prompt_template, qa_config_defaults,
│   │                                    #       chat_session, message, message_retrieval_detail
│   ├── schemas/                         # Pydantic + runtime_config dataclass
│   ├── routers/                         # auth/, chat/, configuration/
│   ├── services/                        # auth, chat, configuration, memory, retrieval
│   ├── graph/                           # LangGraph DAG 节点
│   └── utils/                           # tokenizer_util, runtime_paths_util, ...
├── web/                                 # Vue 3 前端
├── sql/init.sql                         # 10 张表 + 种子数据
├── setup.sh                             # 一键安装脚本
└── backup.sh                            # 数据库备份脚本（写入 init.sql）
```

## 快速开始

### 后端

```bash
cd graphrag_app/src/graphrag_app
uv sync                                  # 安装主依赖（含 torch / transformers）
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload --timeout-graceful-shutdown 3
```

### 前端

```bash
cd graphrag_app/web
npm install && npm run dev
```

### 数据库初始化

```bash
createdb graphrag_app
psql -d graphrag_app -f graphrag_app/sql/init.sql
```

> `init.sql` 包含 `COPY ... FROM stdin` 语法，必须用 `psql` 命令行执行；DBeaver / Navicat 等 GUI 不支持。

### 备份数据库

```bash
cd graphrag_app
./backup.sh
```

会用 `pg_dump --clean --if-exists --exclude-table-data=...` 重写 `sql/init.sql`：保留全部表结构和种子数据，**但跳过 `chat_sessions` / `messages` / `message_retrieval_details` 这三张运行时表的数据**。

## 运行时目录

| 环境变量 | 用途 | 默认（macOS）|
|---|---|---|
| `RAGWB_DATA_DIR` | DB 落地、文档落地 | `~/Library/Application Support/RAG Workbench` |
| `RAGWB_CACHE_DIR` | tokenizer / HuggingFace 模型缓存 | `~/Library/Caches/RAG Workbench` |
| `RAGWB_LOG_DIR` | API 日志、脚本日志 | `~/Library/Logs/RAG Workbench` |
| `HF_ENDPOINT` | HuggingFace 镜像（国内推荐 `https://hf-mirror.com`） | `https://huggingface.co` |

HuggingFace 环境变量（`HF_HOME` / `HF_HUB_CACHE` / `SENTENCE_TRANSFORMERS_HOME`）由 `main.py` 在所有 HF 库 import 之前自动设置到 `RAGWB_CACHE_DIR/huggingface/`。

## Tokenizer 策略

`graphrag.llm_config` 和 `graphrag.rerank_config` 表新增 `tokenizer_path` 列：

- 显式 DB 配置优先（NULL 时退化到 `cl100k_base`）
- 在线 provider 全部映射到 `cl100k_base`，走 tiktoken，零 HF 下载
- 调用链：`count_llm_tokens(text, provider, model_name, tokenizer_path)` 将 DB 字段一路下传到计数函数

迁移 SQL（手动执行）：

```sql
ALTER TABLE graphrag.llm_config    ADD COLUMN IF NOT EXISTS tokenizer_path varchar(256);
ALTER TABLE graphrag.rerank_config ADD COLUMN IF NOT EXISTS tokenizer_path varchar(256);
UPDATE graphrag.llm_config    SET tokenizer_path = 'cl100k_base' WHERE tokenizer_path IS NULL;
UPDATE graphrag.rerank_config SET tokenizer_path = 'cl100k_base' WHERE tokenizer_path IS NULL;
UPDATE graphrag.embedding_config SET tokenizer_path = 'cl100k_base' WHERE is_local = false;
```

## 鉴权

- Bearer JWT，每次认证请求服务端**滑动续期**：新 token 经 `X-Access-Token` 响应头返回
- 旧 token 在 Redis 保留 30s 宽限期，避免并发请求 race
- CORS `expose_headers` 显式声明 `X-Access-Token`，浏览器允许 JS 读取

## 检索管线

`retrieve` 节点内部：

```
原始问题
  ↓ [查询扩展（独立 ExpansionScene LLM）]
asyncio.gather 多路并行向量召回
  ↓ RRF 融合去重（retrieve_n 候选池）
[Rerank 精排]
  ↓
Top-N 输出
```

关键配置（`QAConfigDefaults`）：

| 字段 | 含义 |
|---|---|
| `top_k` | 最终输出条数（无 Rerank 时直接截取） |
| `retrieve_n` | RRF 融合候选池大小（供 Rerank 精排） |
| `recall_top_k` | 单路向量召回数（开启 Rerank 时扩大召回窗口） |
| `expansion_scene.llm_config_id` | 查询扩展独立使用的 LLM |

## 数据模型（schema = `graphrag`）

| 表 | 用途 |
|---|---|
| `users` | 用户 / 鉴权 |
| `llm_config` | LLM 配置（含 `tokenizer_path`） |
| `embedding_config` | embedding 配置（含 `tokenizer_path` / `is_local`） |
| `rerank_config` | rerank 配置（含 `tokenizer_path`） |
| `search_config` | 检索配置 |
| `prompt_template` | 提示词模板 |
| `qa_config_defaults` | 默认 QA 配置 |
| `chat_sessions` | 会话 |
| `messages` | 消息 |
| `message_retrieval_details` | 检索详情 |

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
- `pyproject.toml` 已不区分 optional extras（除 `dev`），`uv sync` 一次装齐
