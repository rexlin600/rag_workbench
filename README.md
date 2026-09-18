# RAG Workbench

文档加工与知识问答工作台。一套代码、一个 FastAPI、一个 Vue SPA、一张 PostgreSQL 库（业务表全部在 `public`）。

登录一次即可使用文档加工管道与知识问答。

## 项目结构

```
rag_workbench/
├── docker-compose.yml       # 基础环境 Compose (PostgreSQL, Redis, Neo4j, Milvus)
├── start-infra.sh           # 一键启动基础环境快捷脚本
├── scripts/                 # install / backup / infra
├── sql/
│   ├── schema.sql           # 仅 DDL（统一 public 业务表）
│   └── init.sql             # 仅目录型种子（不含会话 / eval 运行史）
├── docs/                    # 设计稿与迭代规格（superpowers）
├── src/rag_workbench/
│   ├── core/                # 配置、鉴权、数据库、缓存
│   ├── engine/              # 加载 / 切块 / 嵌入 / 向量 / LLM / Rerank / 稀疏编码
│   ├── models/              # 共享 ORM（sys_user / llm / embedding / vector / rerank / prompt / web search）
│   ├── studio/              # 文档加工流水线与集合管理
│   ├── rag/                 # 问答、评测、LangGraph
│   ├── main.py
│   └── start-local.sh       # 只起后端 :8080
├── web/
│   └── start-local.sh       # 只起前端 :9999
├── README.md
└── 功能迭代计划.md
```

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.10+ / FastAPI / SQLModel / PostgreSQL / Redis / LangGraph |
| 前端 | Vue 3 / Vite / TypeScript / Tailwind CSS / Pinia |
| 向量数据库 | Milvus / Chroma / DashVector |
| 图存储（实验） | Neo4j（可选；业务经 `GraphStore`，默认关图检索） |
| 包管理 | uv（后端）/ npm（前端）|

## 环境要求

