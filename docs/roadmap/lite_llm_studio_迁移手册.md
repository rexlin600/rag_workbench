# lite_llm_studio 迁移手册（Phase A 实施手册）

> 起草日期：2026-05-24
> 对应路线图：`docs/roadmap/三仓拆分路线图.md` §2.1 / §3 Phase A / §5 / §7
> 适用阶段：rag_workbench Phase 0 封版完成、Phase A 启动

---

## 1. 用途与范围

### 1.1 读者

- **Phase A 主程**：按本手册从零创建 `lite_llm_studio` 仓库，完成 Phase A 验收
- **Phase A reviewer**：以本手册的"完整目录树 + 迁移映射表"作为 PR review 基线
- **Phase B/C owner**：参考"SDK 接口契约"与"OpenAI 兼容层 schema"作为消费方接入参考

### 1.2 Phase A 验收映射

路线图 §7 Phase A 验收项与本手册章节对应：

| 验收项 | 本手册章节 |
|---|---|
| 单元/集成测试全绿 | §12 测试要求 |
| docker-compose 一键启动 | §4 Dockerfile / docker-compose.yml |
| Python SDK 发布 | §9 Python SDK |
| Playground / VK / 限流 / 灾备人工验证 | §13 验收 checklist |
| 100 RPS 烟测 P99 < 300ms、错误率 < 1% | §13 验收 checklist |
| OpenAI 兼容 contract test 通过 | §6 schemas + §8 controllers |
| Admin UI 覆盖 llm/embed/rerank/VK/usage/prompt/playground | §10 Frontend pages |
| HSET 单字段写入约定 | §7 routing/rate_limiter |
| sdk 不引入 langchain | §9 Python SDK pyproject |

### 1.3 文档维护方式

- 本手册落地后冻结，作为 Phase A 唯一实施依据
- 任何对路线图 §2.1/§5 契约的偏离，必须先回路线图发起变更
- 实施过程中发现的具体实现细节差异（如某 strategy 字段补充），追加到本手册"迁移映射表"对应行的"改造点"列
- 完成 Phase A 验收后，在路线图 §7 对应 checkbox 打勾，本手册改为只读归档

---

## 2. 仓初始化

### 2.1 创建仓库

```bash
# 1. 在 GitHub 上创建空仓库（占位）
#    Owner: rexlin600
#    Name: lite_llm_studio
#    Visibility: Private（初期）
#    不要勾选 "Add a README"，避免与本地 init 冲突

# 2. 本地初始化
mkdir -p ~/code/lite_llm_studio
cd ~/code/lite_llm_studio
git init
git remote add origin git@github.com:rexlin600/lite_llm_studio.git
git checkout -b main

# 3. 创建标准 .gitignore + LICENSE（见 §4）

# 4. 首次提交占位
touch README.md
git add README.md
git commit -m "chore: bootstrap lite_llm_studio"
git push -u origin main
```

### 2.2 创建顶级目录骨架

```bash
# 在仓库根目录执行
cd ~/code/lite_llm_studio

mkdir -p api/src/{core,models,schemas,controller,services,utils}
mkdir -p api/src/schemas/{openai,admin,auth,common}
mkdir -p api/src/controller/{openai,admin,auth}
mkdir -p api/src/services/{providers,routing,vk,usage,prompt,playground,auth,common}
mkdir -p api/src/services/providers/{llm,embedding,rerank}
mkdir -p api/src/services/providers/llm/{factory,strategies}
mkdir -p api/src/services/providers/embedding/{factory,strategies}
mkdir -p api/src/services/providers/rerank/{factory,strategies}
mkdir -p api/tests/{unit,integration,contract}

mkdir -p sdk/python/lite_llm_studio_sdk
mkdir -p sdk/python/tests

mkdir -p web/src/{pages,components,services,stores,router,composables,utils}
mkdir -p web/src/pages/{auth,admin}
mkdir -p web/src/pages/admin/{llm,embedding,rerank,vk,usage,playground,prompt}
mkdir -p web/src/services/admin

mkdir -p deploy/{docker,k8s}
mkdir -p docs

touch api/src/{__init__.py,main.py}
touch api/src/core/__init__.py
touch api/src/models/__init__.py
touch api/src/schemas/__init__.py
touch api/src/services/__init__.py
touch api/src/utils/__init__.py
```

### 2.3 uv 初始化

```bash
cd ~/code/lite_llm_studio/api
uv init --no-readme --no-pin-python
# 删除 uv init 生成的占位 main.py，本仓 main.py 位于 src/
rm -f main.py
# 用本手册 §4 的 pyproject.toml 覆盖 uv 生成的
# uv sync 在 §13 验收阶段执行
```

---

## 3. 完整目录树

下方 tree 中：
- `[NEW]` = 全新创建（rag_workbench 中无对应文件）
- `[FROM <path>]` = 从 rag_workbench 对应路径搬迁（路径相对 rag_workbench 仓根）

```
lite_llm_studio/
├── .gitignore                                          [NEW]
├── .env.example                                        [NEW]
├── README.md                                           [NEW]
├── LICENSE                                             [NEW]
├── Dockerfile                                          [NEW]
├── docker-compose.yml                                  [NEW]
├── pyproject.toml                                      [NEW]  # 工作区根，仅 ruff 全局配置
│
├── api/
│   ├── pyproject.toml                                  [NEW]  # 后端依赖 + 工具链
│   ├── uv.lock                                         [NEW]  # uv sync 生成
│   ├── .env.example                                    [NEW]
│   ├── README.md                                       [NEW]
│   ├── src/
│   │   ├── __init__.py                                 [NEW]
│   │   ├── main.py                                     [NEW]  # 仿 [FROM api/src/main.py]
│   │   │
│   │   ├── core/
│   │   │   ├── __init__.py                             [NEW]
│   │   │   ├── config.py                               [NEW]  # 仿 [FROM api/src/core/config.py]
│   │   │   ├── database.py                             [FROM api/src/core/database.py]
│   │   │   ├── logging.py                              [FROM api/src/core/logging.py]
│   │   │   ├── security.py                             [FROM api/src/core/security.py]
│   │   │   ├── auth_middleware.py                      [FROM api/src/core/auth_middleware.py]
│   │   │   ├── cache.py                                [FROM api/src/core/cache.py]
│   │   │   ├── runtime_paths.py                        [FROM api/src/core/runtime_paths.py]
│   │   │   ├── init_data.py                            [NEW]  # 初始化 admin 用户 + 内置 prompt 模板
│   │   │   ├── vk_auth.py                              [NEW]  # VK 鉴权依赖项
│   │   │   └── api_logger.py                           [FROM api/src/core/api_logger/]
│   │   │
│   │   ├── models/
│   │   │   ├── __init__.py                             [NEW]
│   │   │   ├── user.py                                 [FROM api/src/models/user.py]
│   │   │   ├── llm_config.py                           [FROM api/src/models/llm_config.py]
│   │   │   ├── embedding_model.py                      [FROM api/src/models/embedding_model.py]
│   │   │   ├── rerank_config.py                        [FROM api/src/models/rerank_config.py]
│   │   │   ├── prompt_template.py                      [FROM api/src/models/prompt_template.py]
│   │   │   ├── virtual_key.py                          [NEW]
│   │   │   └── usage_record.py                         [NEW]
│   │   │
│   │   ├── schemas/
│   │   │   ├── __init__.py                             [NEW]
│   │   │   ├── auth.py                                 [FROM api/src/schemas/auth/]  # 合并 req+resp
│   │   │   ├── common/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   ├── pagination.py                       [NEW]
│   │   │   │   └── error.py                            [NEW]
│   │   │   ├── openai/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   ├── chat.py                             [NEW]
│   │   │   │   ├── embeddings.py                       [NEW]
│   │   │   │   ├── rerank.py                           [NEW]
│   │   │   │   └── models.py                           [NEW]
│   │   │   └── admin/
│   │   │       ├── __init__.py                         [NEW]
│   │   │       ├── llm_config.py                       [NEW]  # 仿 [FROM api/src/schemas/configuration/]
│   │   │       ├── embedding.py                        [NEW]
│   │   │       ├── rerank.py                           [NEW]
│   │   │       ├── vk.py                               [NEW]
│   │   │       ├── usage.py                            [NEW]
│   │   │       ├── prompt_template.py                  [NEW]
│   │   │       └── playground.py                       [NEW]
│   │   │
│   │   ├── controller/
│   │   │   ├── __init__.py                             [NEW]
│   │   │   ├── auth/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   └── auth_api.py                         [FROM api/src/controller/auth/auth_api.py]
│   │   │   ├── openai/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   ├── chat_completions_api.py             [NEW]
│   │   │   │   ├── embeddings_api.py                   [NEW]
│   │   │   │   ├── rerank_api.py                       [NEW]
│   │   │   │   └── models_api.py                       [NEW]
│   │   │   └── admin/
│   │   │       ├── __init__.py                         [NEW]
│   │   │       ├── llm_config_api.py                   [FROM api/src/controller/configuration/llm_config_api.py]
│   │   │       ├── embedding_config_api.py             [FROM api/src/controller/configuration/embedding_model_api.py]
│   │   │       ├── rerank_config_api.py                [FROM api/src/controller/configuration/rerank_config_api.py]
│   │   │       ├── prompt_template_api.py              [FROM api/src/controller/configuration/prompt_template_manage_api.py]
│   │   │       ├── vk_api.py                           [NEW]
│   │   │       ├── usage_api.py                        [NEW]
│   │   │       └── playground_api.py                   [NEW]
│   │   │
│   │   ├── services/
│   │   │   ├── __init__.py                             [NEW]
│   │   │   ├── common/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   └── base_service.py                     [FROM api/src/services/common/base_service.py]
│   │   │   ├── auth/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   └── auth_service.py                     [FROM api/src/services/auth/auth_service.py]
│   │   │   ├── providers/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   ├── llm/
│   │   │   │   │   ├── __init__.py                     [FROM api/src/services/pipeline/engine/llm/__init__.py]
│   │   │   │   │   ├── factory/
│   │   │   │   │   │   ├── __init__.py                 [NEW]
│   │   │   │   │   │   ├── base.py                     [NEW]  # 抽取 BaseChatProvider 接口
│   │   │   │   │   │   └── factory.py                  [FROM api/src/services/pipeline/engine/llm/factory.py]
│   │   │   │   │   ├── strategies/
│   │   │   │   │   │   ├── __init__.py                 [NEW]
│   │   │   │   │   │   └── openai_compatible.py        [FROM api/src/services/pipeline/engine/llm/chat_model.py]
│   │   │   │   │   ├── runnable.py                     [FROM api/src/services/pipeline/engine/llm/runnable.py]
│   │   │   │   │   └── types.py                        [FROM api/src/services/pipeline/engine/llm/types.py]
│   │   │   │   ├── embedding/
│   │   │   │   │   ├── __init__.py                     [FROM api/src/services/pipeline/engine/embedding/__init__.py]
│   │   │   │   │   ├── factory/
│   │   │   │   │   │   ├── __init__.py                 [NEW]
│   │   │   │   │   │   ├── base.py                     [FROM api/src/services/pipeline/engine/embedding/base.py]
│   │   │   │   │   │   └── factory.py                  [FROM api/src/services/pipeline/engine/embedding/factory.py]
│   │   │   │   │   └── strategies/
│   │   │   │   │       ├── __init__.py                 [NEW]
│   │   │   │   │       ├── alibaba_cloud_embedding.py  [FROM api/src/services/pipeline/engine/embedding/strategies/alibaba_cloud_embedding.py]
│   │   │   │   │       ├── huggingface_embedding.py    [FROM api/src/services/pipeline/engine/embedding/strategies/huggingface_embedding.py]
│   │   │   │   │       └── zhipuai_embedding.py        [FROM api/src/services/pipeline/engine/embedding/strategies/zhipuai_embedding.py]
│   │   │   │   └── rerank/
│   │   │   │       ├── __init__.py                     [FROM api/src/services/pipeline/engine/rerank/__init__.py]
│   │   │   │       ├── factory/
│   │   │   │       │   ├── __init__.py                 [NEW]
│   │   │   │       │   ├── base.py                     [FROM api/src/services/pipeline/engine/rerank/base.py]
│   │   │   │       │   └── factory.py                  [FROM api/src/services/pipeline/engine/rerank/factory.py]
│   │   │   │       └── strategies/
│   │   │   │           ├── __init__.py                 [NEW]
│   │   │   │           ├── alibaba_rerank.py           [FROM api/src/services/pipeline/engine/rerank/strategies/alibaba_rerank.py]
│   │   │   │           ├── local_rerank.py             [FROM api/src/services/pipeline/engine/rerank/strategies/local_rerank.py]
│   │   │   │           └── zhipuai_rerank.py           [FROM api/src/services/pipeline/engine/rerank/strategies/zhipuai_rerank.py]
│   │   │   ├── routing/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   ├── provider_router.py                  [NEW]  # 主备路由 + 健康探针
│   │   │   │   ├── health_probe.py                     [NEW]  # 后台健康检查
│   │   │   │   └── rate_limiter.py                     [NEW]  # Redis token bucket
│   │   │   ├── vk/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   ├── vk_service.py                       [NEW]
│   │   │   │   └── quota_service.py                    [NEW]
│   │   │   ├── usage/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   ├── usage_collector.py                  [NEW]  # 异步落库
│   │   │   │   └── usage_query_service.py              [NEW]  # 聚合查询
│   │   │   ├── prompt/
│   │   │   │   ├── __init__.py                         [NEW]
│   │   │   │   └── prompt_template_service.py         [FROM api/src/services/configuration/prompt_template_manage_service.py]
│   │   │   ├── llm_config_service.py                   [FROM api/src/services/configuration/llm_config_service.py]
│   │   │   ├── embedding_model_service.py              [FROM api/src/services/configuration/embedding_model_service.py]
│   │   │   ├── rerank_config_service.py                [FROM api/src/services/configuration/rerank_config_service.py]
│   │   │   └── playground/
│   │   │       ├── __init__.py                         [NEW]
│   │   │       └── playground_service.py               [NEW]
│   │   └── utils/
│   │       ├── __init__.py                             [NEW]
│   │       ├── token_counter.py                        [FROM api/src/utils/tokenizer_utils.py]
│   │       └── sensitive.py                            [NEW]  # 抽取 _sanitize_error
│   │
│   ├── migrations/                                     [NEW]
│   │   └── 0001_init.sql                               [NEW]  # 建库脚本（含 llm_studio_db user）
│   │
│   └── tests/
│       ├── __init__.py                                 [NEW]
│       ├── conftest.py                                 [NEW]
│       ├── unit/
│       │   ├── test_vk_service.py                      [NEW]
│       │   ├── test_rate_limiter.py                    [NEW]
│       │   ├── test_provider_router.py                 [NEW]
│       │   ├── test_usage_collector.py                 [NEW]
│       │   ├── test_factory_cache.py                   [NEW]
│       │   └── test_sensitive_sanitize.py              [NEW]
│       ├── integration/
│       │   ├── test_admin_llm_crud.py                  [NEW]
│       │   ├── test_admin_vk_crud.py                   [NEW]
│       │   ├── test_playground.py                      [NEW]
│       │   ├── test_auth_flow.py                       [NEW]
│       │   └── test_prompt_template_crud.py            [NEW]
│       └── contract/
│           ├── test_openai_chat_contract.py            [NEW]
│           ├── test_openai_embeddings_contract.py      [NEW]
│           ├── test_openai_rerank_contract.py          [NEW]
│           └── fixtures_openai_sdk.py                  [NEW]
│
├── sdk/python/
│   ├── pyproject.toml                                  [NEW]
│   ├── README.md                                       [NEW]
│   ├── lite_llm_studio_sdk/
│   │   ├── __init__.py                                 [NEW]
│   │   ├── client.py                                   [NEW]  # StudioClient
│   │   ├── chat.py                                     [NEW]  # ChatResource + completions
│   │   ├── embeddings.py                               [NEW]
│   │   ├── rerank.py                                   [NEW]
│   │   ├── streaming.py                                [NEW]  # SSE parser
│   │   ├── types.py                                    [NEW]  # pydantic 镜像
│   │   └── exceptions.py                               [NEW]
│   └── tests/
│       ├── test_client.py                              [NEW]
│       ├── test_streaming.py                           [NEW]
│       └── test_demo.py                                [NEW]
│
├── web/
│   ├── package.json                                    [NEW]
│   ├── vite.config.ts                                  [NEW]
│   ├── tsconfig.json                                   [NEW]
│   ├── tailwind.config.js                              [NEW]
│   ├── postcss.config.js                               [NEW]
│   ├── index.html                                      [NEW]
│   ├── .env.example                                    [NEW]
│   └── src/
│       ├── main.ts                                     [NEW]
│       ├── App.vue                                     [NEW]
│       ├── router/
│       │   └── index.ts                                [NEW]
│       ├── stores/
│       │   ├── auth.ts                                 [NEW]
│       │   └── settings.ts                             [NEW]
│       ├── services/
│       │   ├── axios.ts                                [FROM web/src/services/axios.ts]
│       │   ├── auth.ts                                 [NEW]
│       │   └── admin/
│       │       ├── llmApi.ts                           [NEW]
│       │       ├── embeddingApi.ts                     [NEW]
│       │       ├── rerankApi.ts                        [NEW]
│       │       ├── vkApi.ts                            [NEW]
│       │       ├── usageApi.ts                         [NEW]
│       │       ├── promptApi.ts                        [NEW]
│       │       └── playgroundApi.ts                    [NEW]
│       ├── composables/
│       │   ├── useSSE.ts                               [NEW]
│       │   └── useToast.ts                             [NEW]
│       ├── components/
│       │   ├── layouts/MainLayout.vue                  [NEW]
│       │   └── ui/                                     [NEW]  # Toast/Dialog/JsonEditor 等
│       └── pages/
│           ├── auth/Login.vue                          [FROM web/src/pages/auth/Login.vue]
│           ├── auth/Register.vue                       [FROM web/src/pages/auth/Register.vue]
│           └── admin/
│               ├── LLMConfigs.vue                      [FROM web/src/pages/configuration/LLMConfig.vue]
│               ├── EmbeddingConfigs.vue                [FROM web/src/pages/configuration/EmbeddingModels.vue]
│               ├── RerankConfigs.vue                   [FROM web/src/pages/configuration/RerankModels.vue]
│               ├── PromptTemplates.vue                 [FROM web/src/pages/configuration/PromptTemplateManage.vue]
│               ├── VirtualKeys.vue                     [NEW]
│               ├── UsageDashboard.vue                  [NEW]
│               └── Playground.vue                      [NEW]
│
├── deploy/
│   ├── docker/
│   │   └── postgres-init.sh                            [NEW]
│   └── k8s/                                            [NEW，Phase A 留空目录]
│
└── docs/
    ├── openapi.md                                      [NEW]
    ├── sdk-quickstart.md                               [NEW]
    └── vk-management.md                                [NEW]
```

