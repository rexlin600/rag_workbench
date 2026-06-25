# Graphrag App — RAG 应用

独立 RAG 应用：知识问答、多轮记忆、流式输出、LangGraph DAG 编排。

## 服务定位

- 拥有自己的用户 / 鉴权 / LLM / Embedding / Rerank / Search 配置（与 doc_studio 完全独立）
- 内嵌 engine 运行时（embed / rerank / search / tokenizer），**不依赖 doc_studio 的任何 API**
- LangGraph DAG：`resolve_config → classify_intent → [early_return | build_memory → rewrite_query → retrieve → END]`
- 后生成管线（LangGraph 之外）：`_build_prompts（LITM 重排）→ LLM 生成 → Self-RAG 自检 → 响应`

## 目录结构

```
graphrag_app/
├── src/graphrag_app/                    # ★ Python src layout（pyproject.toml / uv.lock / setup.sh 在此）
│   ├── main.py                          # FastAPI 入口（port 8080）
│   ├── core/                            # config, database, cache, auth, logger
│   ├── engine/                          # ★ 内嵌运行时：llm/, embed/, rerank/, search/, tokenizer/, websearch/, eval/, bm25/
│   ├── models/                          # ORM: user, llm_config, embedding_config, rerank_config,
│   │                                    #       prompt_template, qa_config_defaults,
│   │                                    #       chat_session, message, message_retrieval_detail,
│   │                                    #       user_memory_profile, vector_database, web_search_config,
│   │                                    #       eval_set, eval_set_item, eval_config, eval_run, eval_run_item
│   ├── schemas/                         # Pydantic + runtime_config dataclass
│   ├── routers/                         # auth/, chat/, configuration/, eval/
│   ├── services/                        # auth, chat, configuration, memory, retrieval, eval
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

> `init.sql` 包含 `COPY ... FROM stdin` 语法，必须用 `psql` 命令行执行；DBeaver / Navicat 等 GUI 不支持（报 *"COPY commands are only supported using the CopyManager API"*）。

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

## 完整 RAG 管线

```
问题输入
  ↓
[LangGraph DAG]
  ├── resolve_config（加载并缓存配置，TTL 30s）
  ├── classify_intent（意图路由）
  │     ├── early_return（quick_reply / no_retrieval）
  │     └── build_memory → rewrite_query → retrieve
  │
  │     [retrieve 节点内部]
  │       原始问题
  │         ↓ [查询扩展（独立 ExpansionScene LLM）]
  │       asyncio.gather 多路并行向量召回
  │         ↓ RRF 融合去重（retrieve_n 候选池）
  │       [Rerank 精排]
  │         ↓ Top-N 输出
  │       inject_parent → grade_documents → route_after_grading
  │         ├── crag_correct → crag_rewrite（CRAG 纠错换向）
  │         └── compress_context → conflict_check → complete
  ↓
[检索结果 + RAGState]
  ↓
_build_prompts（构建 LLM 上下文）
  ├── 去重 + Token 截断
  └── [长上下文重排 V 形 / Lost-in-the-Middle]（默认开启，chunk 数 > min_chunks 时生效）
  ↓
LLM 生成答案
  ↓
[Self-RAG 生成自检]（可选）
  ├── supported / partial → 直接返回
  └── unsupported → 非流式: 加固重生成（≤ max_retries 次）| 流式: 追加咨询说明
  ↓
