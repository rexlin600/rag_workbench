# docs/sql — Schema 迁移 SQL 文件

## 重要：两步走，不影响现有表

`migrate.sql` **只做基础设施准备，不触碰任何现有表**，可随时安全执行。
表的实际迁移必须与代码变更（`__table_args__`、`search_path`）同步完成，见迁移计划 3.4 节。

## 文件说明

| 文件 | 说明 | 何时执行 |
|---|---|---|
| `migrate.sql` | 创建 `lo`/`dh`/`gr` schema + 角色 + 权限，不动现有表 | Phase 0，随时可执行 |
| `migrate_down.sql` | 删除 schema 和角色（回滚用）| 回滚时执行 |

## Step 1 — 基础设施准备（不影响现有表）

```bash
psql -d rag_workbench -f docs/sql/migrate.sql
```

## Step 2 — 表迁移（与代码变更同步，在同一部署窗口执行）

代码就绪条件（先完成再执行）：
1. 19 个 SQLModel 模型已添加 `__table_args__ = {"schema": "lo|dh|gr"}`
2. `core/database.py` 已配置 `search_path = lo,dh,gr,public`

代码就绪后，执行迁移计划 3.4 节"表迁移窗口"中的 SQL（含行数验证，失败自动回滚）。

## Schema 归属

| Schema | 表 |
|---|---|
| `lo` | `users` |
| `dh` | `document_loaders`, `chunking_strategies`, `embedding_models`, `vector_database`, `collection_metadata` |
| `gr` | `llm_config`, `rerank_config`, `prompt_template`, `qa_config_defaults`, `chat_sessions`, `messages`, `message_retrieval_details`, `eval_sets`, `eval_questions`, `evaluation_tasks`, `evaluation_runs`, `evaluation_results`, `evaluation_baselines` |