---

## 4. 基线文件完整可粘贴内容

### 4.1 仓根 `pyproject.toml`（仅工作区配置）

```toml
[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "W", "F", "I", "B", "C4"]
ignore = ["E501", "B008"]

[tool.ruff.lint.per-file-ignores]
"__init__.py" = ["F401"]
```

### 4.2 `api/pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=61.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "lite-llm-studio"
version = "0.1.0"
description = "Lite LLM Studio - OpenAI-compatible gateway with VK / quota / failover"
readme = "README.md"
requires-python = ">=3.10,<3.13"
license = { text = "MIT" }
authors = [{ name = "rexlin600" }]

dependencies = [
    # Web 框架
    "fastapi==0.104.1",
    "uvicorn[standard]==0.24.0",
    "python-multipart==0.0.6",
    "pydantic>=2.7.0",
    "pydantic-settings>=2.0.0",
    "python-dotenv>=1.0.1",
    "email-validator>=2.1.0",

    # DB
    "sqlmodel>=0.0.14",
    "sqlalchemy>=2.0.0",
    "asyncpg>=0.28.0",
    "psycopg2-binary>=2.9.0",

    # 鉴权 / 安全
    "passlib[bcrypt]>=1.7.4",
    "python-jose[cryptography]>=3.3.0",
    "cryptography>=41.0.0",

    # 缓存 / 限流
    "redis>=5.0.0",

    # 序列化
    "orjson>=3.9.15",

    # LLM SDK（仅在 strategies/openai_compatible.py 内部使用）
    "langchain-openai>=1.2.1,<2.0.0",
    "httpx>=0.24.0,<0.28.0",

    # 日志
    "loguru>=0.7.3",
]

[project.optional-dependencies]
embedding-local = [
    "numpy>=1.24.0,<2.0",
    "transformers==4.47.1",
    "tokenizers>=0.15.0",
    "sentencepiece>=0.1.99",
    "safetensors>=0.4.0",
    "tiktoken>=0.5.0",
    "torch==2.6.0; sys_platform == 'linux'",
    "torch==2.6.0; sys_platform == 'win32'",
    "torch==2.6.0; sys_platform == 'darwin' and platform_machine == 'arm64'",
]

cloud-api = [
    "dashscope>=1.14.0",
    "zai-sdk>=0.2.0",
]

dev = [
    "pytest>=7.0.0",
    "pytest-asyncio>=0.21.0",
    "pytest-cov>=7.1.0",
    "anyio>=3.7.1",
    "httpx>=0.24.0,<0.28.0",
    "ruff>=0.14.10",
    "black>=23.0.0",
    "mypy>=1.0.0",
    "openai>=1.30.0",   # contract test 用
    "fakeredis>=2.20.0",
]

[tool.setuptools]
packages = ["src"]

[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "W", "F", "I", "B", "C4"]
ignore = ["E501", "B008"]

