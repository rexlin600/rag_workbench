# lite_platform SQL 初始化

**Database schema ownership:**
- `lite_model.*` — LLM/Embedding/Rerank 配置（由 lite_platform 管理）
- `lite_knowledge.*` — 文档/向量库/Collection（由 lite_platform 管理）
- `lite_core.users` — 用户认证（由 lite_platform 管理）

**执行顺序:**
```bash
psql -d rag_workbench -f migrate.sql
psql -d rag_workbench -f init_lite_model.sql
psql -d rag_workbench -f init_lite_knowledge.sql
```
注：`lite_core.users` 表在 `migrate.sql` 中创建。
