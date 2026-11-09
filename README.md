# RAG Workbench

![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-%E2%89%A520-339933?logo=nodedotjs&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)
![Status](https://img.shields.io/badge/Status-active%20development-orange)

![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D?logo=vuedotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector%2018-4169E1?logo=postgresql&logoColor=white)
![Milvus](https://img.shields.io/badge/Milvus-3.0-00A1EA?logo=milvus&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-5.x-4581C3?logo=neo4j&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-6.x-DC382D?logo=redis&logoColor=white)
![RAGAS](https://img.shields.io/badge/Eval-RAGAS%200.3-7C3AED)
![Latest RAGAS](https://img.shields.io/badge/latest%20RAGAS%20score-0.900-2563EB)

**文档加工与知识问答工作台。** 一套代码、一个 FastAPI、一个 Vue SPA、一张 PostgreSQL 库，把「文档加载 → 切块 → 嵌入 → 向量写入 → 集合治理」的加工管道与「意图 → 规划检索 → 稠密∥稀疏 → RRF → 精排 → Top-K → 生成」的问答主链，收在同一套配置与同一个引擎抽象之下。

服务以**无状态 RAG 核心**的边界对外提供检索与生成能力：身份、会话、消息与记忆由调用方持有。

---

## 目录

- [特性](#特性)
- [架构总览](#架构总览)
- [快速开始](#快速开始)
- [配置](#配置)
- [使用](#使用)
- [测试](#测试)
- [项目结构](#项目结构)
- [检索主链](#检索主链)
- [评测](#评测)
- [运行时目录](#运行时目录)
- [已知限制与安全说明](#已知限制与安全说明)
- [文档](#文档)
- [贡献](#贡献)
- [许可证](#许可证)

---

## 特性

**文档加工**

- 🟢 **15 种加载器**：文本 / CSV / JSON / JSONL / TOML / XML / Markdown / RTF / Word / Excel / PPT / PDF；PDF 支持 PyMuPDF、Unstructured、PyMuPDF4LLM（结构保留转 Markdown）三条路径
- 🟢 **6 种切块策略**：不切块、递归、Markdown 标题、语义切块、父子切块（Small-to-Big）、按记录切分
- 🟢 **父子切块**：子块检索 → 父窗精排 → `window` / `full` 注入；父向量默认取子块向量均值，省一次嵌入 API 调用
- 🟢 **3 种向量库**：Milvus（生产/回归标准后端）、Chroma、DashVector —— 以显式**能力矩阵**分发，不做 try/except 探测
- 🟢 **任务可观察**：状态落库、进度事件流、孤儿任务回收、JSONL 原子写 + 字节偏移索引

**检索**

- 🟢 **双路全库混合检索**：稠密与稀疏各跑全库一路，客户端**加权 RRF** 融合（`k=60` 按排名不按分数；`dense_weight` / `sparse_weight` 可调，默认等权）
- 🟢 **原生稀疏**：Milvus 走服务端 BM25 Function，DashVector 走 DashText 分侧编码
- 🟢 **无统计锚点保底**：确定性选词 + 正文精确 token 校验，经 must-recall 通道进入精排池参与打分
- 🟢 **上下文预算治理**：hash 预筛 + 长度比剪枝 + hard/soft 双预算 + 字符级二分截断
- 🟢 **六模式检索族**：`vector` / `hybrid`（默认）/ `local` / `global` / `graph` / `mix` 全部上线——模式 = 检索路径的命名集合（4 条路径原语声明式组合），图路径可用性按产物登记判定，缺失自动收缩 fail-open 回 hybrid
- 🟢 **规划器路由**（可选）：`mode_routing.enabled` 开启后按问题特征自动选模式（宏观 → global、关系多跳 → graph），零 LLM 往返，路由值同走可用性收缩
- 🟢 **图检索索引增量更新**：实体/关系向量随图谱增量同步（活图快照 diff 现存行，只嵌入差异），同步完成后自动入队增量任务

**GraphRAG**

- 🟢 **通用图存储 + 领域适配层**：业务只依赖 `BaseGraphStorage` 与 `GraphDomainAdapter`，禁止写 Cypher
- 🟢 **确定性 ID**：实体/关系 id 为 `sha1` 派生，LLM 不产出 id → 重跑 upsert 天然幂等
- 🟢 **溯源强制**：每条实体/关系必须携带 `doc_id` + `chunk_id`，否则入图直接报错
- 🟢 **局部/全局检索**：`graph_local` 实体链接 → 受限展开 → 证据块（源文回捞 + text units 补充）；`graph_global` 轻图内核（双层关键词 + 实体/关系向量行召回 + 受限图扩展，LazyGraphRAG 路线，社区摘要体系已退役）
- 🟢 **图谱浏览与纠偏编辑**：`/pipeline/graph-explore` 页（cytoscape 子图可视化）+ 纠偏 API（编辑名称/类型/别名/描述、删除实体/关系、实体合并），纠偏联动同步图检索索引向量

**评测与治理**

- 🟢 **RAGAS 四指标** + 综合分 + P95 + 引用覆盖率；评测与问答**同链路**（同一个 `qa()`）
- 🟢 **独立 worker 进程**：`ingest`（图谱构建）与 `benchmark`（评测）各自 `FOR UPDATE SKIP LOCKED` 原子领取 + 心跳租约 + 超时回收
- 🟢 **配置驱动提示词**：提示词走库表，代码禁止内置语义补丁（见[工程宪法 §08](./docs/工程介绍.html#s8)）

---

## 架构总览

```mermaid
flowchart TB
    subgraph P["web/ 展现层"]
        direction LR
        P1["React 19 SPA"] --- P2["问答流程图（/qa/flow 配置态拓扑）"] --- P3["SSE 流式问答"] --- P4["评测分析图表"]
    end
    subgraph R["routers/ API 边界"]
        direction LR
        R1["ai_config"] --- R2["studio/*"] --- R3["rag/*"]
    end
    subgraph V["services/ 业务编排"]
        direction LR
        V1["DocumentQAService"] --- V2["search_service"] --- V3["GraphExtractService"] --- V4["PipelineJobManager"]
    end
    subgraph E["engine/ 可替换能力"]
        direction LR
        E1["loader"] --- E2["chunk"] --- E3["embed"] --- E4["vector"] --- E5["rerank"] --- E6["sparse / BM25"] --- E7["graph"] --- E8["llm"] --- E9["eval"]
    end
    subgraph C["core/ 基座"]
        direction LR
        C1["config"] --- C2["database"] --- C3["cache"] --- C4["rate_limit"] --- C5["middleware"]
    end
    P --> R --> V --> E --> C
```

依赖单向：`web → routers → schemas → services → engine → core`。业务层不直接依赖任何厂商 SDK。

> 完整架构说明、RRF/BM25 实现细节、GraphRAG 实现状态与评测数据，见 **[工程介绍](./docs/工程介绍.html)**。

---

## 快速开始

### 环境要求

| 依赖 | 版本 |
| --- | --- |
| Python | `>=3.10,<3.13` |
| Node.js | `>=20`（npm `>=9`） |
| PostgreSQL | 13+，需 `vector` 扩展（Compose 提供 pgvector 18） |
| Redis | 6+ |
| [uv](https://docs.astral.sh/uv/) | 最新版 |
| Docker + Compose v2 | 可选，用于一键起基础设施 |

### 安装

```bash
./backend/scripts/install.sh

# 只同步后端 / 前端依赖
./backend/scripts/install.sh ensure-backend
./backend/scripts/install.sh ensure-frontend
```

完整安装会同步后端 `.venv` 和 `web/` 前端依赖；前后端启动脚本只同步各自的依赖。

### 启动基础设施

```bash
./backend/scripts/infra.sh up         # 启动全部组件并等待健康就绪
./backend/scripts/infra.sh status     # 查看容器状态与端口健康度
./backend/scripts/infra.sh logs milvus
./backend/scripts/infra.sh down
```

| 服务 | 镜像 | 端口 | 说明 |
| --- | --- | --- | --- |
| PostgreSQL | `pgvector/pgvector:pg18` | 5432 | 首次启动自动执行 `schema.sql` + `init.sql` |
| Redis | `redis:6-alpine` | 6379 | 缓存 |
| Neo4j | `neo4j:5-community` | 7474 / 7687 | GraphRAG 图存储（可选） |
| Milvus | `milvusdb/milvus:v3.0.1` | 19530 | 向量库（standalone） |
| Attu | `zilliz/attu:v3.0.0` | 18005 | Milvus Web 控制台 |
| MinIO | `minio/minio` | 9001 | Milvus 对象存储 |

数据库账号、密码与端口与 `backend/.env` 对齐（`infra.sh` 通过 `--env-file` 显式传入）。容器运行中如需重置种子数据：`./backend/scripts/infra.sh init-db`。

> [!NOTE]
> 请统一用 `./backend/scripts/infra.sh` 管理容器 —— 它会读取 `backend/.env` 并把凭据交给 Compose。
> 若绕过脚本直接执行裸 `docker compose up`，Compose 会改用 `docker-compose.yml` 里的**内置默认值**（当前与 `.env` 一致，均为 `postgres/123456`、5432、19530 等）。一旦你在 `.env` 里自定义过密码或端口，裸跑就会与后端配置不一致，此时务必改用脚本。

**不使用 Docker 时**，手工建库：

```bash
createdb rag_workbench
psql -d rag_workbench -f backend/sql/schema.sql
psql -d rag_workbench -f backend/sql/init.sql
```

### 启动

开两个终端：

```bash
# 终端 1 — 后端 API（:18080）+ ingest / benchmark worker
backend/start-local.sh

# 终端 2 — 前端（:9999）
web/start-local.sh
```

| 服务 | 地址 |
| --- | --- |
| 前端 | http://127.0.0.1:9999 |
| API | http://127.0.0.1:18080 |
| API 文档 | http://127.0.0.1:18080/docs（**Scalar**，不是 Swagger） |

- `SKIP_SYNC=1` 跳过启动前的依赖安装
- `SKIP_EVAL_WORKER=1` 不拉起评测 worker
- `WORKERS>1` 时后端以稳定模式启动（关闭热重载）

---

## 配置

```bash
cp backend/.env.example backend/.env
```

`.env` 只保留**随部署环境变化**的项（端口、PostgreSQL / Redis 连接、`MASTER_KEY`、运行目录、日志级别）。行为调优参数（超时、并发、预算、限流等）的默认值全部内置在 `foundation/infra/settings/` 代码中，绝大多数部署无需改动；确需覆盖时在 `.env` 加一行同名变量、重启对应服务即生效，完整参数清单与调优依据见 [`docs/env-reference.md`](docs/env-reference.md)。MinIO / 向量库 / 图数据库等存储连接同样不走 env，统一在「数据与扩展 → 数据存储」页管理。

> 历史鉴权契约（`JWT_SECRET_KEY` 等）当前未启用（应用无鉴权中间件，详见[已知限制](#已知限制与安全说明)），不在 `.env.example` 中列出；确需预置时同样按上述方式添加即可。

**端口与 API 地址只在后端 `.env` 声明一处**，前端不维护自己的 `.env` —— `web/vite.config.ts` 会自动读取并派生：

| 后端 `backend/.env` | 前端用途 |
| --- | --- |
| `PORT` | 派生 API 地址 `http://127.0.0.1:<PORT>`，供 dev 代理 target 与 axios `baseURL` 使用 |
| `FRONTEND_PORT` | Vite dev server 监听端口 |

因此改端口只需动后端 `.env` 的 `PORT`（及可选的 `FRONTEND_PORT`），并**重启前后端**；`CORS_ORIGINS` 未设置时会随二者自动生成。

如需在**不改后端 `.env`** 的前提下临时覆盖（例如前端连远程后端），使用前端专用变量名，不会与后端变量冲突：

```bash
VITE_API_URL=http://10.0.0.5:18080 npm run dev
VITE_API_HOST=10.0.0.5 VITE_DEV_PORT=18888 npm run dev
```

`web/start-local.sh` 同样支持用 `FRONTEND_PORT=18888` 覆盖。

---

## 使用

前端默认进入 `/workbench/qna`（知识问答）。侧栏分组：

| 分组 | 内容 |
| --- | --- |
| 知识问答 | `/workbench/qna` |
| 问答配置 | 问答编排 |
| 问答评估 | 评测数据、评测任务、评测分析 |
| 文档加工 | 文档加载 → 切块 → 图谱构建 → 图谱浏览（纠偏）→ 图谱词表 → 嵌入 → 集合管理 |
| AI 配置 | 大语言模型 / 嵌入模型 / 向量数据库 / 重排序 / 提示词 / 联网检索 |

配置页分两套语义：AI 配置挂 `/ai-config/*`，问答编排挂 `/qa-config/*`。旧路径 `/configuration/*`、`/resource/*` 会重定向到新路径。

**无状态问答接口**

```bash
curl -X POST http://127.0.0.1:18080/api/v1/document-qa/search \
  -H 'Content-Type: application/json' \
  -d '{
    "question": "……",
    "include_references": true,
    "trace_level": "summary"
  }'
```

流式版本为 `POST /api/v1/document-qa/stream`（SSE）。请求自带 `conversation_history` 与 `memory_context` 即完整上下文。

---

## 测试

```bash
cd backend
uv run pytest
```

前端：

```bash
cd web
npm run dev
npm run build
npm run lint
```

> [!NOTE]
> 后端 2222 个测试（领域/引擎/HTTP 全覆盖）；前端 React 19 + Vite 7 + Tailwind 4 + TanStack Query（web/legacy/ 为旧 Vue 实现冻结存档），
> 门禁：`npm run build` / `npm run lint` / `npm run test`（vitest 43 用例）。

---

## 项目结构

```
rag_workbench/
├── docker-compose.yml       # 基础环境（PostgreSQL / Redis / Neo4j / Milvus / Attu）
├── backend/                 # 后端 uv workspace（四个包，可独立部署）
│   ├── foundation/          # 共享基座（叶子包，不依赖任何服务，不得依赖 Web 框架）
│   │   ├── engine/          # 能力层：加载 / 切块 / 嵌入 / 向量 / 精排 / 图 / LLM / BM25 / 联网检索
│   │   │   └── providers/   #   模型厂商能力目录（协议 / 厂商 / 目录 / 运行时）
│   │   ├── domains/         # 领域层：按业务领域组织 model / schema / service
│   │   │   ├── ai_config/   #   AI 配置（LLM / 嵌入 / 重排 / 向量库 / 联网检索 / 提示词）+ 向量库类型目录
│   │   │   ├── pipeline/    #   文档加工（load → chunk → embed → 写入）+ 集合 / 产物 / 任务
│   │   │   ├── graph/       #   图谱（抽取 / 同步 / 词表 / 状态 / 索引 + 抽取期 LLM 缓存）
│   │   │   ├── eval/        #   评测（评测集 / run / worker 认领 / RAGAS）
│   │   │   └── qa/          #   问答（问答编排 / 检索 / 模式契约 / 步骤注册表 / 流程拓扑）
│   │   ├── infra/           # 进程基础设施：配置 / 数据库 / 缓存 / 日志 / 限流 / 引导
│   │   ├── services/        # 跨域服务基座：base_service + worker_lock
│   │   └── utils/           # 跨域工具
│   ├── server/              # 纯 HTTP 适配器：main / middleware / openapi / routers
│   │   ├── routers/         #   model_management / pipeline / graph / qa / eval / system（132 操作目标契约）
│   │   └── web/             #   统一错误体 / 分页信封 / SSE 五事件（HTTP 层共享设施）
│   ├── ingest/              # 文档加工与图谱构建 worker（python -m ingest）
│   ├── benchmark/           # 评测与 RAGAS 评分 worker（python -m benchmark）
│   ├── tests/               # 测试树：architecture / foundation / server
│   ├── sql/                 # schema.sql（仅 DDL）+ init.sql（仅目录型种子）
│   ├── scripts/             # install / infra / backup
│   └── start-local.sh
├── web/                     # React 19 SPA（legacy/ 为旧 Vue 实现冻结存档）
├── README.md                # 项目说明
├── docs/                    # 工程介绍、后端结构优化方案
├── LICENSE                  # MIT
└── CHANGELOG.md              # 变更历史 / 迭代计划 / 模式基线 / 决策备忘
```

**四包依赖方向**（由 `backend/tests/architecture/test_dependency_boundaries.py` 静态强制，星形）：

```
server / ingest / benchmark  →  foundation     （foundation 是共享基座叶子，且不得依赖 Web 框架）
```

领域化重构后，跨服务的编排依赖已全部下沉到 `foundation/domains`，`server ⇄ ingest / benchmark`
之间不再有任何 import；任何服务间横跨耦合都会让架构测试变红。

**入口约定**：`server` 由 `python -m uvicorn server.main:app` 启动（ASGI 需要模块级 `app` 对象）；
`ingest` / `benchmark` 是轮询守护进程，各以 `__main__.py` 提供 `python -m <包名>` 入口。
三个进程入口都以 `import foundation.domains` 注册全部领域 ORM（`create_all` 依赖，漏导入会静默缺表）。

**数据库表名按域加前缀**：`ai_` 模型/凭据等共享配置、`qa_` 问答（配置/预设/会话）、`studio_` 文档加工、`eval_` 评测、`graph_` 图谱、`sync_` 目录同步、`gw_` 网关台账（存量 `cfg_*` 表由启动迁移自动改名）。`schema.sql` 会重建本应用业务表（不 `DROP SCHEMA public`，也不动其它 schema）。

---

## 检索主链

```
意图 → 规划检索 →（规划器路由，可选）→ 稠密 ∥ 稀疏 → 加权 RRF（+锚点保底）→ Rerank（父窗）→ Top-K → 父块注入 → 生成
                                ↘ 图路径（local 实体邻域 ∥ global 轻图召回）→ must-recall 汇入同池
```

- **混合检索 = 双路全库召回 + 客户端加权 RRF**；本地空结果才 Web 降级
- **检索模式 = 路径的命名集合**：`hybrid`（默认，稠密+稀疏）、`local`/`global`/`graph`（纯图路）、`mix`（四路径全开，图证据经 must-recall 保送汇入）；图路无产物时 fail-open 收缩回 hybrid
- **规划器路由**（`mode_routing.enabled`，默认关）：宏观题 → `global`、关系/多跳题 → `graph`，其余跟随编排默认
- 父子切块开启时：检索只打子块；精排可用父块局部窗口；生成前按 `window` / `full` 注入父块
- 最终进模型条数统一为 **Top-K**（开启精排时精排亦截取为 K）
- 失败一律降级不阻塞：精排超时 → 原序候选；图路异常 → fail-open 空列表

实现细节（RRF 公式与归一化、BM25 双路径、锚点选词算法、上下文预算二分截断）见[工程介绍 §4 检索主链](./docs/工程介绍.html#s4)。

---

## 评测

评测与问答**同链路**，只额外置 `force_rag=True` 禁止自适应路由把评测题分流到直答。

- 指标：`faithfulness`、`answer_relevancy`、`context_precision`、`context_recall` + RAGAS 综合分 + P95 + 引用覆盖率
- 执行：独立 `benchmark` worker 进程（`python -m benchmark`，图谱构建已拆至 `ingest`），`FOR UPDATE SKIP LOCKED` 原子领取 + 心跳租约
- 裁判提示词由 `ai_prompt_templates`（type 20）驱动，**代码零硬编码**；Judge 模型与参数在创建 run 时快照落库

**最新运营点（Golden_News_V12，2026-09-24）**

| 指标 | 数值 | 门槛 |
| --- | --- | --- |
| faithfulness | 0.962 | ≥ 0.90 🟢 |
| context_precision | 0.933 | ≥ 0.80 🟢 |
| context_recall | 0.941 | ≥ 0.85 🟢 |
| answer_relevancy | 0.766 | ≥ 0.85 🔴 |
| RAGAS 综合分 | 0.900 | — |

指标取自运行库 `eval_runs`，完整 12 次运行趋势与归因见[工程介绍 §6.5](./docs/工程介绍.html#s6-5)。

**local 模式独立基线（Golden_News_local_G2，run 26/27 双跑，2026-09-30）**：F 0.644 / 0.695 · AR 0.190 / 0.171 · CP 0.142 / 0.150 · CR 0.154 / 0.147 · 引用有效率 40% · P95 19.7s / 14.9s。纯图路单跳画像：实体链接准确但 1~2hop 三元组不含细节事实（77% 拒答），单跳质量门禁归 G4 `mix` 对照 `hybrid`；4 个 no_link 题 fail-open 回退 hybrid 后 F=1.0。图检索额外延迟 mean 265ms / P95 522ms（门槛 ≤ 1.5s）。

**global / graph 模式独立基线（G3 社区版机制对照，run 28/29，2026-09-30）**：global F 0.792 · AR 0.250 · CP 0.225 · CR 0.139 · P95 19.8s；graph（纯图双路）F 0.690 · AR 0.196 · CP 0.137 · CR 0.120 · P95 18.1s。**该组基线来自已退役的社区摘要内核**，保留作轻图内核的机制对照；轻图内核（双层关键词 + 实体/关系向量行召回）重跑基线与增益验收（多跳/全局专用题集）待执行。

---

## 运行时目录

| 变量 | 用途 | 默认（macOS） |
| --- | --- | --- |
| `RAGWB_DATA_DIR` | DB 落地 / 文档落地 / 中间文件 | `~/Library/Application Support/RAG Workbench` |
| `RAGWB_CACHE_DIR` | tokenizer / HuggingFace 模型缓存 | `~/Library/Caches/RAG Workbench` |
| `RAGWB_LOG_DIR` | API 日志 / 脚本日志 | `~/Library/Logs/RAG Workbench` |
| `HF_ENDPOINT` | HuggingFace 镜像（国内推荐 `https://hf-mirror.com`） | `https://huggingface.co` |

Linux 对应 `~/.local/share/rag-workbench`、`~/.cache/rag-workbench`、`~/.local/state/rag-workbench`。

启动时会把 `HF_HOME` / `HF_HUB_CACHE` / `SENTENCE_TRANSFORMERS_HOME` 指向 `RAGWB_CACHE_DIR/huggingface/`，避免模型下载到工程目录。

**Tokenizer 策略**：在线 provider（DashScope / Z.ai / OpenAI 等）零 HuggingFace 依赖，全部走 tiktoken `cl100k_base`；本地 HuggingFace embedding 仍走真 tokenizer。Factory 按需 import，选择阿里云时不会触发 `transformers` / `torch` 加载。

---

## 已知限制与安全说明

> [!CAUTION]
> **当前版本没有内置鉴权。** 认证路由、鉴权中间件与前端登录页已随「无状态 RAG 核心」重构整体移除，但配置层仍要求 `JWT_SECRET_KEY` 等三项存在。
> **部署到任何非本机环境前，必须在反向代理或 API 网关层实施认证与访问控制。** 不要直接暴露 API 端口。

其它已知限制：

- **`mix` 门禁基线未跑**：模式已可用（API 请求级 + UI），但「单跳题质量不低于 `hybrid`」的 Golden 同尺门禁与六模式基线回归待执行（需重启 benchmark worker 后跑）；图作用域内无图谱/图索引产物或图路未产出证据时 fail-open 回退 `hybrid`
- **规划器路由默认关闭**：规则路由已落地（宏观 → global、关系多跳 → graph），编排 `mode_routing.enabled` 开启才生效
- **Milvus 写入非幂等**：集合主键 `auto_id=True` + `insert`，重跑「嵌入 + 写入」会重复写入，需要先清空集合
- **加工任务没有 pause / cancel / resume**：中断即丢失任务，无 single-job 去重
- **切块策略 UI 只暴露 4 种**：`layered` 与 `no_chunk` 已实现但未种子化到 `init.sql`
- **前端无鉴权处理、无测试**，存在少量孤儿组件
- **仓库没有 CI**，测试需本地执行

---

## 文档

| 文档 | 内容 |
| --- | --- |
| [工程介绍](./docs/工程介绍.html) | 工程介绍：架构、技术栈、RRF/BM25 实现细节、GraphRAG 状态与缺陷、评测数据、技术亮点、工程宪法、风险台账 |
| [CHANGELOG.md](./CHANGELOG.md) | 变更历史、迭代计划、模式基线与决策备忘 |

---

## 贡献

1. Fork 并创建特性分支
2. **新增任何 LLM 调用前，必须同时定义：业务开关、模型配置、提示词模板类型与 ID、模板变量契约、结构化输出契约、失败行为与可观测信息、保存时与运行时测试**（七项缺一不可）；提示词必须存放在 `ai_prompt_templates` 库表中。见[工程宪法 §08](./docs/工程介绍.html#s8)
3. 修改检索或接入图谱后，请用同一 Golden 题集回归对照
4. 后端改动跑 `uv run pytest`，前端改动跑 `npm run lint && npm run build`

---

## 许可证

本项目采用 **MIT** 许可证，详见 [LICENSE](./LICENSE)。

---

<p align="center">
  <sub>RAG Workbench · 文档加工 × 混合检索 × GraphRAG</sub>
</p>