[tool.ruff.lint.per-file-ignores]
"__init__.py" = ["F401"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
python_files = "test_*.py"
filterwarnings = [
    "ignore::DeprecationWarning",
]

[tool.uv]
link-mode = "copy"
constraint-dependencies = ["bcrypt>=3.1.5,<4.1"]
```

### 4.3 `.gitignore`

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
*.egg-info/
.eggs/
.pytest_cache/
.mypy_cache/
.ruff_cache/
htmlcov/
.coverage
coverage.xml

# venv / uv
.venv/
venv/
.python-version

# Env
.env
.env.local
.env.*.local

# Logs / runtime
*.log
logs/
runtime/

# Node
node_modules/
dist/
.vite/

# IDE
.idea/
.vscode/
*.swp
.DS_Store

# Build artifacts
build/
sdk/python/dist/
sdk/python/build/
```

### 4.4 `api/.env.example`

```bash
# ─── App ───────────────────────────────────────────
DEBUG=false                                  # true 启用 uvicorn reload
HOST=0.0.0.0                                 # 监听地址
PORT=8200                                    # Studio 默认端口（与 data_hub 8100 / rag 8000 区分）

# ─── PostgreSQL（连接 llm_studio_db）─────────────────
DB_HOST=localhost                            # PG 服务地址
DB_PORT=5432                                 # PG 端口
DB_USER=llm_studio                           # 仅授权 llm_studio_db 的独立 user
DB_PASSWORD=                                 # 生产环境强口令
DB_NAME=llm_studio_db                        # 路线图 §1.5 约定库名

# ─── DB 连接池 ─────────────────────────────────────
DB_POOL_SIZE=5                               # 池常驻连接
DB_MAX_OVERFLOW=10                           # 突发溢出
DB_POOL_RECYCLE=3600                         # 回收秒
DB_ECHO=false                                # true 打印 SQL

# ─── Redis（VK 限流 + token 鉴权）─────────────────────
REDIS_HOST=localhost                         # Redis 地址
REDIS_PORT=6379                              # Redis 端口
REDIS_DB=2                                   # 与 data_hub / rag 错开（建议 0/1/2）
REDIS_PASSWORD=                              # 生产环境必填
REDIS_MAX_CONNECTIONS=200                    # 连接池上限

# ─── JWT（Admin 鉴权）──────────────────────────────
JWT_SECRET_KEY=change-me                     # 强随机串，缺失启动失败
JWT_ALGORITHM=HS256                          # 沿用 rag_workbench
JWT_EXPIRE_MINUTES=120                       # 默认 2h
JWT_REFRESH_THRESHOLD_MINUTES=5              # 剩余 ≤ 5 min 自动续签

# ─── 鉴权白名单 ────────────────────────────────────
# /v1/* 走 VK 鉴权（vk_auth.py 处理）；/admin/* 走 JWT；以下路径全免
AUTH_EXEMPT_PATHS=/health,/docs,/openapi.json,/api/v1/auth/register,/api/v1/auth/login,/v1/models
# admin role=user 可访问的子集（默认仅自己的资料）
ROLE_USER_API_WHITELIST=/api/v1/auth/logout,/api/v1/auth/profile

# ─── CORS ─────────────────────────────────────────
CORS_ORIGINS=http://localhost:9998,http://127.0.0.1:9998

# ─── 运行时目录（同 rag_workbench 约定）────────────────
# LLMSTUDIO_DATA_DIR=
# LLMSTUDIO_CACHE_DIR=
# LLMSTUDIO_LOG_DIR=

# ─── 日志 ─────────────────────────────────────────
LOG_LEVEL=INFO                               # DEBUG 详细日志
API_LOG_MAX_LENGTH=500                       # 请求/响应正文截断

# ─── Usage 计费 ────────────────────────────────────
USAGE_FLUSH_INTERVAL_SECONDS=5               # 异步刷盘间隔
USAGE_FLUSH_BATCH_SIZE=200                   # 单批写入条数

# ─── Provider 灾备 ─────────────────────────────────
PROVIDER_HEALTH_PROBE_INTERVAL_SECONDS=30    # 健康探针周期
PROVIDER_HEALTH_FAIL_THRESHOLD=3             # 连续失败 N 次摘除
PROVIDER_HEALTH_RECOVER_THRESHOLD=2          # 连续成功 N 次恢复

# ─── 厂商 Key（供 LLMConfig.api_key_env 引用）─────────
# OPENAI_API_KEY=
# DEEPSEEK_API_KEY=
# DASHSCOPE_API_KEY=
# ZHIPUAI_API_KEY=
# BYTEDANCE_API_KEY=
```

### 4.5 `README.md`

```markdown
# lite_llm_studio

模型类原子能力中枢：LLM / Embedding / Rerank Provider 管理 + Virtual Key + 限流 + 灾备 + Prompt + Playground。

详见 `docs/roadmap/三仓拆分路线图.md` §2.1 与 `docs/roadmap/lite_llm_studio_迁移手册.md`。

## 快速启动

```bash
docker-compose up -d        # 起 PG + Redis + studio + web
curl http://localhost:8200/health
```

## API

- OpenAI 兼容层：`POST /v1/{chat/completions, embeddings, rerank}`，`GET /v1/models`（VK 鉴权）
- Admin：`/admin/*`（JWT 鉴权）
- Auth：`POST /api/v1/auth/{register, login, logout}`

## SDK

```bash
pip install lite-llm-studio-sdk
```

```python
from lite_llm_studio_sdk import StudioClient
client = StudioClient(base_url="http://localhost:8200", api_key="vk_xxx")
resp = client.chat.completions.create(model="qwen-max", messages=[{"role": "user", "content": "你好"}])
```
```

### 4.6 `Dockerfile`（多阶段）

```dockerfile
# ─── Stage 1: deps ────────────────────────────────────────
FROM python:3.11-slim AS deps
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# 安装 uv
RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:${PATH}"

COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project \
    && uv export --frozen --no-dev --no-hashes > /tmp/requirements.txt

# ─── Stage 2: runtime ─────────────────────────────────────
FROM python:3.11-slim AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r studio && useradd -r -g studio -m -d /home/studio studio

COPY --from=deps /tmp/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY --chown=studio:studio api/src ./src
COPY --chown=studio:studio api/migrations ./migrations

USER studio
EXPOSE 8200

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8200/health || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8200", "--workers", "2"]
```

### 4.7 `docker-compose.yml`

```yaml
version: "3.9"

services:
  postgres:
    image: postgres:16-alpine
    container_name: lls-postgres
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: llm_studio_db
    volumes:
      - pg_data:/var/lib/postgresql/data
      - ./deploy/docker/postgres-init.sh:/docker-entrypoint-initdb.d/00-init.sh
    ports:
      - "55432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres -d llm_studio_db"]
      interval: 10s
      timeout: 3s
      retries: 5

  redis:
    image: redis:7-alpine
    container_name: lls-redis
    ports:
      - "56379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 3s
      retries: 5

  api:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: lls-api
    env_file: api/.env
    environment:
      DB_HOST: postgres
      DB_PORT: 5432
      REDIS_HOST: redis
      REDIS_PORT: 6379
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    ports:
      - "8200:8200"

  web:
    build:
      context: ./web
      dockerfile: Dockerfile
    container_name: lls-web
    environment:
      VITE_API_URL: http://localhost:8200
    ports:
      - "9998:80"
    depends_on:
      - api

volumes:
  pg_data:
```

### 4.8 `deploy/docker/postgres-init.sh`

```bash
#!/usr/bin/env bash
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "postgres" <<EOSQL
  -- llm_studio_db 由 POSTGRES_DB 自动创建，这里只补 user 隔离
  DO \$\$
  BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'llm_studio') THEN
      CREATE ROLE llm_studio WITH LOGIN PASSWORD 'llm_studio';
    END IF;
  END
  \$\$;
  GRANT ALL PRIVILEGES ON DATABASE llm_studio_db TO llm_studio;
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "llm_studio_db" <<EOSQL
  GRANT ALL ON SCHEMA public TO llm_studio;
EOSQL
```

### 4.9 `api/src/main.py`

```python
"""lite_llm_studio 后端入口。"""

import json
import os
import uuid
import warnings
from contextlib import asynccontextmanager

# 抑制启动期警告
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
warnings.filterwarnings("ignore", category=UserWarning)

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask as _BackgroundTask

from src.core.auth_middleware import AuthMiddleware
from src.core.config import (
    API_V1_PREFIX,
    APP_NAME,
    APP_VERSION,
    CORS_ORIGINS,
    DEBUG,
    HOST,
    PORT,
)
from src.core.database import check_db_connection, close_database, init_db
from src.core.logging import configure_third_party_loggers, request_id_var, setup_logger

# 确保 SQLModel.metadata 加载全部表
import src.models  # noqa: F401

logger = setup_logger(__name__)


class CustomJSONResponse(JSONResponse):
    """允许 NaN/Infinity 序列化，保留中文。"""

    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=True,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动期校验 DB、关停期释放资源。"""
    import asyncio

    configure_third_party_loggers()

    if os.getenv("TESTING") != "true":
        try:
            await asyncio.sleep(0.3)
            ok = await check_db_connection(retry=2, timeout=5.0)
            if ok:
                await init_db()
                from src.core.init_data import bootstrap_initial_data
                await bootstrap_initial_data()
                logger.info("[启动] 初始化完成")
            else:
                logger.warning("[启动] DB 不可达，部分功能不可用")
        except Exception as exc:
            logger.error("[启动] 失败 错误=%s", exc)

        # 启动后台健康探针
        from src.services.routing.health_probe import start_health_probe
        await start_health_probe()

        # 启动 usage 异步刷盘 worker
        from src.services.usage.usage_collector import start_usage_worker
        await start_usage_worker()

    try:
        yield
    except asyncio.CancelledError:
        return

    try:
        await close_database()
    except Exception as exc:
        logger.error("[关闭] 关闭 DB 失败 错误=%s", exc)

    try:
        from src.core.cache import get_redis
        await get_redis().aclose()
    except Exception as exc:
        logger.error("[关闭] 关闭 Redis 失败 错误=%s", exc)


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Lite LLM Studio - OpenAI-compatible gateway",
    default_response_class=CustomJSONResponse,
    lifespan=lifespan,
)


# 请求 ID 中间件 — 参照 rag_workbench
@app.middleware("http")
async def _request_id_middleware(request: Request, call_next):
    # 入站优先复用 X-Request-Id（路线图 §5.2 跨仓追踪）
    req_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())[:8]
    token = request_id_var.set(req_id)
    try:
        response = await call_next(request)
    except Exception:
        request_id_var.reset(token)
        raise

    response.headers["X-Request-Id"] = req_id
    existing_bg = response.background

    async def _cleanup():
        request_id_var.reset(token)
        if existing_bg is not None:
            await existing_bg()

    response.background = _BackgroundTask(_cleanup)
    return response


# 鉴权先注册（保证 CORS 包裹 401/403 响应）
app.add_middleware(AuthMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Access-Token", "X-Request-Id"],
)


# ─── 路由注册 ───────────────────────────────────────────
from src.controller.auth import auth_api
from src.controller.admin import (
    embedding_config_api,
    llm_config_api,
    playground_api,
    prompt_template_api,
    rerank_config_api,
    usage_api,
    vk_api,
)
from src.controller.openai import (
    chat_completions_api,
    embeddings_api,
    models_api,
    rerank_api,
)

# Auth（exempt）
app.include_router(auth_api.router, prefix=API_V1_PREFIX)

# OpenAI 兼容层（VK 鉴权）
app.include_router(chat_completions_api.router, prefix="/v1")
app.include_router(embeddings_api.router, prefix="/v1")
app.include_router(rerank_api.router, prefix="/v1")
app.include_router(models_api.router, prefix="/v1")

# Admin（JWT 鉴权）
app.include_router(llm_config_api.router, prefix="/admin")
app.include_router(embedding_config_api.router, prefix="/admin")
app.include_router(rerank_config_api.router, prefix="/admin")
app.include_router(prompt_template_api.router, prefix="/admin")
app.include_router(vk_api.router, prefix="/admin")
app.include_router(usage_api.router, prefix="/admin")
app.include_router(playground_api.router, prefix="/admin")


@app.get("/")
async def root():
    return {
        "message": f"{APP_NAME} API",
        "version": APP_VERSION,
        "docs": "/docs",
        "openai_prefix": "/v1",
        "admin_prefix": "/admin",
    }


@app.get("/health")
async def health_check():
    db_ok = await check_db_connection()
    return {
        "status": "healthy" if db_ok else "unhealthy",
        "database": "connected" if db_ok else "disconnected",
    }


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, reload=DEBUG)
```

### 4.10 `api/src/core/config.py`

```python
"""应用配置：Pydantic Settings 风格，所有可配置项均列出。"""

import logging as _logging
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

API_DIR = Path(__file__).parent.parent.parent
BASE_DIR = API_DIR.parent

env_file = API_DIR / ".env"
if env_file.exists():
    load_dotenv(env_file)
else:
    _logging.warning("未找到 .env: %s，请从 .env.example 复制", env_file)

from src.core.runtime_paths import (  # noqa: E402
    LOG_DIR,
    RUNTIME_CACHE_ROOT,
    RUNTIME_DATA_ROOT,
    RUNTIME_LOG_ROOT,
)


def _split_env_list(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


# ─── App ─────────────────────────────────────────────────
APP_NAME = "Lite LLM Studio"
APP_VERSION = "0.1.0"
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8200"))
API_V1_PREFIX = "/api/v1"
API_LOG_MAX_LENGTH = int(os.getenv("API_LOG_MAX_LENGTH", "500"))

# ─── CORS ────────────────────────────────────────────────
CORS_ORIGINS: List[str] = _split_env_list(
    os.getenv("CORS_ORIGINS", "http://localhost:9998,http://127.0.0.1:9998")
)

# ─── JWT ─────────────────────────────────────────────────
_jwt_secret = os.getenv("JWT_SECRET_KEY")
if not _jwt_secret:
    raise RuntimeError("Missing JWT_SECRET_KEY in .env")
JWT_SECRET_KEY: str = _jwt_secret
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "120"))
JWT_REFRESH_THRESHOLD_MINUTES = int(os.getenv("JWT_REFRESH_THRESHOLD_MINUTES", "5"))

# ─── Redis ───────────────────────────────────────────────
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "2"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", "200"))

# ─── Auth 白名单 ──────────────────────────────────────────
_exempt_raw = os.getenv("AUTH_EXEMPT_PATHS")
_user_wl_raw = os.getenv("ROLE_USER_API_WHITELIST")
if not _exempt_raw:
    raise RuntimeError("Missing AUTH_EXEMPT_PATHS in .env")
if not _user_wl_raw:
    raise RuntimeError("Missing ROLE_USER_API_WHITELIST in .env")
AUTH_EXEMPT_PATHS = _split_env_list(_exempt_raw)
ROLE_USER_API_WHITELIST = _split_env_list(_user_wl_raw)

# ─── PostgreSQL ──────────────────────────────────────────
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_USER = os.getenv("DB_USER", "llm_studio")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "llm_studio_db")

if DB_PASSWORD:
    DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
else:
    DATABASE_URL = f"postgresql+asyncpg://{DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", "30"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "3600"))
DB_ECHO = os.getenv("DB_ECHO", "false").lower() == "true"

# ─── 运行时目录 ───────────────────────────────────────────
DATA_DIR = RUNTIME_DATA_ROOT
CACHE_DIR = RUNTIME_CACHE_ROOT
RUNTIME_LOG_DIR = RUNTIME_LOG_ROOT

# ─── Usage 落库 ──────────────────────────────────────────
USAGE_FLUSH_INTERVAL_SECONDS = float(os.getenv("USAGE_FLUSH_INTERVAL_SECONDS", "5"))
USAGE_FLUSH_BATCH_SIZE = int(os.getenv("USAGE_FLUSH_BATCH_SIZE", "200"))

# ─── Provider 灾备 ───────────────────────────────────────
PROVIDER_HEALTH_PROBE_INTERVAL_SECONDS = int(
    os.getenv("PROVIDER_HEALTH_PROBE_INTERVAL_SECONDS", "30")
)
PROVIDER_HEALTH_FAIL_THRESHOLD = int(os.getenv("PROVIDER_HEALTH_FAIL_THRESHOLD", "3"))
PROVIDER_HEALTH_RECOVER_THRESHOLD = int(os.getenv("PROVIDER_HEALTH_RECOVER_THRESHOLD", "2"))
```

### 4.11 `api/src/core/database.py`

直接照搬 rag_workbench `api/src/core/database.py`，仅 `DATABASE_URL` 与 `setup_logger` 的 import 路径不变。代码已在路线图 §1.4 与现有实现中验证，无改造点。

### 4.12 `api/src/core/logging.py`

直接照搬 rag_workbench `api/src/core/logging.py` 全文，**保留** `request_id_var: ContextVar`、`_RequestIdFilter`、`_AlignedFormatter`、`configure_third_party_loggers`、`setup_logger`。仅把 `from src.core.config import LOG_DIR` 保持不变（指向新仓的 `runtime_paths.py`）。

### 4.13 `api/src/core/security.py`

直接照搬 rag_workbench `api/src/core/security.py` 全文（`hash_password` / `verify_password` / `create_access_token` / `decode_access_token` / `is_token_invalid`）。

### 4.14 `api/src/core/auth_middleware.py`

照搬 rag_workbench `auth_middleware.py`；唯一改造点：

- 把 `from src.services.common.base_service import SoftDeleteMixin` 保持不变（本仓 §7 已搬迁 base_service.py）
- 增加路径白名单识别：`path.startswith("/v1/")` 走 VK 鉴权由 `vk_auth.py` 在 endpoint 依赖项处理，本中间件直接放行 `/v1/*`（在 `_is_exempt_path` 末尾追加判断）

### 4.15 `api/src/core/cache.py`

直接照搬 rag_workbench `cache.py`。

### 4.16 `api/src/core/runtime_paths.py`

照搬 rag_workbench `runtime_paths.py`，把 `APP_NAME / APP_SLUG / RAGWB_*` 改名为：

```python
APP_NAME = "Lite LLM Studio"
APP_SLUG = "lite-llm-studio"
# 环境变量名
RUNTIME_DATA_ROOT = ensure_dir(_resolve_root("LLMSTUDIO_DATA_DIR", _platform_data_dir))
RUNTIME_CACHE_ROOT = ensure_dir(_resolve_root("LLMSTUDIO_CACHE_DIR", _platform_cache_dir))
RUNTIME_LOG_ROOT = ensure_dir(_resolve_root("LLMSTUDIO_LOG_DIR", _platform_log_dir))
```

仅保留 `TOKENIZER_CACHE_ROOT`、`LOG_DIR`，删除 rag_workbench 中的 `COLLECTION_META_DIR / DB_DIR / DOCS_DIR / LOAD_DIR / CHUNK_DIR / EMBED_DIR / STORE_LOG_DIR / ORIGINAL_DOCUMENT_DIR`（本仓不处理文档）。

### 4.17 `api/src/core/init_data.py`

```python
"""启动期初始化：创建默认 admin、内置 prompt 模板、首把 system VK。"""

import os
from sqlalchemy import select

from src.core.database import AsyncSessionLocal
from src.core.logging import setup_logger
from src.core.security import hash_password
from src.models.user import User

logger = setup_logger(__name__)


async def bootstrap_initial_data() -> None:
    """幂等：首启动创建默认 admin。"""
    async with AsyncSessionLocal() as session:
        stmt = select(User).where(User.role == "admin")
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing:
            return

        admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@localhost")
        admin_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "ChangeMe-2026")
        admin = User(
            account="admin",
            email=admin_email,
            password_hash=hash_password(admin_password),
            role="admin",
            nickname="Administrator",
        )
        session.add(admin)
        await session.commit()
        logger.info("[初始化] 默认 admin 已创建 邮箱=%s", admin_email)

    # 后续：内置 prompt 模板播种留待 §7 的 PromptTemplateService.seed_builtin() 实现
```

### 4.18 `web/package.json`

```json
{
  "name": "lite-llm-studio-web",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview",
    "lint": "eslint . --fix"
  },
  "dependencies": {
    "@codemirror/lang-json": "^6.0.2",
    "@codemirror/state": "^6.5.2",
    "@codemirror/theme-one-dark": "^6.1.3",
    "@codemirror/view": "^6.39.4",
    "@vueuse/core": "^10.11.0",
    "axios": "^1.6.2",
    "codemirror": "^6.0.2",
    "echarts": "^5.5.0",
    "eventsource-parser": "^3.0.8",
    "lucide-vue-next": "^0.344.0",
    "marked": "^17.0.1",
    "pinia": "^3.0.4",
    "radix-vue": "^1.9.0",
    "tailwind-merge": "^2.2.0",
    "vue": "^3.5.0",
    "vue-router": "^4.3.0"
  },
  "devDependencies": {
    "@eslint/js": "^9.15.0",
    "@types/node": "^20.11.0",
    "@vitejs/plugin-vue": "^5.0.0",
    "@vue/eslint-config-typescript": "^14.6.0",
    "autoprefixer": "^10.4.16",
    "eslint": "^9.15.0",
    "eslint-plugin-vue": "^9.28.0",
    "postcss": "^8.4.35",
    "tailwindcss": "^3.4.1",
    "typescript": "^5.4.5",
    "typescript-eslint": "^8.15.0",
    "vite": "^5.2.11",
    "vue-tsc": "^2.0.6"
  }
}
```

### 4.19 `web/vite.config.ts`

```ts
import vue from '@vitejs/plugin-vue'
import path from 'node:path'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
  build: {
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        manualChunks: {
          'vue-vendor': ['vue', 'vue-router', 'pinia', '@vueuse/core'],
          'codemirror': [
            'codemirror',
            '@codemirror/view',
            '@codemirror/state',
            '@codemirror/lang-json',
            '@codemirror/theme-one-dark',
          ],
          'ui-vendor': ['radix-vue', 'lucide-vue-next'],
          'echarts': ['echarts'],
        },
      },
    },
  },
  server: {
    host: '127.0.0.1',
    port: 9998,
    strictPort: false,
    proxy: {
      '/api': { target: 'http://localhost:8200', changeOrigin: true },
      '/v1': { target: 'http://localhost:8200', changeOrigin: true },
      '/admin': { target: 'http://localhost:8200', changeOrigin: true },
    },
  },
})
```

### 4.20 `web/tailwind.config.js`

```js
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: { extend: {} },
  plugins: [],
}
```

### 4.21 `web/postcss.config.js`

```js
export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
}
```

### 4.22 `web/tsconfig.json`

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "strict": true,
    "jsx": "preserve",
    "sourceMap": true,
    "resolveJsonModule": true,
    "esModuleInterop": true,
    "allowSyntheticDefaultImports": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "skipLibCheck": true,
    "paths": { "@/*": ["./src/*"] },
    "baseUrl": "."
  },
  "include": ["src/**/*", "src/**/*.vue"],
  "exclude": ["node_modules", "dist"]
}
```

### 4.23 `web/index.html`

```html
<!DOCTYPE html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Lite LLM Studio</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
```

### 4.24 `web/src/main.ts`

```ts
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './style.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
```

### 4.25 `web/src/router/index.ts`

```ts
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'Login', component: () => import('@/pages/auth/Login.vue') },
  { path: '/register', name: 'Register', component: () => import('@/pages/auth/Register.vue') },
  {
    path: '/',
    component: () => import('@/components/layouts/MainLayout.vue'),
    redirect: '/admin/llm',
    children: [
      { path: 'admin/llm', name: 'LLMConfigs', component: () => import('@/pages/admin/LLMConfigs.vue'), meta: { title: 'LLM 配置' } },
      { path: 'admin/embedding', name: 'EmbeddingConfigs', component: () => import('@/pages/admin/EmbeddingConfigs.vue'), meta: { title: 'Embedding 配置' } },
      { path: 'admin/rerank', name: 'RerankConfigs', component: () => import('@/pages/admin/RerankConfigs.vue'), meta: { title: 'Rerank 配置' } },
      { path: 'admin/prompt', name: 'PromptTemplates', component: () => import('@/pages/admin/PromptTemplates.vue'), meta: { title: 'Prompt 模板' } },
      { path: 'admin/vk', name: 'VirtualKeys', component: () => import('@/pages/admin/VirtualKeys.vue'), meta: { title: 'Virtual Keys' } },
      { path: 'admin/usage', name: 'UsageDashboard', component: () => import('@/pages/admin/UsageDashboard.vue'), meta: { title: '用量统计' } },
      { path: 'admin/playground', name: 'Playground', component: () => import('@/pages/admin/Playground.vue'), meta: { title: 'Playground' } },
    ],
  },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to, _from, next) => {
  if (to.name === 'Login' || to.name === 'Register') return next()
  const token = localStorage.getItem('access_token')
  if (!token) {
    return next({ name: 'Login', query: { redirect: to.fullPath } })
  }
  next()
})

