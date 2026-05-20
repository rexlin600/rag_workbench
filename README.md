<div align="center">

# RAG Workbench

**可视化 RAG 工作台 — 构建、测试、管理端到端检索增强生成流水线**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Vue 3](https://img.shields.io/badge/Vue-3-42b883.svg)](https://vuejs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688.svg)](https://fastapi.tiangolo.com/)

[English](#) · [在线文档](#) · [问题反馈](https://github.com/rexlin600/rag_workbench/issues)

</div>

---

## ✨ 特性

- **全流程可视化** — 文档加载 → 切块 → 嵌入 → 向量存储 → 相似度检索 → LLM 问答，每一步可独立配置与调试；独立的 **RAG 流程编排页面** 实时渲染 LangGraph DAG，节点描述自动换行适配节点宽度
- **可插拔策略架构** — 加载器、切块器、嵌入模型、向量数据库、LLM、Rerank 全部采用工厂模式，新增策略只需实现接口 + 注册
- **多向量数据库** — 内置 Milvus（默认）、Chroma、DashVector 支持
- **多 LLM 提供商** — OpenAI / DeepSeek / 通义千问 / 智谱 / 豆包，一键切换
- **对话记忆** — 滑动窗口 + 增量摘要 + 4 规则去噪（总词字符数阈值，正确保留短中文意图轮次）+ SequenceMatcher 去重 + Embedding 语义相关性加权选取，支持多轮对话
- **混合检索** — BM25 + 向量语义检索 + RRF 融合，可配置开关
- **查询重写** — 多轮上下文感知，5 条质量校验（语义漂移/过度扩展等），可观测 `original_query / retrieval_query / rewrite_applied` debug 字段
- **流式输出** — 嵌入进度与 LLM 回复均支持 SSE 实时推送
- **多格式文档** — PDF / DOCX / PPTX / Excel / CSV / JSON / TXT / Markdown 等 15+ 格式
- **评估基线** — 内置 `eval_runner.py`，支持 RAGAS 核心指标、趋势持久化与前端对比可视化

## 🚀 快速开始

### 环境要求

| 依赖 | 版本 |
|------|------|
| Python | 3.10 – 3.12 |
| Node.js | 16+ |
| PostgreSQL | 12+ |
| Redis | 6+ |
| Docker & Compose | 用于向量数据库 |

### 一键启动

```bash
# 克隆仓库
git clone https://github.com/rexlin600/rag_workbench.git
cd rag_workbench

# Unix / macOS
./scripts/start/start.sh

# Windows
scripts\start\start.bat
```

### 手动启动

<details>
<summary>点击展开</summary>

```bash
# 1. 启动向量数据库（Milvus 为例）
cd deploy/milvus && docker-compose up -d && cd ../..

# 2. 启动后端
cd api
cp .env.example .env           # 编辑数据库连接和 API Key
uv sync
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080 --reload

# 3. 启动前端
cd web
npm install
npm run dev
```

</details>

### 访问地址

| 服务 | URL |
|------|-----|
| 前端界面 | http://localhost:9999 |
| API 文档 | http://localhost:8080/docs |
| 健康检查 | http://localhost:8080/health |

## 🏗️ 架构概览

```
rag_workbench/
├── api/                          # 后端（FastAPI + SQLModel）
│   ├── src/
│   │   ├── controller/           #   路由层
│   │   ├── services/             #   业务逻辑层（工厂模式策略注册）
│   │   ├── models/               #   数据库模型
│   │   ├── schemas/              #   请求/响应 Schema
│   │   ├── core/                 #   配置 / 数据库 / 认证
│   │   └── utils/                #   工具函数
│   └── tests/                    #   pytest 测试套件
├── web/                          # 前端（Vue 3 + Vite + TypeScript）
├── deploy/                       # Docker Compose（Milvus / Chroma）
└── scripts/                      # 运维脚本（start / stop / setup / backup）
```

**核心分层：** `Controller` → `Service` → `Strategy Factory` → 具体策略实现，全链路 async/await。

**策略扩展：** 所有可插拔组件遵循统一模式：

```
strategies/
├── factory/
│   ├── base.py            # 抽象基类
│   └── factory.py         # 工厂注册
└── strategies/
    ├── strategy_a.py
    └── strategy_b.py
```

新增策略只需：① 创建策略类继承基类 → ② 在工厂注册 → ③ 添加 Schema。

## 📦 支持的组件

### 文档加载器

`PyMuPDF` · `python-docx` · `python-pptx` · `UnstructuredExcel` · `CSV` · `JSON` · `JSONL` · `Text` · `PyMuPDF4LLM` · `TOML` · `XML` · `RTF` · `Markdown` · `UnstructuredPDF`

### 切块策略

| 策略 | 说明 |
|------|------|
| Simple Chunk | 固定大小 + 重叠 |
| Layered Chunk | 标题 / 段落分层 |
| Semantic Chunk | 语义相似度切分 |
| No Chunk | 保留原文 |

### 嵌入模型

`HuggingFace`（本地 BGE 等） · `Alibaba Cloud`（通义） · `ZhipuAI`

### 向量数据库

`Milvus`（默认） · `Chroma` · `DashVector`

### LLM

`OpenAI` · `DeepSeek` · `Alibaba` · `ZhipuAI` · `ByteDance`

### Rerank

`Alibaba` · `ZhipuAI` · `Local`

## ⚙️ 配置

### 运行时目录

应用数据默认写入系统推荐目录（非仓库内），可通过环境变量覆盖：

| 变量 | 用途 | 默认示例（macOS） |
|------|------|------------------|
| `RAGWB_DATA_DIR` | 持久数据 | `~/Library/Application Support/RAG Workbench` |
| `RAGWB_CACHE_DIR` | 缓存与临时文件 | `~/Library/Caches/RAG Workbench` |
| `RAGWB_LOG_DIR` | 日志 | `~/Library/Logs/RAG Workbench` |

### 后端配置

```bash
cp api/.env.example api/.env
# 编辑数据库连接、Redis、各云服务 API Key
```

### 前端配置

```bash
cp web/.env.example web/.env
# 默认 VITE_API_URL=http://localhost:8080
```

## 🧪 开发

### 代码质量

```bash
# 后端 Lint & Format
cd api
uv run ruff check src/
uv run black src/

# 后端测试
uv run pytest -q

# 前端 Lint & Build
cd web
npm run lint
npm run build
```

### 运维脚本

```bash
./scripts/setup/install.sh      # 环境安装（自动识别平台）
./scripts/check/check.sh        # 环境检查
./scripts/backup/backup_db.sh   # 数据库备份
./scripts/stop/stop.sh          # 停止服务
./scripts/clean/clean.sh        # 清理临时文件
```

## 🗺️ 路线图

| 阶段 | 内容 | 状态 |
|------|------|------|
| Phase 1 | query rewrite 触发规则扩展 + 5 条质量校验 + debug 字段暴露 | 🟢 已完成 |
| Phase 1.5 | eval runner --persist + 前端趋势图与雷达图对比 | 🟢 已完成 |
| Phase 2 | memory 4 规则去噪 + 去重 + Embedding 语义相关性加权选取 + context 去重 + 全链路 trace ID | 🟢 已完成 |
| Phase 2.1 | 修复 request_id ContextVar 跨 context 泄漏；修复去噪规则误杀短中文 Q/A | 🟢 已完成 |
| Phase 3 | Query Expansion MVP（fast LLM 生成变体 + RRF 融合） | 🔵 下阶段 |
| Phase 4 | BM25 + RRF 混合检索 | 🟢 已完成 |
| Phase 5 | 跨会话长期记忆 / HyDE / 查询分解 | 🔴 待启动 |
| Phase 6 | 可观测性仪表盘 / Provider 健康检查 / 用户管理 | 🔴 低优先级 |

详细任务拆分见 [功能迭代计划.md](功能迭代计划.md)。

## 🤝 贡献

1. Fork 本仓库
2. 创建功能分支 (`git checkout -b feature/your-feature`)
3. 提交改动，使用清晰的提交信息（如 `feat: add xxx`）
4. 推送并创建 Pull Request

详见 [AGENTS.md](AGENTS.md) 了解代码规范和提交约定。

## 📄 License

[MIT](LICENSE)
