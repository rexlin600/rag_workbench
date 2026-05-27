# lite_graphrag_app SQL 初始化

**Database schema ownership:**
- `lite_core.chat_sessions` — 聊天会话（由 lite_graphrag_app 管理）
- `lite_core.messages` — 消息（由 lite_graphrag_app 管理）
- `lite_core.message_retrieval_details` — 检索明细（由 lite_graphrag_app 管理）
- `lite_core.prompt_template` — 提示词模板（由 lite_graphrag_app 管理）
- `lite_core.qa_config_defaults` — QA 配置（由 lite_graphrag_app 管理）

**执行顺序:**
```bash
psql -d rag_workbench -f init_lite_core.sql
```
注：依赖 `lite_platform/sql/migrate.sql` 已执行（schema 创建在 migrate.sql 中）。