返回答案 + DocumentQAStats（含 self_check_stats / conflict_stats / compression_stats）
```

### 关键配置（`QAConfigDefaults`）

| 分类 | 字段 | 含义 |
|---|---|---|
| 检索 | `top_k` | 最终输出条数（无 Rerank 时直接截取） |
| 检索 | `retrieve_n` | RRF 融合候选池大小（供 Rerank 精排） |
| 检索 | `recall_top_k` | 单路向量召回数（开启 Rerank 时扩大召回窗口） |
| 检索 | `expansion_scene.llm_config_id` | 查询扩展独立使用的 LLM |
| 上下文 | `compression_scene` | 上下文压缩（embedding 过滤 / LLM 抽取双模式） |
| 生成增强 | `context_reorder.enabled` | 是否开启长上下文 V 形重排（默认 `true`） |
| 生成增强 | `context_reorder.min_chunks` | 触发重排的最小 chunk 数（默认 `3`） |
| 生成增强 | `self_check.enabled` | 是否开启 Self-RAG 生成自检（默认 `false`） |
| 生成增强 | `self_check.max_retries` | 非流式加固重生成最大次数（0-2，默认 `1`） |
| 生成增强 | `self_check.llm_config_id` | 自检独立 LLM（留空时沿用应答 LLM） |

所有配置均在前端「问答默认配置」页（`/configuration`）统一管理，按场景分区展示：

| 区块 | 说明 |
|---|---|
| ① 基础 | 集合 / LLM / 检索参数 |
| ② 查询重写 | 重写开关 + LLM 选择 |
| ③ 查询扩展 | 扩展数量 + 独立 LLM |
| ④ 意图识别 | 自适应路由 + 意图 LLM |
| ⑤ 父块注入 | enable_parent_child + token 预算 |
| ⑥ 文档打分 | Grading + CRAG 纠错轮次 |
| ⑦ 上下文压缩 | 压缩模式 + 阈值 |
| ⑧ 冲突检测 | 冲突检测 LLM |
| ⑨ 长期记忆 | mem0 开关 + 记忆条数 |
| ⑩ Web 搜索 | 降级 Web Search provider |
| ⑪ 对话记忆 | 历史轮次 / 摘要阈值 |
| ⑫ 生成增强 | **长上下文重排** + **Self-RAG 自检** |

## 数据模型（schema = `graphrag`，17 张表）

### 基础配置

| 表 | 用途 |
|---|---|
| `users` | 用户 / 鉴权 |
| `llm_config` | LLM 配置（provider / model_name / parameters / `tokenizer_path`） |
| `embedding_config` | embedding 配置（`tokenizer_path` / `is_local`） |
| `rerank_config` | rerank 配置（`tokenizer_path`，支持本地 / 阿里云 / 智谱） |
| `vector_database` | 向量数据库连接配置（Milvus / Chroma / DashVector） |
| `web_search_config` | Web 搜索 provider 配置（Tavily / SerpAPI / Bing / 智谱 / 百炼 IQS） |
| `prompt_template` | 提示词模板（12+ 场景：意图识别 / 重写 / 扩展 / 打分 / 自检 / 冲突检测等） |
| `qa_config_defaults` | 默认 QA 配置（12 个区块：基础 / 重写 / 扩展 / 意图 / 父块 / 打分 / 压缩 / 冲突 / 记忆 / Web 搜索 / 对话记忆 / 生成增强） |

### 对话 / 检索

| 表 | 用途 |
|---|---|
| `chat_sessions` | 会话（title / summary / metadata，软删除） |
| `messages` | 消息（question / answer / role / `client_message_id` 去重） |
| `message_retrieval_details` | 检索详情（chunk_id / doc_id / score / `grading_label` / 父块映射） |
| `user_memory_profiles` | mem0 长期记忆 profile（user_id 级别，跨会话事实提取与注入） |

### 评测（Phase 3.4 RAGAS）

| 表 | 用途 |
|---|---|
| `eval_sets` | 评测数据集（name / description / size / `category_distribution`） |
| `eval_set_items` | 数据集题目（question / ground_truth / category / difficulty / expected_keywords） |
| `eval_config` | 全局评测配置（已作兜底，发起评测时优先 run 级别绑定） |
| `eval_runs` | 评测运行记录（`llm_config_id` / `collection_config` / status / 5 项指标均值） |
| `eval_run_items` | 逐题评测结果（faithfulness / answer_relevancy / context_precision / context_recall / answer_correctness） |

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