export default router
```

### 4.26 `web/src/services/axios.ts`

照搬 rag_workbench `web/src/services/axios.ts`，唯一改造：把 `API_BASE_URL` 默认值改为 `http://localhost:8200`。

---

## 5. Models（完整 SQLModel 定义）

### 5.1 搬迁模型（结构不变）

| 文件 | 源 | 改造点 |
|---|---|---|
| `api/src/models/user.py` | rag_workbench `api/src/models/user.py` | 零改造 |
| `api/src/models/llm_config.py` | rag_workbench `api/src/models/llm_config.py` | 零改造（已天然适配 OpenAI 兼容契约：`provider / model_name / base_url / api_key_env / default_parameters / provider_extra / extra_headers / capability flags`） |
| `api/src/models/embedding_model.py` | rag_workbench `api/src/models/embedding_model.py` | 零改造 |
| `api/src/models/rerank_config.py` | rag_workbench `api/src/models/rerank_config.py` | 零改造 |
| `api/src/models/prompt_template.py` | rag_workbench `api/src/models/prompt_template.py` | 删除业务侧 `template_type` 中"问答 / 摘要 / 答案精炼"等业务编号说明，文档化为"系统提示词模板"通用注释；表结构不变 |

### 5.2 新增模型 `virtual_key.py`

```python
"""Virtual Key 模型 - OpenAI 兼容层 API 凭据。"""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Integer, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel, Text


class VirtualKeyBase(SQLModel):
    """VK 公共字段。"""

    name: str = Field(max_length=128, description="VK 业务名（如 'data_hub'、'rag_app'）", index=True)
    hashed_key: str = Field(
        sa_column=Column(Text, nullable=False, unique=True),
        description="VK SHA256 摘要；明文仅创建时返回一次",
    )
    key_prefix: str = Field(
        max_length=16,
        description="key 的前 8 字符明文，用于 UI 展示（vk_abc1...）",
        index=True,
    )
    owner: str = Field(max_length=128, description="持有方标识（user account / service name）")

    # 允许的模型白名单（空表示允许所有 enabled 模型）
    allowed_models: List[str] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False, server_default="[]"),
        description="允许调用的 model_name 列表；空数组=全部已启用模型",
    )

    # 限流配置
    rpm: int = Field(default=60, description="每分钟请求上限；0=不限")
    tpm: int = Field(default=60000, description="每分钟 token 上限；0=不限")
    monthly_quota: int = Field(
        default=0,
        sa_column=Column(BigInteger, nullable=False, server_default="0"),
        description="月度 token 配额；0=不限；超出返回 402",
    )

    is_enabled: bool = Field(default=True, description="是否启用")


class VirtualKey(VirtualKeyBase, table=True):
    __tablename__ = "virtual_key"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )

    __table_args__ = (UniqueConstraint("name", name="uk_vk_name"),)
```

### 5.3 新增模型 `usage_record.py`

```python
"""Usage 记录 - 每次 OpenAI 兼容调用一行。"""

from datetime import datetime
from typing import Optional

from sqlalchemy import TIMESTAMP, BigInteger, Index, Integer, Numeric, func
from sqlmodel import Column, Field, SQLModel


class UsageRecord(SQLModel, table=True):
    """每次 chat/embeddings/rerank 调用落一行，由 usage_collector 异步批量写入。"""

    __tablename__ = "usage_record"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    vk_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    vk_name: str = Field(max_length=128, description="冗余 VK 名，便于报表")
    model: str = Field(max_length=128, index=True)
    provider: str = Field(max_length=64, index=True)
    endpoint: str = Field(
        max_length=32,
        description="chat | embeddings | rerank",
        index=True,
    )

    prompt_tokens: int = Field(default=0)
    completion_tokens: int = Field(default=0)
    total_tokens: int = Field(default=0)
    latency_ms: int = Field(default=0, description="端到端耗时毫秒")
    cost: Optional[float] = Field(
        default=None,
        sa_column=Column(Numeric(12, 6), nullable=True),
        description="计费金额（USD），未配置 pricing 时为 NULL",
    )

    status_code: int = Field(default=200, description="HTTP 状态码（200/429/402/5xx）")
    request_id: Optional[str] = Field(default=None, max_length=64, index=True)
    ts: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
        description="调用时间",
    )

    __table_args__ = (
        Index("ix_usage_vk_ts", "vk_id", "ts"),
        Index("ix_usage_model_ts", "model", "ts"),
    )
```

> Usage 表不带 `deleted_flag`，按时间分区归档；保留窗口由 OPS 定期 `DELETE WHERE ts < now() - interval '90 days'`。

---

## 6. Schemas（Pydantic v2）

> 所有 schema 使用 Pydantic v2，`model_config = {"from_attributes": True}` 配置 ORM 模式。

### 6.1 `schemas/openai/chat.py`

字段（OpenAI 官方契约对齐，删除 `function_call`/`functions` 已废弃字段）：

| 类 | 字段 | 类型 | 验证 |
|---|---|---|---|
| `ChatMessage` | `role` | `Literal["system","user","assistant","tool"]` | 必填 |
|  | `content` | `str \| list[dict]` | 必填；vision 用 list |
|  | `name` | `Optional[str]` | 可选 |
|  | `tool_call_id` | `Optional[str]` | role=tool 时必填 |
|  | `tool_calls` | `Optional[list[ToolCall]]` | role=assistant 时可选 |
| `ToolCall` | `id` | `str` | 必填 |
|  | `type` | `Literal["function"]` | 默认 function |
|  | `function` | `ToolCallFunction` | 必填 |
| `ToolDefinition` | `type` | `Literal["function"]` | 默认 function |
|  | `function` | `dict` | JSON schema |
| `ChatCompletionRequest` | `model` | `str` | 必填；查 LLMConfig.model_name |
|  | `messages` | `list[ChatMessage]` | 非空 |
|  | `stream` | `bool` | 默认 False |
|  | `temperature` | `Optional[float]` | 0 ≤ x ≤ 2 |
|  | `top_p` | `Optional[float]` | 0 < x ≤ 1 |
|  | `max_tokens` | `Optional[int]` | > 0；o-系列内部转 max_completion_tokens |
|  | `max_completion_tokens` | `Optional[int]` | > 0 |
|  | `presence_penalty`/`frequency_penalty` | `Optional[float]` | -2 ≤ x ≤ 2 |
|  | `stop` | `Optional[str \| list[str]]` |  |
|  | `seed` | `Optional[int]` |  |
|  | `response_format` | `Optional[dict]` | structured output |
|  | `tools` | `Optional[list[ToolDefinition]]` |  |
|  | `tool_choice` | `Optional[str \| dict]` |  |
|  | `reasoning_effort` | `Optional[Literal["low","medium","high"]]` | o-系列 |
|  | `user` | `Optional[str]` | OpenAI 风控 ID |
| `Choice` | `index` | `int` |  |
|  | `message` | `ChatMessage` |  |
|  | `finish_reason` | `Literal["stop","length","tool_calls","content_filter"]` |  |
| `Usage` | `prompt_tokens`/`completion_tokens`/`total_tokens` | `int` |  |
|  | `reasoning_tokens` | `Optional[int]` | 兼容 reasoning_content |
| `ChatCompletionResponse` | `id` | `str` | `chatcmpl-xxx` |
|  | `object` | `Literal["chat.completion"]` |  |
|  | `created` | `int` | unix 秒 |
|  | `model` | `str` |  |
|  | `choices` | `list[Choice]` |  |
|  | `usage` | `Usage` |  |
| `ChatCompletionStreamDelta` | `role` / `content` / `reasoning_content` / `tool_calls` | 同上，全可选 |
| `ChatCompletionChunk` | `id` / `object="chat.completion.chunk"` / `created` / `model` / `choices: list[{index, delta, finish_reason}]` |  |

### 6.2 `schemas/openai/embeddings.py`

| 类 | 字段 | 类型 | 验证 |
|---|---|---|---|
| `EmbeddingRequest` | `model` | `str` | 必填 |
|  | `input` | `str \| list[str]` | 非空；list 长度 ≤ 2048 |
|  | `encoding_format` | `Literal["float","base64"]` | 默认 float |
|  | `dimensions` | `Optional[int]` | 必须在 EmbeddingModel.dimensions 中 |
|  | `user` | `Optional[str]` |  |
| `EmbeddingItem` | `index` / `embedding: list[float] \| str` / `object="embedding"` |  |
| `EmbeddingUsage` | `prompt_tokens` / `total_tokens` |  |
| `EmbeddingResponse` | `object="list"` / `data: list[EmbeddingItem]` / `model` / `usage` |  |

### 6.3 `schemas/openai/rerank.py`

Cohere 风格契约（Voyage / Jina 通用）：

| 类 | 字段 | 类型 | 验证 |
|---|---|---|---|
| `RerankRequest` | `model` | `str` | 必填 |
|  | `query` | `str` | 非空 |
|  | `documents` | `list[str] \| list[dict]` | 长度 ≥ 1 |
|  | `top_n` | `Optional[int]` | 默认全返 |
|  | `return_documents` | `bool` | 默认 True |
| `RerankResultItem` | `index` / `relevance_score: float` / `document: Optional[dict]` |  |
| `RerankResponse` | `id` / `results: list[RerankResultItem]` / `meta: {api_version, billed_units: {search_units}}` |  |

### 6.4 `schemas/openai/models.py`

| 类 | 字段 |
|---|---|
| `ModelInfo` | `id: str`、`object="model"`、`created: int`、`owned_by: str`（=provider）、`capabilities: dict`（streaming/vision/function/reasoning） |
| `ModelListResponse` | `object="list"`、`data: list[ModelInfo]` |

### 6.5 `schemas/admin/llm_config.py`

照搬 rag_workbench `schemas/configuration/req/llm_config_req.py` 与 `resp/llm_config_resp.py`，类名保留：
- `LLMConfigCreate` / `LLMConfigUpdate` / `LLMConfigRead` / `LLMConfigTestRequest` / `LLMConfigTestResponse`
- 字段对齐 `LLMConfig` ORM；新增 `runtime_params` 透传字段（已有）

### 6.6 `schemas/admin/embedding.py`、`schemas/admin/rerank.py`、`schemas/admin/prompt_template.py`

照搬 rag_workbench 对应 `schemas/resource/req/` 与 `schemas/configuration/req|resp/prompt_template_*.py`，类名保留：
- `EmbeddingModelCreate / Update / Read`
- `RerankConfigCreate / Update / Read`
- `PromptTemplateCreate / Update / Query / Read / ListResponse / Info / ToggleRequest / BatchDeleteRequest / BatchToggleRequest`

### 6.7 `schemas/admin/vk.py`

| 类 | 字段 | 验证 |
|---|---|---|
| `VKCreate` | `name: str (3-128)`、`owner: str`、`allowed_models: list[str]=[]`、`rpm: int=60 (≥0)`、`tpm: int=60000 (≥0)`、`monthly_quota: int=0 (≥0)` |  |
| `VKUpdate` | 同上字段全部 Optional |  |
| `VKCreateResponse` | `id`、`name`、`key: str`（**明文，仅创建返回一次**）、`key_prefix`、`created_at` |  |
| `VKRead` | `id`、`name`、`owner`、`key_prefix`、`allowed_models`、`rpm`、`tpm`、`monthly_quota`、`is_enabled`、`created_at` |  |
| `VKListResponse` | `items: list[VKRead]`、`total: int`、`page`、`page_size` |  |
| `VKRotateResponse` | `key: str`、`key_prefix: str` | 旋转后明文一次 |

### 6.8 `schemas/admin/usage.py`

| 类 | 字段 |
|---|---|
| `UsageQuery` | `vk_id?`、`model?`、`provider?`、`endpoint?`、`start_ts?`、`end_ts?`、`group_by: Literal["vk","model","provider","day","hour"]`、`page`、`page_size` |
| `UsageAggregateRow` | `dim_key: str`（分组键）、`prompt_tokens`、`completion_tokens`、`total_tokens`、`request_count`、`avg_latency_ms`、`error_count`、`cost?` |
| `UsageAggregateResponse` | `rows: list[UsageAggregateRow]`、`total_requests: int`、`total_tokens: int` |

### 6.9 `schemas/admin/playground.py`

| 类 | 字段 |
|---|---|
| `PlaygroundChatRequest` | `model: str`、`messages: list[ChatMessage]`、`stream: bool=False`、`runtime_params?: dict` |
| `PlaygroundEmbedRequest` | `model: str`、`input: str \| list[str]` |
| `PlaygroundRerankRequest` | `model: str`、`query: str`、`documents: list[str]`、`top_n?: int` |
| `PlaygroundResponse` | 复用对应 OpenAI Response + `usage_record_id: int`（便于 UI 查 usage 详情） |

### 6.10 `schemas/auth.py`

合并 rag_workbench `schemas/auth/req/auth_req.py` + `resp/auth_resp.py`：`UserRegister / UserLogin / UserProfileUpdate / UserInfo / TokenResponse`。

### 6.11 `schemas/common/`

- `pagination.py`：`PageQuery(page: int=1, page_size: int=20)`、`PageResponse[T]`
- `error.py`：`ErrorDetail(code: str, message: str, type: str)`、`OpenAIError(error: ErrorDetail)`（OpenAI 错误响应统一壳）

---

## 7. Services（接口骨架）

> 所有方法用 stub + docstring 标明：搬迁来源 / 业务职责 / 关键依赖。实施时填充业务体，签名保持稳定。

### 7.1 `services/providers/llm/factory/base.py` [NEW]

```python
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator
from src.schemas.openai.chat import ChatCompletionRequest, ChatCompletionResponse, ChatCompletionChunk


class BaseChatProvider(ABC):
    """Chat Provider 抽象。所有 LLM strategy 必须实现此接口。"""

    @abstractmethod
    async def chat(self, req: ChatCompletionRequest) -> ChatCompletionResponse:
        """非流式 chat completion。"""

    @abstractmethod
    async def stream_chat(self, req: ChatCompletionRequest) -> AsyncIterator[ChatCompletionChunk]:
        """流式 chat completion；逐 chunk yield。"""
```

