"""Scalar 与 OpenAPI 文档装配。"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from scalar_fastapi import AgentScalarConfig, get_scalar_api_reference

DOCS_URL = "/docs"
OPENAPI_URL = "/openapi.json"

OPENAPI_TAGS = [
    {"name": "health", "description": "进程探活"},
    {"name": "Auth", "description": "注册、登录、退出与当前用户"},
    {"name": "LLM配置管理", "description": "AI 配置：共享 LLM 目录（cfg_llm_config）"},
    {"name": "Embedding配置管理", "description": "AI 配置：共享 Embedding 目录（cfg_embedding_config）"},
    {"name": "向量数据库配置管理", "description": "AI 配置：共享向量库连接目录（cfg_vector_database）"},
    {"name": "Rerank配置管理", "description": "AI 配置：共享重排模型目录（cfg_rerank_config）"},
    {"name": "提示词模板管理", "description": "AI 配置：共享 prompt 模板（cfg_prompt_template）"},
    {"name": "文档加载器管理", "description": "文档加载器目录"},
    {"name": "分块策略管理", "description": "切块策略目录"},
    {"name": "文档加载", "description": "文档加载管道"},
    {"name": "文档切块", "description": "文档切块管道"},
    {"name": "文档嵌入", "description": "文档嵌入管道"},
    {"name": "向量存储", "description": "写入向量库"},
    {"name": "集合文档加工", "description": "集合级加工入口"},
    {"name": "加载文档管理", "description": "已加载文档资源"},
    {"name": "切块文档管理", "description": "已切块文档资源"},
    {"name": "嵌入文档管理", "description": "已嵌入文档资源"},
    {"name": "集合资源管理", "description": "集合元数据与资源浏览"},
    {"name": "向量数据管理", "description": "向量条目浏览与维护"},
    {"name": "Chat", "description": "会话与消息"},
    {"name": "知识问答", "description": "基于知识库的问答"},
    {"name": "相似度检索", "description": "向量相似度检索"},
    {"name": "Memory", "description": "用户记忆画像"},
    {"name": "Chat配置", "description": "问答配置：Chat 工作台默认预设"},
    {"name": "WebSearch配置管理", "description": "问答配置：联网搜索供应商目录"},
    {"name": "RAG 流程编排", "description": "LangGraph 流程查看"},
    {"name": "评估配置", "description": "评测默认模型与集合"},
    {"name": "评测集管理", "description": "评测集与题目"},
    {"name": "评估运行", "description": "评测任务与结果"},
]

OPENAPI_DESCRIPTION = """
文档加工与知识问答工作台的 HTTP API。

业务接口统一挂在 `/api/v1` 下。本页由 Scalar 渲染，不提供 Swagger UI / ReDoc。

### 鉴权

除探活、文档与登录注册外，请求需带：

```
Authorization: Bearer <token>
```

登录成功后的 JWT `iss` 为 `rag_workbench`。过期前服务可能通过响应头 `X-Access-Token` 下发续期 token。

### 约定

- 业务表按域前缀：`cfg_` 共享配置、`studio_` 文档加工、`rag_` 问答、`eval_` 评测
- 配置目录软删除（`deleted_flag`），列表默认不返回已删记录
- 追踪 ID：请求可传 `X-Request-ID`，响应原样回写

### 文档入口

| 入口 | Scalar 文档 | OpenAPI schema |
|---|---|---|
| 本服务 | `/docs` | `/openapi.json` |
""".strip()


def _scalar_html(request: Request) -> HTMLResponse:
    return get_scalar_api_reference(
        openapi_url=OPENAPI_URL,
        title=request.app.title,
        agent=AgentScalarConfig(disabled=True),
    )


def build_docs_router() -> APIRouter:
    router = APIRouter()

    @router.get(DOCS_URL, include_in_schema=False)
    async def scalar_docs(request: Request) -> HTMLResponse:
        return _scalar_html(request)

    return router


docs_router = build_docs_router()
