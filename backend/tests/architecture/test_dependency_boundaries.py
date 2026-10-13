"""依赖方向禁环架构测试。

依赖图（模块化单体的唯一允许方向，星形）：

    server / ingest / eval_runner / model_gateway / doc_parsing  →  foundation

领域化重构后，跨服务编排依赖已全部下沉到 foundation/domains：
- 各 worker 的领域服务（pipeline_job_* / eval_run_service / ragas）在 domains/{pipeline,eval}
- 问答与检索编排在 domains/qa
- server 瘦身为纯 HTTP 适配器（main / middleware / openapi / routers）
- R2 新增独立服务包：eval_runner（评测 worker，替代 benchmark）、
  model_gateway（模型网关 gRPC，档 B）、doc_parsing（解析 gRPC，档 B）

因此服务包之间不再有任何 import，本测试把依赖方向从「记录耦合」收紧为
「禁止耦合」：任何服务间横跨耦合都视为违规。

另有一条同向约束：foundation 不得依赖 Web 框架（fastapi / starlette / uvicorn），
网关关注点（中间件、OpenAPI）一律归 server/。
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = (
    "foundation",
    "server",
    "ingest",
    "eval_runner",
    "model_gateway",
    "doc_parsing",
)

ALLOWED = {
    "foundation": set(),
    "server": {"foundation"},
    "ingest": {"foundation"},
    "eval_runner": {"foundation"},
    "model_gateway": {"foundation"},
    "doc_parsing": {"foundation"},
}


def _imported_top_levels(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                out.add(node.module.split(".")[0])
    return out


def test_packages_only_depend_on_allowed_targets():
    violations: list[str] = []
    for src in PACKAGES:
        allowed = ALLOWED[src]
        for path in (ROOT / src).rglob("*.py"):
            for top in _imported_top_levels(path):
                if top in PACKAGES and top != src and top not in allowed:
                    violations.append(f"{path.relative_to(ROOT)}: 违规依赖 {top}")
    assert violations == [], "依赖方向违规：\n" + "\n".join(sorted(violations))


# foundation 是共享基座（叶子包），不得依赖 Web 框架：
# 中间件与 OpenAPI 属于网关关注点（归 server/），且 ingest / benchmark 两个 worker
# 进程同样 import foundation，不应被拖入 Web 依赖。foundation/pyproject.toml 亦未声明
# fastapi / starlette，一旦 foundation 引入即形成未声明依赖（靠传递依赖侥幸可跑）。
WEB_FRAMEWORKS_FORBIDDEN_IN_FOUNDATION = {
    "fastapi",
    "starlette",
    "scalar_fastapi",
    "uvicorn",
}


def test_foundation_has_no_web_framework_imports():
    violations: list[str] = []
    for path in (ROOT / "foundation").rglob("*.py"):
        for top in _imported_top_levels(path):
            if top in WEB_FRAMEWORKS_FORBIDDEN_IN_FOUNDATION:
                violations.append(f"{path.relative_to(ROOT)}: 违规依赖 {top}")
    assert violations == [], (
        "foundation 出现 Web 框架依赖（应归 server/）：\n" + "\n".join(sorted(violations))
    )