### 7.2 `services/providers/llm/factory/factory.py` [FROM api/src/services/pipeline/engine/llm/factory.py]

保留全文（含 `_cache`、`_cache_lock`、`_route_params`、`_normalize_base_url`、`_resolve_api_key`、`_cache_key`、`_get_or_build_chat_model`、`clear_cache`、`split_runtime_overrides`）。改造点：
- import 路径 `from src.models.llm_config import LLMConfig` 不变
- 上层包装类（`LLMRunnable` 已在 `runnable.py`）通过 `_get_or_build_chat_model(llm_config)` 拿 `ChatOpenAIExtended` 实例

### 7.3 `services/providers/llm/strategies/openai_compatible.py` [FROM api/src/services/pipeline/engine/llm/chat_model.py]

照搬 `ChatOpenAIExtended` 类（保留流式 `_convert_chunk_to_generation_chunk` 与非流式 `_create_chat_result` 的 `reasoning_content` 注入逻辑）。

### 7.4 `services/providers/llm/runnable.py` [FROM api/src/services/pipeline/engine/llm/runnable.py]

`LLMRunnable` 门面类全量搬迁。该类是上层（OpenAI 兼容 controller）唯一调用点。

### 7.5 `services/providers/llm/types.py` [FROM api/src/services/pipeline/engine/llm/types.py]

`Message / LLMResponse / StreamChunk / StreamChunkType / build_messages` 全量搬迁。

### 7.6 `services/providers/embedding/factory/factory.py` [FROM api/src/services/pipeline/engine/embedding/factory.py]

`EmbeddingStrategyFactory` 全量搬迁（保留 `_cache`、`_strategy_classes`、`_get_cache_key`、`create`、`clear_cache`、`is_registered`）。

### 7.7 `services/providers/embedding/strategies/*` [FROM rag_workbench]

3 个 strategy 直接搬迁：
- `alibaba_cloud_embedding.py` — DashScope
- `huggingface_embedding.py` — 本地 BGE
- `zhipuai_embedding.py` — 智谱

### 7.8 `services/providers/rerank/factory/factory.py` [FROM api/src/services/pipeline/engine/rerank/factory.py]

`RerankStrategyFactory` 全量搬迁（保留 `_strategies`、`_instances`、`_provider_aliases`、`create`、`_normalize_provider`、`clear_cache`）。

### 7.9 `services/providers/rerank/strategies/*` [FROM rag_workbench]

3 个 strategy 直接搬迁：alibaba / local / zhipuai。

### 7.10 `services/routing/provider_router.py` [NEW]

```python
class ProviderRouter:
    """主备 Provider 路由 + 失败切换。

    业务流程：
    1. resolve(model_name) → 按 LLMConfig.is_enabled + Health 状态选主
    2. 主调用失败（连接错误 / 5xx / timeout）→ 标记一次失败 → 自动切备
    3. 备用 provider 由 LLMConfig.provider_extra['failover_to'] 指定
    """

    def __init__(self, session): self.session = session

    async def resolve(self, model_name: str) -> "LLMConfig":
        """根据 model_name 路由到可用 LLMConfig；优先返回健康的主 provider。"""

    async def resolve_with_failover(self, model_name: str) -> list["LLMConfig"]:
        """返回 [primary, failover_1, failover_2, ...] 按健康度排序。"""

    async def mark_failure(self, llm_config_id: int, error: str) -> None:
        """记录一次失败到 Redis（key=`provider:health:{id}`），触发健康探针重评估。"""
```

### 7.11 `services/routing/health_probe.py` [NEW]

```python
async def start_health_probe() -> None:
    """启动后台 asyncio.Task：每 PROVIDER_HEALTH_PROBE_INTERVAL_SECONDS 跑一次。

    对每个 enabled LLMConfig 发 1 次最小 chat 请求（messages=[{role:user, content:'ping'}]）；
    连续 PROVIDER_HEALTH_FAIL_THRESHOLD 次失败 → Redis 标记为 unhealthy；
    连续 PROVIDER_HEALTH_RECOVER_THRESHOLD 次成功 → 恢复为 healthy。
    """

async def stop_health_probe() -> None:
    """优雅停止后台 task；lifespan shutdown 调用。"""
```

### 7.12 `services/routing/rate_limiter.py` [NEW]

```python
class RateLimiter:
    """Redis token bucket。

    沿用 rag_workbench CLAUDE.md HSET 单字段约定：所有 hash 写入用
    `HSET key field value` 单字段形式（不传 mapping），保证 Redis 5/6 server 兼容。
    """

    def __init__(self, redis_client): self.redis = redis_client

    async def check_rpm(self, vk_id: int, rpm_limit: int) -> bool:
        """滑动窗口：当前分钟 request count < rpm_limit 时放行并 INCR。
        实现：key=`rl:rpm:{vk_id}:{minute}`，EXPIRE 60s。"""

    async def consume_tpm(self, vk_id: int, tokens: int, tpm_limit: int) -> bool:
        """滑动窗口 token 消耗；超额返 False。
        实现：key=`rl:tpm:{vk_id}:{minute}`，INCRBY tokens，EXPIRE 60s。"""

    async def check_monthly_quota(self, vk_id: int, tokens: int, quota: int) -> bool:
        """累计月度配额检查；hash key=`rl:quota:{vk_id}:{YYYY-MM}` field=tokens。
        写入使用 HSET key field value 单字段调用，HINCRBY 自动 fallback。"""
```

### 7.13 `services/vk/vk_service.py` [NEW]

```python
class VKService(BaseService):
    """Virtual Key CRUD + 鉴权解析。"""

    async def create_vk(self, payload: VKCreate) -> VKCreateResponse:
        """生成 32 字节随机 key（`vk_` + base32），SHA256 入库；明文仅本次返回。"""

    async def list_vks(self, page: int, page_size: int) -> VKListResponse:
        """分页查询；过滤 deleted_flag=False。"""

    async def get_vk(self, vk_id: int) -> Optional[VKRead]:
        """单条查询。"""

    async def update_vk(self, vk_id: int, payload: VKUpdate) -> VKRead:
        """更新 name/allowed_models/rpm/tpm/monthly_quota/is_enabled。"""

    async def soft_delete_vk(self, vk_id: int) -> None:
        """软删除；中间件下次查询失败 → 401。"""

    async def rotate_vk(self, vk_id: int) -> VKRotateResponse:
        """旋转：生成新 key、更新 hashed_key、明文返回一次。"""

    async def resolve_vk(self, raw_key: str) -> Optional[VirtualKey]:
        """VK 鉴权入口：raw_key SHA256 → 查 hashed_key → 返回 VK。
        命中 Redis cache（key=`vk:cache:{hashed[:16]}`，TTL=60s）。"""
```

### 7.14 `services/vk/quota_service.py` [NEW]

```python
class QuotaService:
    """月度配额追踪 + 用量上报联动。"""

    async def check_before_request(self, vk: VirtualKey) -> tuple[bool, str]:
        """请求前检查月度剩余；返回 (允许, 拒绝原因)。"""

    async def commit_usage(self, vk_id: int, tokens: int) -> None:
        """请求结束后扣减；HINCRBY `rl:quota:{vk_id}:{YYYY-MM}` tokens。"""
```

### 7.15 `services/usage/usage_collector.py` [NEW]

```python
_buffer: asyncio.Queue["UsageRecord"] = ...   # 进程内 buffer

async def report(record: UsageRecord) -> None:
    """业务路径 fire-and-forget 上报；不阻塞响应。
    把 record put 进 _buffer，由后台 worker 批量落库。"""

async def start_usage_worker() -> None:
    """启动后台 task：循环 await 至少 1 条 → flush 满批/达时限。
    批大小 USAGE_FLUSH_BATCH_SIZE，最大延迟 USAGE_FLUSH_INTERVAL_SECONDS。"""

async def stop_usage_worker() -> None:
    """优雅停止：把 buffer 剩余条目一次性 flush 后退出。"""
```

### 7.16 `services/usage/usage_query_service.py` [NEW]

```python
class UsageQueryService(BaseService):
    """聚合查询：按 VK / model / provider / day / hour 维度。"""

    async def aggregate(self, q: UsageQuery) -> UsageAggregateResponse:
        """按 group_by 聚合 prompt_tokens/completion_tokens/total_tokens/request_count/avg_latency_ms。"""

    async def list_recent(self, vk_id: int, limit: int = 50) -> list[UsageRecord]:
        """单 VK 最近 N 条调用记录（debug 用）。"""
```

### 7.17 `services/prompt/prompt_template_service.py` [FROM api/src/services/configuration/prompt_template_manage_service.py]

`PromptTemplateManageService` 全量搬迁，类名改为 `PromptTemplateService`。删除业务相关方法（如 RAG 模板预设），保留通用 CRUD + 启停 + 批量操作 + `seed_builtin()` 钩子。

### 7.18 `services/llm_config_service.py` [FROM api/src/services/configuration/llm_config_service.py]

全量搬迁。改造点：
- import 路径 `from src.services.providers.llm import clear_cache as _clear_llm_chat_cache`
- 删除任何 `qa_config` 关联代码

### 7.19 `services/embedding_model_service.py` [FROM api/src/services/configuration/embedding_model_service.py]

全量搬迁；import 路径同步调整为 `src.services.providers.embedding`。

### 7.20 `services/rerank_config_service.py` [FROM api/src/services/configuration/rerank_config_service.py]

全量搬迁；import 路径同步调整。

### 7.21 `services/playground/playground_service.py` [NEW]

```python
class PlaygroundService:
    """调试面板：调 OpenAI 兼容层（同样落 usage）。

    与外部 VK 调用的区别：admin JWT 鉴权后内部注入一把 system VK
    （由 init_data.py 创建，名称 'admin-playground'），保证 usage 可追踪。
    """

    def __init__(self, session, admin_user): ...

    async def chat(self, req: PlaygroundChatRequest) -> PlaygroundResponse:
        """走内部 LLMRunnable，落 usage。"""

    async def embed(self, req: PlaygroundEmbedRequest) -> PlaygroundResponse:
        """走 EmbeddingStrategyFactory，落 usage。"""

    async def rerank(self, req: PlaygroundRerankRequest) -> PlaygroundResponse:
        """走 RerankStrategyFactory，落 usage。"""
```

### 7.22 `services/auth/auth_service.py` [FROM api/src/services/auth/auth_service.py]

全量搬迁，零改造（已包含 register / authenticate / login / logout / token store/revoke / account & nickname generator）。

### 7.23 `services/common/base_service.py` [FROM api/src/services/common/base_service.py]

`SoftDeleteMixin` + `BaseService` 全量搬迁，零改造。

---

## 8. Controllers

> 鉴权层次：
> - `/api/v1/auth/*` — exempt（AUTH_EXEMPT_PATHS）
> - `/v1/*` — endpoint 依赖项 `Depends(require_vk)` 走 VK 鉴权（实现见 `core/vk_auth.py`），AuthMiddleware 对该前缀放行
> - `/admin/*` — AuthMiddleware JWT 鉴权 + endpoint 内部判 `request.state.user.role == "admin"`

### 8.1 `controller/openai/chat_completions_api.py` [NEW]

`router = APIRouter(prefix="/chat", tags=["OpenAI Chat"])`

| Method | Path | Request | Response | Status | 说明 | 搬迁来源 |
|---|---|---|---|---|---|---|
| POST | `/completions` | `ChatCompletionRequest` | `ChatCompletionResponse` 或 SSE 流 (`text/event-stream` 内嵌 `ChatCompletionChunk`) | 200 / 429 / 402 / 401 / 5xx | 主入口；VK 鉴权 → RateLimiter check rpm → ProviderRouter resolve → LLMRunnable invoke/stream → UsageCollector.report → 写回 X-Request-Id | NEW（业务逻辑参考 rag_workbench `controller/chat/document_qa_api.py` 的流式响应骨架） |

### 8.2 `controller/openai/embeddings_api.py` [NEW]

`router = APIRouter(prefix="/embeddings", tags=["OpenAI Embeddings"])`

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| POST | `` | `EmbeddingRequest` | `EmbeddingResponse` | 200 / 429 / 402 / 401 | VK 鉴权 + RateLimiter + EmbeddingStrategyFactory.create().embed() + UsageCollector |

### 8.3 `controller/openai/rerank_api.py` [NEW]

`router = APIRouter(prefix="/rerank", tags=["OpenAI Rerank"])`

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| POST | `` | `RerankRequest` | `RerankResponse` | 200 / 429 / 402 / 401 | VK 鉴权 + RerankStrategyFactory.create().rerank() + UsageCollector |

### 8.4 `controller/openai/models_api.py` [NEW]

`router = APIRouter(prefix="/models", tags=["OpenAI Models"])`

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| GET | `` | - | `ModelListResponse` | 200 | 列出 VK.allowed_models 与启用的 LLMConfig/EmbeddingModel/RerankConfig 交集；含 capability 标志 |
| GET | `/{model_id}` | - | `ModelInfo` | 200 / 404 | 单模型详情；exempt（公开） |

### 8.5 `controller/admin/llm_config_api.py` [FROM api/src/controller/configuration/llm_config_api.py]

`router = APIRouter(prefix="/llm-configs", tags=["Admin LLM"])`

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| GET | `` | Query (page, page_size, provider?) | `PageResponse[LLMConfigRead]` | 200 | 分页查询 |
| GET | `/{id}` | - | `LLMConfigRead` | 200 / 404 | 详情 |
| POST | `` | `LLMConfigCreate` | `LLMConfigRead` | 201 / 400 (uk 冲突) | 创建 |
| PUT | `/{id}` | `LLMConfigUpdate` | `LLMConfigRead` | 200 / 404 | 更新；触发 `clear_cache()` |
| DELETE | `/{id}` | - | `{"success": True}` | 204 / 404 | 软删；触发 `clear_cache()` |
| POST | `/{id}/test` | `LLMConfigTestRequest` | `LLMConfigTestResponse` | 200 | 连通性测试；含 `_sanitize_error` 脱敏 |
| GET | `/providers` | - | `list[str]` | 200 | 已注册 provider 列表（白名单） |

### 8.6 `controller/admin/embedding_config_api.py` [FROM api/src/controller/configuration/embedding_model_api.py]

`router = APIRouter(prefix="/embedding-configs", tags=["Admin Embedding"])`

| Method | Path | Request | Response | 说明 |
|---|---|---|---|---|
| GET | `/local` | Query | `PageResponse[EmbeddingModelRead]` | 本地模型列表 |
| GET | `` | Query (page, page_size, provider?) | `PageResponse[EmbeddingModelRead]` | 分页查询 |
| GET | `/{id}` | - | `EmbeddingModelRead` | 详情 |
| POST | `` | `EmbeddingModelCreate` | `EmbeddingModelRead` | 创建 |
| PUT | `/{id}` | `EmbeddingModelUpdate` | `EmbeddingModelRead` | 更新；触发 `EmbeddingStrategyFactory.clear_cache()` |
| DELETE | `/{id}` | - | `{"success": True}` | 软删 |
| POST | `/{id}/test` | `{input: str}` | `{embedding: list[float], dimensions: int, latency_ms: int}` | 连通性测试 |

