"""依赖方向禁环架构测试。

依赖图（模块化单体的唯一允许方向）：

    server / ingest / benchmark  →  foundation      （foundation 是共享基座叶子）

    server  →  ingest / benchmark                  （app 是唯一 HTTP 网关，负责入队/管理各 worker）
    ingest / benchmark  →  server                  （worker 进程内复用 server 的 embed/QA 能力）

被禁止的只有一类：foundation 反向依赖任何服务（foundation → server/ingest/benchmark），
以及 worker 之间互依（ingest ↔ benchmark）。服务间若引入新的横跨耦合，请先评估
是否应下沉到 foundation（共享能力）还是保持编排依赖（网关管理 / 能力复用）。

另有一条同向约束：foundation 不得依赖 Web 框架（fastapi / starlette / uvicorn），
网关关注点（中间件、OpenAPI）一律归 server/。
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ("foundation", "server", "ingest", "benchmark")

ALLOWED = {
    "foundation": set(),
    "server": {"foundation", "ingest", "benchmark"},
    "ingest": {"foundation", "server"},
    "benchmark": {"foundation", "server"},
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
