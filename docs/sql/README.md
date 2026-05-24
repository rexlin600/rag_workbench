# docs/sql — Schema 迁移 SQL 文件

## 执行

```bash
# 备份
pg_dump -d rag_workbench -f backup_$(date +%Y%m%d).sql

# 迁移（一次性执行）
psql -d rag_workbench -f docs/sql/migrate.sql

# 回滚（需先还原应用层 __table_args__ 和 search_path）
psql -d rag_workbench -f docs/sql/migrate_down.sql
```

## migrate.sql 完成的操作

1. 创建 `lo` / `dh` / `gr` 三个 schema
2. 创建 `lo_role` / `dh_role` / `gr_role` 访问角色（最小权限）
3. 将 19 张表从 `public` 迁移到对应 schema（`ALTER TABLE ... SET SCHEMA`，纯元数据操作）
4. 为已迁移的表授予角色权限
5. 删除全部 6 条 DB 级 FK 约束（由 Service 层业务逻辑替代）
6. 验证迁移前后行数一致（不一致则整体回滚）

## Schema 归属

| Schema | 表 |
|---|---|
| `lo` | `users` |
| `dh` | `document_loaders`, `chunking_strategies`, `embedding_models`, `vector_database`, `collection_metadata` |
| `gr` | `llm_config`, `rerank_config`, `prompt_template`, `qa_config_defaults`, `chat_sessions`, `messages`, `message_retrieval_details`, `eval_sets`, `eval_questions`, `evaluation_tasks`, `evaluation_runs`, `evaluation_results`, `evaluation_baselines` |