- Python >= 3.10（< 3.13）
- Node.js >= 20
- PostgreSQL 13+（需 `vector` 扩展）
- Redis 6+
- [uv](https://docs.astral.sh/uv/)

## 安装

```bash
./scripts/install.sh
```

会同步后端 `.venv`、必要时安装 spaCy 模型，并安装 `web/` 前端依赖。可用 `SKIP_FRONTEND=1` 只装后端。

## 基础环境一键启动 (Docker)

工程支持使用 Docker Compose 一键拉起运行所需的全部外部基础设施（PostgreSQL + pgvector、Redis、Neo4j、Milvus 全套及 Milvus Web 管理端 Attu）：

```bash
# 一键启动所有基础组件（含 Attu）并等待健康检查就绪
./start-infra.sh
# 或
./scripts/infra.sh up

# 查看组件容器运行状态与端口健康度
./scripts/infra.sh status

# 查看指定组件日志（如 postgres / redis / neo4j / milvus / attu）
./scripts/infra.sh logs [service]

# 停止基础环境
./scripts/infra.sh down
```

> **注意与说明**：
> - 数据库账号、密码、端口与 `.env` 完全对齐（默认 PostgreSQL 密码 `123456`，Redis 默认免密，Neo4j 默认免密/可通过 `NEO4J_PASSWORD` 开启认证）。
> - Milvus Web 控制台 **Attu** 默认启动，访问地址为：`http://localhost:8005`。
> - PostgreSQL 容器首次启动时会自动执行 `sql/schema.sql` 和 `sql/init.sql`，无需手动建库。
> - 如需在容器运行中重新导入或重置种子数据，可执行 `./scripts/infra.sh init-db`。

## 数据库

库名：`rag_workbench`。业务表在 **`public`**。仓库只维护两份 SQL：`schema.sql`（DDL）与 `init.sql`（目录种子）。

表名按域加前缀：`sys_` 系统主体、`cfg_` 共享配置、`studio_` 文档加工、`rag_` 问答、`eval_` 评测。列名不改（例如 `eval_runs.llm_config_id`）。

```bash
createdb rag_workbench
psql -d rag_workbench -f sql/schema.sql
psql -d rag_workbench -f sql/init.sql
```

`schema.sql` 会删除并重建本应用业务表（不 `DROP SCHEMA public`，也不动 `platform` / `graphrag` 等其它 schema）。DROP 同时包含无前缀旧表名，便于从旧结构重建。随后 `init.sql` 写入默认用户、LLM / Embedding / 向量库、loader、切块、prompt、问答默认、rerank、web search。不含会话、评测运行史、collection 实例。

若 DataGrip 里上一次执行失败，先 `ROLLBACK` 再整份重跑 `schema.sql` → `init.sql`。历史会话等运行时数据请自行备份；仓库不再提供跨 schema 迁移脚本。

## 启动

没有根目录一键前后端脚本。开两个终端：

```bash
# 终端 1 — 后端 API
src/rag_workbench/start-local.sh

# 终端 2 — 前端
web/start-local.sh
```

| 服务 | 地址 |
|---|---|
| 前端 | http://127.0.0.1:9999 |
| API | http://127.0.0.1:8080 |
| API 文档 | http://127.0.0.1:8080/docs （Scalar，不是 Swagger） |

改端口时同步：`src/rag_workbench/.env` 的 `PORT` / `CORS_ORIGINS`，以及 `web/.env` 的 `VITE_DEV_PORT` / `VITE_API_URL`。`SKIP_SYNC=1` 可跳过启动前的依赖安装。

## 侧栏与默认路由

前端默认进入 `/workbench/qna`（知识问答）。侧栏分组：

| 分组 | 内容 |
|---|---|
| 知识问答 | `/workbench/qna` |
| 问答配置 | 问答编排、长期记忆 |
| 问答评估 | 评测数据、评测任务、评测分析 |
| 文档加工 | 文档加载 → 切块 → 嵌入 → 向量写入 → 集合管理 |
| AI 配置 | 大语言模型 / 嵌入模型 / 向量数据库 / 重排序 / 提示词 / 联网检索 |

系统账号可访问加工、评测与配置；普通用户默认使用知识问答。

配置页拆成两套：AI 配置挂在 `/ai-config/*`；问答编排 / 长期记忆归入 `/qa-config/*` 与记忆管理页。旧路径 `/configuration/*`、`/resource/*` 会重定向到对应新路径。

## 问答主链（摘要）

`意图 → 记忆预加载 → 规划检索 → 稠密∥稀疏 → RRF（可选锚点保底）→ Rerank（父窗）→ Top-K → 父块注入 → 生成`。

- 混合检索 = 双路全库召回 + 客户端 RRF；本地空结果才 Web 降级。
- DashVector 稀疏侧使用 **DashText BM25**（文档/查询分侧编码）；换编码器后需重建或全量重写 hybrid 集合的 `sparse_vector`。
- 父子切块开启时：检索只打子块；精排可用父块局部窗口；生成前再按 window/full 注入父块。
- 切块策略共 6 种：不切块、递归、Markdown 标题、语义、父子、按记录。
- 最终进模型条数统一为 **Top-K**（开启精排时精排亦截取为 K）。

细节与路线图见 [功能迭代计划.md](./功能迭代计划.md)。

## 开发

```bash
# 后端测试（在 src/rag_workbench 下，PYTHONPATH 含 src）
cd src/rag_workbench
uv run pytest

# 前端
cd web
npm run dev
npm run build
```

## 运行时目录

| 变量 | 用途 | 默认（macOS） |
|---|---|---|
| `RAGWB_DATA_DIR` | DB 落地 / 文档落地 / 中间文件 | `~/Library/Application Support/RAG Workbench` |
| `RAGWB_CACHE_DIR` | tokenizer / HuggingFace 模型缓存 | `~/Library/Caches/RAG Workbench` |
| `RAGWB_LOG_DIR` | API 日志 / 脚本日志 | `~/Library/Logs/RAG Workbench` |
| `HF_ENDPOINT` | HuggingFace 镜像，国内推荐 `https://hf-mirror.com` | `https://huggingface.co` |

Linux 默认目录分别为 `~/.local/share/rag-workbench`、`~/.cache/rag-workbench`、`~/.local/state/rag-workbench`。

`main.py` 启动时会把 `HF_HOME` / `HF_HUB_CACHE` / `SENTENCE_TRANSFORMERS_HOME` 指到 `RAGWB_CACHE_DIR/huggingface/`，避免模型下载到工程目录。

## GraphRAG G0（实验）

- 问答侧已预留 `graph_retrieve`，**默认关闭**；开启前需配置 `NEO4J_*`（或使用 Memory 策略做单测）。
- 图块经 must-recall 保送进候选，**不做**与向量等权的三路 RRF（加权融合属后续阶段）。
- 评测题可标 `query_kind`（`single` / `multi` / `global`），分析页按题型分组。已有库需手工 `ALTER` 加列（见发布说明；`schema.sql` 仅保留 CREATE）。
- 设计与实现计划见 `docs/superpowers/specs/2026-09-16-graphrag-g0-design.md`。
- 图检索 UI 默认：关、跳数 `2`、块数 `20`、存储 `memory`（未落库字段加载时自动补齐）。

## Tokenizer 策略

- **在线 provider（DashScope / Z.ai / OpenAI 等）零 HuggingFace 依赖** — 全部走 tiktoken `cl100k_base`
- 本地 HuggingFace embedding 仍走真 tokenizer（需要推理权重）
- Factory 按需 import：选择阿里云时不会触发 `transformers / torch` 加载
- Embedding/LLM/Rerank 的 tokenizer_path 均以 DB 配置为准，NULL 退化到 `cl100k_base`

## 鉴权

- Bearer JWT，`JWT_ISSUER=rag_workbench`
- Redis key 前缀 `ragwb:auth:token:` / `ragwb:auth:user:`
- 每次认证请求滑动续期，新 token 经 `X-Access-Token` 返回
- 切过旧服务后需要重新登录

## 安全

生产环境部署前必须修改 `JWT_SECRET_KEY`。`.env` 不要提交到版本控制。

## 许可证

MIT