### 8.7 `controller/admin/rerank_config_api.py` [FROM api/src/controller/configuration/rerank_config_api.py]

`router = APIRouter(prefix="/rerank-configs", tags=["Admin Rerank"])`

| Method | Path | Request | Response | 说明 |
|---|---|---|---|---|
| GET | `/local` | Query | `PageResponse[RerankConfigRead]` | 本地模型列表 |
| GET | `` | Query | `PageResponse[RerankConfigRead]` | 分页 |
| GET | `/{id}` | - | `RerankConfigRead` | 详情 |
| POST | `` | `RerankConfigCreate` | `RerankConfigRead` | 创建 |
| PUT | `/{id}` | `RerankConfigUpdate` | `RerankConfigRead` | 更新；触发 `RerankStrategyFactory.clear_cache()` |
| DELETE | `/{id}` | - | `{"success": True}` | 软删 |
| POST | `/{id}/test` | `{query: str, documents: list[str]}` | `RerankResponse` | 连通性测试 |

### 8.8 `controller/admin/prompt_template_api.py` [FROM api/src/controller/configuration/prompt_template_manage_api.py]

`router = APIRouter(prefix="/prompt-templates", tags=["Admin Prompt"])`

| Method | Path | Request | Response | 说明 |
|---|---|---|---|---|
| GET | `` | Query (PromptTemplateQuery 字段) | `PromptTemplateListResponse` | 多字段筛选 + 排序 |
| GET | `/{id}` | - | `PromptTemplateInfo` | 详情 |
| POST | `` | `PromptTemplateCreate` | `PromptTemplateInfo` | 创建 |
| PUT | `/{id}` | `PromptTemplateUpdate` | `PromptTemplateInfo` | 更新 |
| DELETE | `/{id}` | - | `{"success": True}` | 软删；`is_system=True` 拒绝 |
| POST | `/batch-delete` | `PromptTemplateBatchDeleteRequest` | `{deleted: int}` | 批量 |
| POST | `/batch-toggle` | `PromptTemplateBatchToggleRequest` | `{updated: int}` | 批量启停 |
| POST | `/{id}/toggle` | `PromptTemplateToggleRequest` | `PromptTemplateInfo` | 单条启停 |

### 8.9 `controller/admin/vk_api.py` [NEW]

`router = APIRouter(prefix="/virtual-keys", tags=["Admin VK"])`

| Method | Path | Request | Response | Status | 说明 |
|---|---|---|---|---|---|
| GET | `` | Query (page, page_size) | `VKListResponse` | 200 | 分页查询，不返回 hashed_key |
| GET | `/{id}` | - | `VKRead` | 200 / 404 | 详情 |
| POST | `` | `VKCreate` | `VKCreateResponse` | 201 | **明文 key 仅本次返回** |
| PUT | `/{id}` | `VKUpdate` | `VKRead` | 200 | 更新限流/白名单 |
| DELETE | `/{id}` | - | `{"success": True}` | 204 | 软删，Redis cache invalidate |
| POST | `/{id}/rotate` | - | `VKRotateResponse` | 200 | 旋转 key |
| POST | `/{id}/toggle` | `{is_enabled: bool}` | `VKRead` | 200 | 启停 |

### 8.10 `controller/admin/usage_api.py` [NEW]

`router = APIRouter(prefix="/usage", tags=["Admin Usage"])`

| Method | Path | Request | Response | 说明 |
|---|---|---|---|---|
| GET | `` | Query (UsageQuery 字段) | `UsageAggregateResponse` | 聚合查询 |
| GET | `/recent` | Query (vk_id, limit) | `list[UsageRecord]` | 最近调用流水 |
| GET | `/dashboard` | Query (start_ts, end_ts) | `{total_requests, total_tokens, top_models, top_vks, error_rate}` | UsageDashboard.vue 首屏 |

### 8.11 `controller/admin/playground_api.py` [NEW]

`router = APIRouter(prefix="/playground", tags=["Admin Playground"])`

| Method | Path | Request | Response | 说明 |
|---|---|---|---|---|
| POST | `/chat` | `PlaygroundChatRequest` | `PlaygroundResponse` 或 SSE | 流式回放支持 |
| POST | `/embed` | `PlaygroundEmbedRequest` | `PlaygroundResponse` | 直返向量 |
| POST | `/rerank` | `PlaygroundRerankRequest` | `PlaygroundResponse` | 直返打分 |

### 8.12 `controller/auth/auth_api.py` [FROM api/src/controller/auth/auth_api.py]

全量搬迁。路由前缀 `/auth`（最终挂在 `/api/v1/auth`），全部 exempt。

| Method | Path | Request | Response | 说明 |
|---|---|---|---|---|
| POST | `/register` | `UserRegister` | `TokenResponse` | 创建用户 + 签 token |
| POST | `/login` | `UserLogin` | `TokenResponse` | 登录 + 签 token |
| POST | `/logout` | Bearer header | `{"success": True}` | 撤销 token |
| PUT | `/profile` | `UserProfileUpdate` | `UserInfo` | 更新自身资料 |

---

## 9. Python SDK

### 9.1 `sdk/python/pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=61.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "lite-llm-studio-sdk"
version = "0.1.0"
description = "Official Python SDK for Lite LLM Studio (OpenAI-compatible)"
readme = "README.md"
requires-python = ">=3.9"
license = { text = "MIT" }
authors = [{ name = "rexlin600" }]

# **关键约束（路线图 §1.4）：不引入 langchain / langgraph**
dependencies = [
    "httpx>=0.24.0,<1.0.0",
    "pydantic>=2.7.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",
    "pytest-asyncio>=0.21.0",
    "respx>=0.21.0",
    "ruff>=0.14.10",
]

[tool.setuptools]
packages = ["lite_llm_studio_sdk"]
```

### 9.2 `sdk/python/lite_llm_studio_sdk/__init__.py`

```python
"""Lite LLM Studio Python SDK."""

from .client import StudioClient, AsyncStudioClient
from .exceptions import (
    StudioError,
    AuthError,
    RateLimitError,
    QuotaExceededError,
    ProviderError,
)
from .types import (
    ChatMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionChunk,
    EmbeddingRequest,
    EmbeddingResponse,
    RerankRequest,
    RerankResponse,
)

__version__ = "0.1.0"
__all__ = [
    "StudioClient",
    "AsyncStudioClient",
    "StudioError",
    "AuthError",
    "RateLimitError",
    "QuotaExceededError",
    "ProviderError",
    "ChatMessage",
    "ChatCompletionRequest",
    "ChatCompletionResponse",
    "ChatCompletionChunk",
    "EmbeddingRequest",
    "EmbeddingResponse",
    "RerankRequest",
    "RerankResponse",
]
```

### 9.3 `sdk/python/lite_llm_studio_sdk/client.py`

```python
"""StudioClient — 统一入口。"""

import os
from contextvars import ContextVar
from typing import Optional

import httpx

from .chat import ChatResource, AsyncChatResource
from .embeddings import EmbeddingsResource, AsyncEmbeddingsResource
from .rerank import RerankResource, AsyncRerankResource

# SDK 出站请求自动透传上下文 request_id（路线图 §5.2）
_request_id_var: ContextVar[Optional[str]] = ContextVar("studio_request_id", default=None)


class StudioClient:
    """同步客户端。"""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout: float = 60.0,
        max_retries: int = 3,
        extra_headers: Optional[dict] = None,
    ):
        """
        Args:
            base_url: Studio 服务地址，例如 'http://localhost:8200'
            api_key: VK 明文（vk_xxx）
            timeout: 单次请求超时秒数
            max_retries: 网络错误重试次数（429 不重试，由调用方决策）
            extra_headers: 额外 header（例如自定义 trace header）
        """
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.extra_headers = extra_headers or {}

        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers=self._build_default_headers(),
        )

        self.chat = ChatResource(self)
        self.embeddings = EmbeddingsResource(self)
        self.rerank = RerankResource(self)

    def _build_default_headers(self) -> dict:
        h = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        h.update(self.extra_headers)
        return h

    def _request_headers(self) -> dict:
        h = dict(self._http.headers)
        req_id = _request_id_var.get()
        if req_id:
            h["X-Request-Id"] = req_id
        return h

    def close(self) -> None:
        self._http.close()

    def __enter__(self): return self
    def __exit__(self, *a): self.close()


class AsyncStudioClient:
    """异步客户端（接口同 StudioClient，方法均为 async）。"""

    def __init__(self, base_url: str, api_key: str, timeout: float = 60.0,
                 max_retries: int = 3, extra_headers: Optional[dict] = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.extra_headers = extra_headers or {}

        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", **self.extra_headers},
        )

        self.chat = AsyncChatResource(self)
        self.embeddings = AsyncEmbeddingsResource(self)
        self.rerank = AsyncRerankResource(self)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self): return self
    async def __aexit__(self, *a): await self.aclose()


def set_request_id(req_id: Optional[str]) -> None:
    """供调用方手动注入 request_id（跨仓追踪用）。"""
    _request_id_var.set(req_id)
```

### 9.4 `sdk/python/lite_llm_studio_sdk/chat.py`

```python
"""Chat completions resource。"""

from typing import AsyncIterator, Iterator, Union

from .streaming import iter_sse_lines, aiter_sse_lines, parse_chunk
from .types import ChatCompletionRequest, ChatCompletionResponse, ChatCompletionChunk
from .exceptions import map_http_error


class _CompletionsBase:
    """完成接口共享代码。"""

    def _build_payload(self, **kwargs) -> dict:
        req = ChatCompletionRequest(**kwargs)
        return req.model_dump(exclude_none=True)


class Completions(_CompletionsBase):
    def __init__(self, client): self._client = client

    def create(
        self,
        *,
        model: str,
        messages: list,
        stream: bool = False,
        **kwargs,
    ) -> Union[ChatCompletionResponse, Iterator[ChatCompletionChunk]]:
        """同步调用；stream=True 返回 chunk 迭代器。"""
        payload = self._build_payload(model=model, messages=messages, stream=stream, **kwargs)
        if stream:
            return self._stream(payload)
        resp = self._client._http.post(
            "/v1/chat/completions",
            json=payload,
            headers=self._client._request_headers(),
        )
        if resp.status_code >= 400:
            raise map_http_error(resp)
        return ChatCompletionResponse.model_validate(resp.json())

    def _stream(self, payload: dict) -> Iterator[ChatCompletionChunk]:
        with self._client._http.stream(
            "POST", "/v1/chat/completions",
            json=payload,
            headers=self._client._request_headers(),
        ) as resp:
            if resp.status_code >= 400:
                raise map_http_error(resp)
            for line in iter_sse_lines(resp):
                chunk = parse_chunk(line)
                if chunk is None:
                    continue
                yield chunk


class AsyncCompletions(_CompletionsBase):
    def __init__(self, client): self._client = client

    async def create(self, *, model, messages, stream=False, **kwargs):
        payload = self._build_payload(model=model, messages=messages, stream=stream, **kwargs)
        if stream:
            return self._astream(payload)
        resp = await self._client._http.post(
            "/v1/chat/completions",
            json=payload,
        )
        if resp.status_code >= 400:
            raise map_http_error(resp)
        return ChatCompletionResponse.model_validate(resp.json())

    async def _astream(self, payload: dict) -> AsyncIterator[ChatCompletionChunk]:
        async with self._client._http.stream("POST", "/v1/chat/completions", json=payload) as resp:
            if resp.status_code >= 400:
                raise map_http_error(resp)
            async for line in aiter_sse_lines(resp):
                chunk = parse_chunk(line)
                if chunk is None:
                    continue
                yield chunk


class ChatResource:
    def __init__(self, client):
        self.completions = Completions(client)


class AsyncChatResource:
    def __init__(self, client):
        self.completions = AsyncCompletions(client)
```

### 9.5 `sdk/python/lite_llm_studio_sdk/embeddings.py`

```python
"""Embeddings resource。"""

from typing import Union

from .types import EmbeddingRequest, EmbeddingResponse
from .exceptions import map_http_error


class EmbeddingsResource:
    def __init__(self, client): self._client = client

    def create(self, *, model: str, input: Union[str, list], **kwargs) -> EmbeddingResponse:
        payload = EmbeddingRequest(model=model, input=input, **kwargs).model_dump(exclude_none=True)
        resp = self._client._http.post(
            "/v1/embeddings", json=payload,
            headers=self._client._request_headers(),
        )
        if resp.status_code >= 400:
            raise map_http_error(resp)
        return EmbeddingResponse.model_validate(resp.json())


class AsyncEmbeddingsResource:
    def __init__(self, client): self._client = client

    async def create(self, *, model, input, **kwargs) -> EmbeddingResponse:
        payload = EmbeddingRequest(model=model, input=input, **kwargs).model_dump(exclude_none=True)
        resp = await self._client._http.post("/v1/embeddings", json=payload)
        if resp.status_code >= 400:
            raise map_http_error(resp)
        return EmbeddingResponse.model_validate(resp.json())
```

### 9.6 `sdk/python/lite_llm_studio_sdk/rerank.py`

```python
"""Rerank resource。"""

from .types import RerankRequest, RerankResponse
from .exceptions import map_http_error


class RerankResource:
    def __init__(self, client): self._client = client

    def create(self, *, model, query, documents, top_n=None, return_documents=True) -> RerankResponse:
        payload = RerankRequest(
            model=model, query=query, documents=documents,
            top_n=top_n, return_documents=return_documents,
        ).model_dump(exclude_none=True)
        resp = self._client._http.post(
            "/v1/rerank", json=payload,
            headers=self._client._request_headers(),
        )
        if resp.status_code >= 400:
            raise map_http_error(resp)
        return RerankResponse.model_validate(resp.json())


class AsyncRerankResource:
    def __init__(self, client): self._client = client

    async def create(self, *, model, query, documents, top_n=None, return_documents=True) -> RerankResponse:
        payload = RerankRequest(
            model=model, query=query, documents=documents,
            top_n=top_n, return_documents=return_documents,
        ).model_dump(exclude_none=True)
        resp = await self._client._http.post("/v1/rerank", json=payload)
        if resp.status_code >= 400:
            raise map_http_error(resp)
        return RerankResponse.model_validate(resp.json())
```

### 9.7 `sdk/python/lite_llm_studio_sdk/streaming.py`

```python
"""SSE 解析（自实现，避免引入 sseclient 等额外依赖）。"""

import json
from typing import AsyncIterator, Iterator, Optional

from .types import ChatCompletionChunk


def iter_sse_lines(resp) -> Iterator[str]:
    """同步 SSE 行迭代；剥离 `data: ` 前缀，遇 `[DONE]` 停止。"""
    for raw in resp.iter_lines():
        line = raw if isinstance(raw, str) else raw.decode("utf-8")
        if not line:
            continue
        if line.startswith(":"):
            continue
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        yield data


async def aiter_sse_lines(resp) -> AsyncIterator[str]:
    """异步版本。"""
    async for raw in resp.aiter_lines():
        if not raw:
            continue
        if raw.startswith(":"):
            continue
        if not raw.startswith("data:"):
            continue
        data = raw[5:].strip()
        if data == "[DONE]":
            return
        yield data


