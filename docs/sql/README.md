# docs/sql — Schema 迁移与初始化 SQL 文件

## Schema 命名与包对应关系

| Schema | 对应 Python 包 | 职责 |
|---|---|---|
| `lite_core` | `lite_graph_rag_app` + 认证基础设施 | users / chat_sessions / messages / prompt_template / qa_config_defaults |
| `lite_knowledge` | `lite_knowledge_layer` | document_loaders / chunking_strategies / collection_metadata / vector_database |
| `lite_model` | `lite_model_layer` | llm_config / embedding_models / rerank_config |

模块依赖方向（单向）：`lite_core` → `lite_knowledge` → `lite_model`

## 文件说明

| 文件 | 说明 | 何时执行 |
|---|---|---|
| `migrate.sql` | 创建 3 个 schema + 角色 + 权限，不动现有表 | Phase 0，随时可执行 |
| `migrate_down.sql` | 删除 schema 和角色（回滚用）| 回滚时执行 |
| `init_lite_core.sql` | `lite_core` 表结构 + 触发器函数 + prompt_template / qa_config_defaults 种子数据 | 全新环境初始化 |
| `init_lite_knowledge.sql` | `lite_knowledge` 表结构 + document_loaders / chunking_strategies / vector_database 种子数据 | 全新环境初始化 |
| `init_lite_model.sql` | `lite_model` 表结构 + llm_config / embedding_models / rerank_config 种子数据 | 全新环境初始化 |

## 全新环境初始化（推荐执行顺序）

```bash
# 1. 创建 schema / 角色 / 权限
psql -d rag_workbench -f docs/sql/migrate.sql

# 2. 初始化各层表结构和种子数据（按依赖顺序执行）
psql -d rag_workbench -f docs/sql/init_lite_model.sql      # 模型层（无上游依赖）
psql -d rag_workbench -f docs/sql/init_lite_knowledge.sql  # 知识层
psql -d rag_workbench -f docs/sql/init_lite_core.sql       # 核心层（依赖 lite_model.llm_config）
```

> **执行顺序说明**：`init_lite_core.sql` 中的 `qa_config_defaults` 种子数据引用了 `lite_model.llm_config` 中的 ID，因此必须先执行 `init_lite_model.sql`。

## 从现有 public schema 迁移（与代码变更同步执行）

代码就绪条件（先完成再执行）：
1. SQLModel 模型已添加 `__table_args__ = {"schema": "lite_core|lite_knowledge|lite_model"}`
2. `core/database.py` 已配置 `search_path = lite_core,lite_knowledge,lite_model,public`

代码就绪后，执行迁移计划 3.4 节"表迁移窗口"中的 SQL（含行数验证，失败自动回滚）。

## 种子数据说明

| 类别 | 表 | 行数 |
|---|---|---|
| LLM 模型 | `lite_model.llm_config` | 13 行（阿里/字节/DeepSeek/智谱） |
| 嵌入模型 | `lite_model.embedding_models` | 11 行（阿里/智谱/HuggingFace） |
| 重排序模型 | `lite_model.rerank_config` | 8 行（阿里/智谱/HuggingFace） |
| 文档加载器 | `lite_knowledge.document_loaders` | 15 行（PDF/Word/Excel/JSON等） |
| 分块策略 | `lite_knowledge.chunking_strategies` | 4 行（不切块/递归/Markdown/语义） |
| 向量数据库 | `lite_knowledge.vector_database` | 7 行（Chroma/Milvus/DashVector等） |
| 提示词模板 | `lite_core.prompt_template` | 11 行（系统内置，含 RAG/重写/摘要/翻译等） |
| 问答配置 | `lite_core.qa_config_defaults` | 1 行（默认配置） |

> `collection_metadata`（向量集合元数据）属于运行时数据，不含种子数据，由应用程序在创建 Collection 时写入。
