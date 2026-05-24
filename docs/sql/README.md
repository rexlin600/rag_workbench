# docs/sql — Schema 迁移 SQL 文件

本目录存放 PostgreSQL Schema 隔离迁移的 SQL 文件，在 **Phase 0（Phase 1 开始前）** 按顺序执行。

## 执行顺序

```bash
# Step 1：创建 schema + 角色 + 权限（幂等，可重复执行）
psql -d rag_workbench -f docs/sql/001_create_schemas_and_roles.sql

# Step 2：将表从 public 迁移到对应 schema（含行数完整性验证）
psql -d rag_workbench -f docs/sql/002_move_tables_to_schemas.sql

# Step 3：删除所有 DB 级 FK 约束（由 Service 层业务逻辑替代）
psql -d rag_workbench -f docs/sql/003_drop_foreign_keys.sql
```

## 回滚

```bash
# 回滚 Step 3（重新添加 FK 约束，需先确保无孤儿数据）
psql -d rag_workbench -f docs/sql/003_drop_foreign_keys_down.sql

# 回滚 Step 2（先回滚应用层 __table_args__，再执行）
psql -d rag_workbench -f docs/sql/002_move_tables_to_schemas_down.sql
```

## 文件说明

| 文件 | 说明 |
|---|---|
| `001_create_schemas_and_roles.sql` | 创建 `lo` / `dh` / `gr` schema；创建 `lo_role` / `dh_role` / `gr_role`；按最小权限原则授权 |
| `002_move_tables_to_schemas.sql` | 将 19 张表从 `public` 迁移到对应 schema；迁移前记录行数快照；迁移后验证行数一致性 |
| `002_move_tables_to_schemas_down.sql` | 回滚脚本：将所有表移回 `public` schema |
| `003_drop_foreign_keys.sql` | 删除全部 6 条 DB 级 FK 约束（在 schema 迁移后执行）|
| `003_drop_foreign_keys_down.sql` | 回滚脚本：重新添加 FK 约束（schema 限定名）|

## Schema 归属

| Schema | 表数量 | 表名 |
|---|---|---|
| `lo` | 1 | `users` |
| `dh` | 5 | `document_loaders`, `chunking_strategies`, `embedding_models`, `vector_database`, `collection_metadata` |
| `gr` | 13 | `llm_config`, `rerank_config`, `prompt_template`, `qa_config_defaults`, `chat_sessions`, `messages`, `message_retrieval_details`, `eval_sets`, `eval_questions`, `evaluation_tasks`, `evaluation_runs`, `evaluation_results`, `evaluation_baselines` |