def parse_chunk(data: str) -> Optional[ChatCompletionChunk]:
    """JSON → ChatCompletionChunk；解析失败返回 None。"""
    try:
        payload = json.loads(data)
        return ChatCompletionChunk.model_validate(payload)
    except (json.JSONDecodeError, ValueError):
        return None
```

### 9.8 `sdk/python/lite_llm_studio_sdk/types.py`

镜像 `api/src/schemas/openai/{chat,embeddings,rerank}.py` 的核心 schema（SDK 不依赖后端代码，类型独立维护）：

- `ChatMessage`、`ToolCall`、`ToolCallFunction`、`ToolDefinition`
- `ChatCompletionRequest`、`Choice`、`Usage`、`ChatCompletionResponse`
- `ChatCompletionStreamDelta`、`ChatCompletionChunk`
- `EmbeddingRequest`、`EmbeddingItem`、`EmbeddingUsage`、`EmbeddingResponse`
- `RerankRequest`、`RerankResultItem`、`RerankResponse`

字段同 §6.1-6.3。所有类继承 `pydantic.BaseModel`，启用 `model_config = ConfigDict(extra="allow")` 以容忍后端新增字段。

### 9.9 `sdk/python/lite_llm_studio_sdk/exceptions.py`

```python
"""SDK 异常。"""


