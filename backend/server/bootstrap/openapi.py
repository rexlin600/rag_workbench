"""Scalar 与 OpenAPI 文档装配。"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from scalar_fastapi import AgentScalarConfig, get_scalar_api_reference

DOCS_URL = "/docs"
OPENAPI_URL = "/openapi.json"

OPENAPI_TAGS = [
    {"name": "health", "description": "进程探活"},
    {"name": "model_management", "description": "模型管理：同步目录/厂商级联/凭据库/LLM/嵌入/重排/向量库/联网检索/图数据库/提示词（58 操作）"},
    {"name": "pipeline", "description": "知识加工：任务/文档到达态/加载器/切块策略/阶段记录/集合与向量（30 操作）"},
    {"name": "graph", "description": "图谱：实体/关系/子图/词表/构建状态/清理（15 操作）"},
    {"name": "qa", "description": "问答：主链（SSE 五事件）/会话/模版/配置/编排（17 操作）"},
    {"name": "eval", "description": "评测：数据集/任务（13 操作）"},
    {"name": "system", "description": "系统监控：中间件/服务拓扑/事件流（3 操作）"},
]

OPENAPI_DESCRIPTION = """
文档加工与知识问答工作台的 HTTP API。

业务接口统一挂在 `/api/v1` 下。本页由 Scalar 渲染，不提供 Swagger UI / ReDoc。

### 访问控制现状

当前服务尚未注册登录/注册路由或统一鉴权中间件；JWT 相关环境变量为保留配置，
目前不会保护业务接口。部署时应置于受信网络或具备鉴权的前置网关之后。
后续重构的认证入口、Bearer Token 和 401 处理口径须在 J1 契约评审中定稿。

### 约定

- 业务表按域前缀：`ai_` 模型/凭据等共享配置、`qa_` 问答（配置/预设/会话）、`studio_` 文档加工、`eval_` 评测、`graph_` 图谱、`sync_` 目录同步、`gw_` 网关台账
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
