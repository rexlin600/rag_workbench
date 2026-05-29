# App Template

基于此模板快速创建独立的 RAG/Agent 应用。

## 使用方式

```bash
# 1. 复制模板
cp -r templates/app-template/ my_agent_app/
cd my_agent_app

# 2. 重命名 src 目录
mv src/app_template/ src/my_agent_app/

# 3. 全局替换占位符
#    将所有 {{APP_NAME}} 替换为你的应用名（如 "My Agent App"）
#    将所有 {{APP_PACKAGE}} 替换为你的包名（如 "my_agent_app"）
#    将所有 {{DB_NAME}} 替换为你的数据库名（如 "rag_workbench_my_agent"）
#    将所有 {{JWT_ISSUER}} 替换为你的 JWT 签发者（如 "my_agent_app"）
find . -type f \( -name "*.py" -o -name "*.toml" -o -name "*.ts" -o -name "*.sql" \) \
  -exec sed -i '' 's/{{APP_NAME}}/My Agent App/g' {} +
find . -type f \( -name "*.py" -o -name "*.toml" \) \
  -exec sed -i '' 's/{{APP_PACKAGE}}/my_agent_app/g' {} +

# 4. 修改配置
#    src/my_agent_app/core/config/config.py → APP_NAME, JWT_ISSUER
#    src/my_agent_app/main.py → 服务描述
#    pyproject.toml → name, description
#    sql/init.sql → 数据库名, 添加业务表

# 5. 安装依赖
cd src/my_agent_app
uv sync

# 6. 配置环境变量
cp .env.example .env
# 编辑 .env 设置 JWT_SECRET_KEY、DATABASE_URL 等

# 7. 启动
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

## 内置能力

模板自带以下基础设施：

- **engine/** — 完整的运行时能力引擎（LLM/Embedding/Rerank/Search/Tokenizer）
- **core/** — 标准 FastAPI 基础设施（config/database/cache/auth/logger）
- **models/** — 基础配置表（user/llm_config/embedding_config/rerank_config/search_config/prompt_template）
- **routers/** — 认证路由 + 配置管理路由骨架
- **services/** — 认证服务 + 配置 CRUD 服务
- **sql/** — 数据库建表 SQL

## 开发业务逻辑

1. 在 `services/` 下添加业务 service
2. 在 `routers/` 下添加路由
3. 在 `models/` 下添加业务 model
4. 用 `from app_template.engine.llm import LLMRunnable` 调用 LLM
5. 用 `from app_template.engine.search import VectorStoreFactory` 调用检索