class StudioError(Exception):
    """所有 SDK 异常的基类。"""
    def __init__(self, message: str, status_code: int = 0, body: dict = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body or {}


class AuthError(StudioError):
    """401。"""


class RateLimitError(StudioError):
    """429（rpm/tpm 超限）。"""


class QuotaExceededError(StudioError):
    """402（月度配额耗尽）。"""


class ProviderError(StudioError):
    """5xx（上游 provider 失败）。"""


def map_http_error(resp) -> StudioError:
    body = {}
    try:
        body = resp.json()
    except Exception:
        body = {"raw": resp.text}
    message = (body.get("error") or {}).get("message") or body.get("detail") or resp.text
    sc = resp.status_code
    if sc == 401:
        return AuthError(message, sc, body)
    if sc == 429:
        return RateLimitError(message, sc, body)
    if sc == 402:
        return QuotaExceededError(message, sc, body)
    if sc >= 500:
        return ProviderError(message, sc, body)
    return StudioError(message, sc, body)
```

### 9.10 `sdk/python/README.md`

````markdown
# lite-llm-studio-sdk

Official Python SDK for `lite_llm_studio` (OpenAI-compatible gateway).

## Install

```bash
pip install lite-llm-studio-sdk
```

依赖：`httpx`、`pydantic`。**不依赖** langchain / openai SDK。

## Demo

```python
from lite_llm_studio_sdk import StudioClient, RateLimitError, QuotaExceededError

client = StudioClient(
    base_url="http://localhost:8200",
    api_key="vk_xxxxxxxxxxxxxxxx",   # 从 admin UI 创建后明文保存
)

# 1. Chat completion（非流式）
resp = client.chat.completions.create(
    model="qwen-max",
    messages=[
        {"role": "system", "content": "你是一个专业的技术助手"},
        {"role": "user", "content": "解释下 RRF 算法"},
    ],
    temperature=0.7,
    max_tokens=2048,
)
print(resp.choices[0].message["content"])
print(f"tokens: prompt={resp.usage.prompt_tokens} completion={resp.usage.completion_tokens}")

# 2. Chat completion（流式）
stream = client.chat.completions.create(
    model="qwen-max",
    messages=[{"role": "user", "content": "用一句话介绍北京"}],
    stream=True,
)
for chunk in stream:
    delta = chunk.choices[0].delta
    if delta.content:
        print(delta.content, end="", flush=True)
print()

# 3. Embeddings
emb = client.embeddings.create(
    model="bge-m3",
    input=["第一段文本", "第二段文本"],
    dimensions=1024,
)
print(f"dim={len(emb.data[0].embedding)}")

# 4. Rerank
rk = client.rerank.create(
    model="bge-rerank-v2-m3",
    query="什么是 RAG",
    documents=[
        "RAG 是 Retrieval-Augmented Generation 的缩写",
        "今天天气真好",
        "向量数据库用于存储 embedding",
    ],
    top_n=2,
)
for r in rk.results:
    print(r.index, r.relevance_score)

# 5. 错误处理
try:
    client.chat.completions.create(model="qwen-max", messages=[{"role": "user", "content": "hi"}])
except RateLimitError as e:
    print("被限流：", e.body)
except QuotaExceededError as e:
    print("月度配额耗尽：", e.body)

client.close()
```

## 异步用法

```python
import asyncio
from lite_llm_studio_sdk import AsyncStudioClient

async def main():
    async with AsyncStudioClient(base_url="http://localhost:8200", api_key="vk_xxx") as client:
        resp = await client.chat.completions.create(
            model="qwen-max",
            messages=[{"role": "user", "content": "hi"}],
        )
        print(resp.choices[0].message["content"])

asyncio.run(main())
```

## 跨仓 request_id 透传

```python
from lite_llm_studio_sdk import StudioClient, set_request_id

set_request_id("abc12345")   # rag/data_hub 入站 X-Request-Id 复用到 SDK 出站
client.chat.completions.create(...)
```
````

---

## 10. Frontend pages

### 10.1 搬迁页面

| 文件 | 源 | 职责 | 主要后端 API | 改造点 |
|---|---|---|---|---|
| `pages/auth/Login.vue` | `web/src/pages/auth/Login.vue` | 邮箱密码登录；redirect query 跳回 | `POST /api/v1/auth/login` | 仅去除业务相关 redirect 默认值（改为 `/admin/llm`） |
| `pages/auth/Register.vue` | `web/src/pages/auth/Register.vue` | 注册首位 admin / 后续用户 | `POST /api/v1/auth/register` | 同上 |
| `pages/admin/LLMConfigs.vue` | `web/src/pages/configuration/LLMConfig.vue` | LLM 配置 CRUD + 连通性测试 + 参数编辑 (CodeMirror JSON) | `/admin/llm-configs/*` | 删除业务侧 RAG 相关下拉绑定；保留 provider/model/runtime_params 编辑器 |
| `pages/admin/EmbeddingConfigs.vue` | `web/src/pages/configuration/EmbeddingModels.vue` | Embedding CRUD | `/admin/embedding-configs/*` | 同上 |
| `pages/admin/RerankConfigs.vue` | `web/src/pages/configuration/RerankModels.vue` | Rerank CRUD | `/admin/rerank-configs/*` | 同上 |
| `pages/admin/PromptTemplates.vue` | `web/src/pages/configuration/PromptTemplateManage.vue` | Prompt 模板 CRUD + 批量启停 + 变量编辑 | `/admin/prompt-templates/*` | 删除业务模板 (RAG 查询/重写) 默认值；纯通用模板管理 |

### 10.2 新增页面

| 文件 | 职责 | 主要后端 API |
|---|---|---|
| `pages/admin/VirtualKeys.vue` | VK 列表（key_prefix 脱敏展示）+ 创建（弹窗显示明文 key 一次性复制）+ 旋转 + 启停 + 编辑限流/白名单 | `/admin/virtual-keys/*` |
| `pages/admin/UsageDashboard.vue` | ECharts 折线/饼图：按时间/VK/model 维度切换；overview 卡片（请求数 / 总 tokens / 错误率 / P99 延迟）；最近调用流水表 | `/admin/usage` + `/admin/usage/dashboard` + `/admin/usage/recent` |
| `pages/admin/Playground.vue` | 3 tab：Chat（含 SSE 流式渲染）/ Embed（向量预览 + dim 选择）/ Rerank（query + documents 表格 + relevance_score 排序）；右侧 runtime_params 面板（CodeMirror JSON） | `/admin/playground/{chat,embed,rerank}` |

### 10.3 公共

- `components/layouts/MainLayout.vue`：左侧菜单 7 项（LLM / Embedding / Rerank / Prompt / VK / Usage / Playground）+ 顶部用户信息
- `components/ui/`：Toast / Dialog / JsonEditor (CodeMirror 6) / ParameterForm / CopyButton / StatusBadge
- `composables/useSSE.ts`：封装 `eventsource-parser` 处理 Playground/Chat 流式

---

## 11. 迁移映射表

### 11.1 Models

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/models/user.py` | `api/src/models/user.py` | 零改造 |
| `api/src/models/llm_config.py` | `api/src/models/llm_config.py` | 零改造 |
| `api/src/models/embedding_model.py` | `api/src/models/embedding_model.py` | 零改造 |
| `api/src/models/rerank_config.py` | `api/src/models/rerank_config.py` | 零改造 |
| `api/src/models/prompt_template.py` | `api/src/models/prompt_template.py` | 注释通用化（去 RAG 业务编号） |
| —（新增）| `api/src/models/virtual_key.py` | §5.2 完整定义 |
| —（新增）| `api/src/models/usage_record.py` | §5.3 完整定义 |
| `api/src/models/{chat_session,message,message_retrieval_detail,collection_metadata,chunking_strategy,document_loader,vector_database,qa_config_defaults,eval_*}.py` | — | **不迁移**（归属 rag / data_hub） |

### 11.2 Schemas

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/schemas/auth/{req/auth_req,resp/auth_resp}.py` | `api/src/schemas/auth.py` | 合并成单文件 |
| `api/src/schemas/configuration/req/llm_config_req.py` | `api/src/schemas/admin/llm_config.py` | 加入 Read schema |
| `api/src/schemas/configuration/resp/llm_config_resp.py` | 同上 | 合并 |
| `api/src/schemas/configuration/req|resp/prompt_template_*.py` | `api/src/schemas/admin/prompt_template.py` | 合并；删业务字段说明 |
| `api/src/schemas/resource/req/embedding_model_req.py` | `api/src/schemas/admin/embedding.py` | 合并 |
| `api/src/schemas/resource/req/rerank_config_req.py` | `api/src/schemas/admin/rerank.py` | 合并 |
| —（新增）| `api/src/schemas/openai/{chat,embeddings,rerank,models}.py` | §6.1-6.4 |
| —（新增）| `api/src/schemas/admin/{vk,usage,playground}.py` | §6.7-6.9 |
| —（新增）| `api/src/schemas/common/{pagination,error}.py` | §6.11 |

### 11.3 Services

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/services/pipeline/engine/llm/factory.py` | `api/src/services/providers/llm/factory/factory.py` | 零改造（保留 `_cache` 模式） |
| `api/src/services/pipeline/engine/llm/chat_model.py` | `api/src/services/providers/llm/strategies/openai_compatible.py` | 零改造 |
| `api/src/services/pipeline/engine/llm/runnable.py` | `api/src/services/providers/llm/runnable.py` | 零改造 |
| `api/src/services/pipeline/engine/llm/types.py` | `api/src/services/providers/llm/types.py` | 零改造 |
| `api/src/services/pipeline/engine/embedding/{base,factory}.py` | `api/src/services/providers/embedding/factory/{base,factory}.py` | 零改造 |
| `api/src/services/pipeline/engine/embedding/strategies/*` | `api/src/services/providers/embedding/strategies/*` | 零改造 |
| `api/src/services/pipeline/engine/rerank/{base,factory}.py` | `api/src/services/providers/rerank/factory/{base,factory}.py` | 零改造 |
| `api/src/services/pipeline/engine/rerank/strategies/*` | `api/src/services/providers/rerank/strategies/*` | 零改造 |
| `api/src/services/configuration/llm_config_service.py` | `api/src/services/llm_config_service.py` | 删除 qa_config 关联；import 路径修正 |
| `api/src/services/configuration/embedding_model_service.py` | `api/src/services/embedding_model_service.py` | 删除 qa_config 关联 |
| `api/src/services/configuration/rerank_config_service.py` | `api/src/services/rerank_config_service.py` | 删除 qa_config 关联 |
| `api/src/services/configuration/prompt_template_manage_service.py` | `api/src/services/prompt/prompt_template_service.py` | 类名改 `PromptTemplateService`；保留通用方法 |
| `api/src/services/auth/auth_service.py` | `api/src/services/auth/auth_service.py` | 零改造 |
| `api/src/services/common/base_service.py` | `api/src/services/common/base_service.py` | 零改造 |
| —（新增）| `api/src/services/routing/{provider_router,health_probe,rate_limiter}.py` | §7.10-7.12 |
| —（新增）| `api/src/services/vk/{vk_service,quota_service}.py` | §7.13-7.14 |
| —（新增）| `api/src/services/usage/{usage_collector,usage_query_service}.py` | §7.15-7.16 |
| —（新增）| `api/src/services/playground/playground_service.py` | §7.21 |
| `api/src/services/configuration/{qa_config_defaults,qa_config_resolver,document_loaders,chunk_strategy,vector_database}_service.py` | — | **不迁移** |

### 11.4 Controllers

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/src/controller/auth/auth_api.py` | `api/src/controller/auth/auth_api.py` | 零改造 |
| `api/src/controller/configuration/llm_config_api.py` | `api/src/controller/admin/llm_config_api.py` | router prefix 改 `/llm-configs`；外部 prefix 改 `/admin` |
| `api/src/controller/configuration/embedding_model_api.py` | `api/src/controller/admin/embedding_config_api.py` | 同上 |
| `api/src/controller/configuration/rerank_config_api.py` | `api/src/controller/admin/rerank_config_api.py` | 同上 |
| `api/src/controller/configuration/prompt_template_manage_api.py` | `api/src/controller/admin/prompt_template_api.py` | 同上 |
| —（新增）| `api/src/controller/openai/{chat_completions,embeddings,rerank,models}_api.py` | §8.1-8.4 |
| —（新增）| `api/src/controller/admin/{vk,usage,playground}_api.py` | §8.9-8.11 |
| `api/src/controller/{chat,evaluation,pipeline,resource}/*` | — | **不迁移** |
| `api/src/controller/configuration/{chunk_strategy,document_loaders,qa_config_defaults,rag_graph,vector_database}_api.py` | — | **不迁移** |

### 11.5 Frontend

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `web/src/services/axios.ts` | `web/src/services/axios.ts` | `API_BASE_URL` 默认改 `:8200` |
| `web/src/pages/auth/{Login,Register}.vue` | `web/src/pages/auth/{Login,Register}.vue` | 默认 redirect 改 `/admin/llm` |
| `web/src/pages/configuration/LLMConfig.vue` | `web/src/pages/admin/LLMConfigs.vue` | API 路径前缀改 `/admin/llm-configs` |
| `web/src/pages/configuration/EmbeddingModels.vue` | `web/src/pages/admin/EmbeddingConfigs.vue` | API 路径改 `/admin/embedding-configs` |
| `web/src/pages/configuration/RerankModels.vue` | `web/src/pages/admin/RerankConfigs.vue` | API 路径改 `/admin/rerank-configs` |
| `web/src/pages/configuration/PromptTemplateManage.vue` | `web/src/pages/admin/PromptTemplates.vue` | API 路径改 `/admin/prompt-templates` |
| `web/src/components/layouts/MainLayout.vue` | `web/src/components/layouts/MainLayout.vue` | 重写菜单（仅 7 项） |
| `web/src/components/ui/{Toast,Dialog,JsonEditor,ParameterForm}.vue` | 同名搬迁 | 零改造 |
| —（新增）| `web/src/pages/admin/{VirtualKeys,UsageDashboard,Playground}.vue` | §10.2 |
| `web/src/pages/{chat,pipeline,resource,evaluation}/*` | — | **不迁移** |
| `web/src/pages/configuration/{ChunkingStrategies,Loaders,VectorDatabases,QAConfigDefaults}.vue` | — | **不迁移** |

### 11.6 Config / Docs / Misc

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/.env.example` | `api/.env.example` | 见 §4.4，删除业务字段，新增 USAGE_/PROVIDER_HEALTH_/BOOTSTRAP_ |
| `api/src/core/{config,database,logging,security,auth_middleware,cache,runtime_paths}.py` | 同路径 | 改造点见 §4.10-4.16 |
| `api/pyproject.toml` | 同路径 | 见 §4.2，剥离 doc-loaders/vector-db/ocr 等业务依赖 |
| `web/{package.json,vite.config.ts}` | 同路径 | 见 §4.18-4.19，剥离业务依赖、新增 echarts |
| —（新增）| `Dockerfile`、`docker-compose.yml`、`deploy/docker/postgres-init.sh` | §4.6-4.8 |
| —（新增）| `sdk/python/*` | §9 |

### 11.7 Tests

| rag_workbench 源 | 目标 | 改造点 |
|---|---|---|
| `api/tests/test_llm_*.py`（factory 相关） | `api/tests/unit/test_factory_cache.py` | 路径调整 |
| `api/tests/test_auth_*.py` | `api/tests/integration/test_auth_flow.py` | 路径调整 |
| —（新增）| `api/tests/unit/test_vk_service.py`、`test_rate_limiter.py`、`test_provider_router.py`、`test_usage_collector.py`、`test_sensitive_sanitize.py` | §12 |
| —（新增）| `api/tests/integration/test_admin_*.py`、`test_playground.py` | §12 |
| —（新增）| `api/tests/contract/test_openai_*_contract.py` | §12 |
| —（新增）| `sdk/python/tests/test_{client,streaming,demo}.py` | §12 |

---

## 12. 测试要求

### 12.1 关键 fixture（`api/tests/conftest.py`）

```python
import pytest
import pytest_asyncio
from fakeredis.aioredis import FakeRedis

@pytest.fixture(autouse=True)
def _set_test_env(monkeypatch):
    """所有测试统一注入：JWT_SECRET_KEY、AUTH_EXEMPT、Redis、DB(SQLite memory or test PG)。"""
    monkeypatch.setenv("TESTING", "true")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret")
    monkeypatch.setenv("AUTH_EXEMPT_PATHS", "/health,/docs,/openapi.json,/api/v1/auth/register,/api/v1/auth/login,/v1/models")
    monkeypatch.setenv("ROLE_USER_API_WHITELIST", "/api/v1/auth/logout,/api/v1/auth/profile")
    # PG test db（CI 起一个 docker pg）
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_NAME", "llm_studio_test")

@pytest_asyncio.fixture
async def fake_redis(monkeypatch):
    """替换 get_redis 为 FakeRedis；VK / 限流 / token 全部使用内存 Redis。"""
    fr = FakeRedis(decode_responses=True)
    monkeypatch.setattr("src.core.cache.get_redis", lambda: fr)
    yield fr
    await fr.aclose()

@pytest_asyncio.fixture
async def db_session():
    """async 测试 session；事务级回滚保证测试隔离。"""
    from src.core.database import AsyncSessionLocal, init_db
    await init_db()
    async with AsyncSessionLocal() as session:
        yield session
        await session.rollback()

@pytest_asyncio.fixture
async def admin_token(db_session):
    """种入一个 admin 用户并返回 JWT。"""
    from src.services.auth.auth_service import AuthService
    svc = AuthService(db_session)
    user = await svc.register(email="admin@test.local", password="adminpwd")
    user.role = "admin"; await db_session.flush()
    return await svc.login(user)

@pytest_asyncio.fixture
async def vk_factory(db_session):
    """工厂函数：vk = await vk_factory(name='test', rpm=10)。"""
    from src.services.vk.vk_service import VKService
    svc = VKService(db_session)
    async def _make(**kwargs):
        defaults = {"name": "test", "owner": "test", "rpm": 60, "tpm": 60000, "allowed_models": []}
        defaults.update(kwargs)
        return await svc.create_vk(VKCreate(**defaults))
    return _make
```

### 12.2 必须覆盖的场景

| 场景 | 测试文件 | 关键断言 |
|---|---|---|
| **OpenAI Chat contract** | `contract/test_openai_chat_contract.py` | 用官方 `openai.OpenAI(base_url=..., api_key=vk)` SDK 调本地服务；返回结构完全合规（id 前缀 chatcmpl-、object、choices、usage 全字段） |
| **OpenAI Embeddings contract** | `contract/test_openai_embeddings_contract.py` | `client.embeddings.create(...)` 返回 `data: [EmbeddingItem]`；list input 与 single str input 均成功；dimensions 参数生效 |
| **OpenAI Rerank contract** | `contract/test_openai_rerank_contract.py` | Cohere SDK 形态：results 按 relevance_score 倒序；top_n 生效；return_documents=False 时 document 字段省略 |
| **流式 chunk 解析** | `contract/test_openai_chat_contract.py::test_stream` | SSE 每条 `data:` JSON 解析为 ChatCompletionChunk；末尾收到 `data: [DONE]` 后正常结束；reasoning_content 不丢失 |
| **VK 限流 429** | `unit/test_rate_limiter.py` | rpm=2，连发 3 次第三次 429；窗口过期后恢复 |
| **VK 配额 402** | `unit/test_rate_limiter.py::test_monthly_quota` | monthly_quota=100，累计消费到 101 时 commit_usage 返 False，controller 返 402 |
| **Provider 灾备** | `unit/test_provider_router.py` | 主 provider mock 抛连接错误 → mark_failure 累计 3 次 → resolve 返回 failover；恢复成功 2 次后回退 |
| **Playground 全 tab** | `integration/test_playground.py` | chat / embed / rerank 三 endpoint 用 admin JWT 全部 200，且 usage_record 落库 |
| **Admin LLM CRUD** | `integration/test_admin_llm_crud.py` | create / get / update / soft delete 闭环；soft delete 后 list 不返回；update 后 factory cache miss 重建 |
| **Admin VK CRUD** | `integration/test_admin_vk_crud.py` | create 返回明文 key 仅一次；rotate 后旧 key 401 新 key 200 |
| **Prompt template CRUD** | `integration/test_prompt_template_crud.py` | 含 `is_system=True` 不可删；batch toggle 影响行数正确 |
| **Auth flow** | `integration/test_auth_flow.py` | register → login → 带 token 调 admin → refresh header 出现 → logout → 旧 token 401 |
| **Factory cache** | `unit/test_factory_cache.py` | 同一 LLMConfig 两次 `_get_or_build_chat_model` 返同实例；env var 旋转后 cache key 变化触发 rebuild |
| **Sensitive sanitize** | `unit/test_sensitive_sanitize.py` | `Bearer sk-xxx`、`api_key=eyJ...`、`Incorrect API key provided: sk-...` 全部脱敏为 `[REDACTED]` |
| **Usage collector** | `unit/test_usage_collector.py` | `report()` 不阻塞；worker 满批/达时限 flush；shutdown 时 buffer 清空 |
| **SDK demo** | `sdk/python/tests/test_demo.py` | `respx.mock` 拦截 4 类请求，验证 `client.chat.completions.create(stream=False/True)` / `embeddings.create` / `rerank.create` 全部成功 |
| **SDK streaming** | `sdk/python/tests/test_streaming.py` | `iter_sse_lines` 正确剥离 `data:` 前缀、忽略 `:` 注释行、`[DONE]` 终止；`parse_chunk` JSON 错误返 None |

### 12.3 测试目录结构

```
api/tests/
├── conftest.py
├── unit/
│   ├── test_vk_service.py
│   ├── test_rate_limiter.py
│   ├── test_provider_router.py
│   ├── test_usage_collector.py
│   ├── test_factory_cache.py
│   └── test_sensitive_sanitize.py
├── integration/
│   ├── test_admin_llm_crud.py
│   ├── test_admin_vk_crud.py
│   ├── test_prompt_template_crud.py
│   ├── test_playground.py
│   └── test_auth_flow.py
└── contract/
    ├── fixtures_openai_sdk.py
    ├── test_openai_chat_contract.py
    ├── test_openai_embeddings_contract.py
    └── test_openai_rerank_contract.py

sdk/python/tests/
├── test_client.py
├── test_streaming.py
└── test_demo.py
```

### 12.4 运行命令

```bash
# 后端全量
cd api
uv sync --extra dev
uv run python -m pytest -q

# 仅 contract test（依赖运行中的 lite_llm_studio 实例 + 至少 1 把 VK + 1 个可用 model）
LLS_BASE_URL=http://localhost:8200 LLS_VK=vk_xxx uv run python -m pytest -q tests/contract

# SDK
cd sdk/python
uv pip install -e ".[dev]"
uv run python -m pytest -q
```

---

## 13. 本地启动 & 验收 checklist

### 13.1 端到端启动

```bash
# 0) clone
git clone git@github.com:rexlin600/lite_llm_studio.git
cd lite_llm_studio

# 1) 后端依赖
cd api
uv sync --extra dev

# 2) 配置 env
cp .env.example .env
# 编辑 .env：
#   - JWT_SECRET_KEY: 用 `openssl rand -hex 32` 生成
#   - DB_PASSWORD / REDIS_PASSWORD: 本地可空
#   - BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_PASSWORD: 首启动 admin 账号
#   - OPENAI_API_KEY 等：按需填入

# 3) 起 PG + Redis
cd ..
docker-compose up -d postgres redis

# 4) 等 PG ready 后启动 api
cd api
uv run uvicorn src.main:app --host 0.0.0.0 --port 8200 --reload

# 5) 起前端
cd ../web
npm install
npm run dev
# 浏览器访问 http://localhost:9998，用 BOOTSTRAP_ADMIN_* 登录

# 6) 创建首把 VK（通过 admin UI 或 curl）
curl -X POST http://localhost:8200/admin/virtual-keys \
  -H "Authorization: Bearer <ADMIN_JWT>" \
  -H "Content-Type: application/json" \
  -d '{"name": "smoke-test", "owner": "tester", "rpm": 60, "tpm": 60000}'
# 响应中的 "key": "vk_xxx..." 保存到 $VK

# 7) 创建一条 LLMConfig（通过 admin UI 或 SQL 种入）
#    必填：provider=openai / model_name=gpt-4o-mini / api_key_env=OPENAI_API_KEY / base_url=https://api.openai.com/v1

# 8) curl 三个 OpenAI 兼容 endpoint
curl -X POST http://localhost:8200/v1/chat/completions \
  -H "Authorization: Bearer $VK" -H "Content-Type: application/json" \
  -d '{"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "ping"}]}'

curl -X POST http://localhost:8200/v1/embeddings \
  -H "Authorization: Bearer $VK" -H "Content-Type: application/json" \
  -d '{"model": "bge-m3", "input": ["hello"]}'

curl -X POST http://localhost:8200/v1/rerank \
  -H "Authorization: Bearer $VK" -H "Content-Type: application/json" \
  -d '{"model": "bge-rerank-v2-m3", "query": "rag", "documents": ["RAG 是...", "今天天气"]}'

# 9) 跑全量测试
cd api
uv run python -m pytest -q
```

### 13.2 Phase A 验收 checklist

- [ ] **代码完整性**
  - [ ] 目录树与 §3 完全一致
  - [ ] §4 所有基线文件就位
  - [ ] §5 全部模型 SQLModel 可创表
  - [ ] §6 全部 schema Pydantic v2 校验通过
  - [ ] §7 service 方法签名稳定，可被 controller 调用
  - [ ] §8 全部 endpoint 注册成功（`/docs` 可见）
  - [ ] §9 SDK pip 可装、可用、不引入 langchain
  - [ ] §10 前端 7 个页面均可访问

- [ ] **数据库**
  - [ ] `docker-compose up postgres` 起 `llm_studio_db` + `llm_studio` user
  - [ ] `init_db()` 创出全部表
  - [ ] `bootstrap_initial_data()` 幂等：重启不重复创建 admin

- [ ] **鉴权**
  - [ ] admin JWT 调 `/admin/*` 通；user role 调 `/admin/*` 403
  - [ ] VK 调 `/v1/*` 通；无 VK 401；启停 VK 后 401
  - [ ] `/v1/models` 公开可访问，无需 VK
  - [ ] token 过期自动刷新（`X-Access-Token` 响应头）

- [ ] **限流灾备**
  - [ ] VK rpm=2 压测：第 3 次 429
  - [ ] VK monthly_quota 耗尽：返 402
  - [ ] 主 provider 故障注入（停掉 OPENAI_API_KEY 或改 base_url）→ 自动切 failover，日志 `[路由] 切换备用 provider`
  - [ ] 故障恢复后 health_probe 连续 2 次成功 → 回主

- [ ] **OpenAI 兼容**
  - [ ] 用官方 `openai` Python SDK 配 `base_url=http://localhost:8200/v1` + `api_key=vk_xxx` 调通
  - [ ] 流式 stream=True，逐 chunk 解析正常
  - [ ] reasoning_content（DeepSeek-R1 等）字段透传到 message.reasoning_content

- [ ] **Usage**
  - [ ] 每次 `/v1/*` 调用落 1 条 usage_record（异步 worker，最多延迟 USAGE_FLUSH_INTERVAL_SECONDS）
  - [ ] `GET /admin/usage` 按 VK / model / day 聚合正确
  - [ ] UsageDashboard 首屏图表加载

- [ ] **Playground**
  - [ ] Chat tab：流式打字效果正确；reasoning_content 单独色块展示
  - [ ] Embed tab：返回向量维度与 EmbeddingModel.dimensions 一致
  - [ ] Rerank tab：results 按 relevance_score 倒序

- [ ] **SDK**
  - [ ] `pip install -e sdk/python` 成功，依赖仅 httpx + pydantic
  - [ ] `sdk/python/README.md` demo 全程跑通
  - [ ] `set_request_id("abc")` 后服务端日志显示同一 request_id

- [ ] **质量**
  - [ ] `uv run python -m pytest -q` 全绿
  - [ ] `uv run ruff check api/src/` 无 warning
  - [ ] `npm run build` 在 `web/` 成功
  - [ ] 100 RPS 烟测（VK 限流放开）：P99 < 300ms，错误率 < 1%

- [ ] **可观测性**
  - [ ] 一次完整 chat 请求在 api 日志中可按 `request_id` grep 到全链路（middleware 入站 / VK 鉴权 / 限流 / provider 路由 / strategy 调用 / usage 上报）
  - [ ] HSET 写入全部为单字段形式（grep 代码确认无 `mapping=` 参数）

- [ ] **交付**
  - [ ] 打 `v0.1.0-phase-a` tag
  - [ ] 发布 SDK 到内网 PyPI（或 GitHub Release artifact）
  - [ ] 在路线图 §7 Phase A checkbox 全部勾选

