"""foundation.contracts：纯契约层（方案 B §1.2，零实现依赖——只许 pydantic + stdlib）。

模块划分：
- types：跨域基础类型（Document / LibraryRef / PaginationInfo / ConfigRef）
- gateway：ModelGateway 接口与 Chat/Embed/Rerank 请求响应、StreamChunk、Capabilities
- ports：跨域查询端口（ModelCatalogPort / ArtifactQueryPort / QAQueryPort / GraphStatusPort）
- events：领域事件（ConfigChanged / ArtifactRegistered / GraphIndexCompleted / EvalRunFinished / JobStateChange）
- tools：Agent 工具契约（P5 预留）

域间依赖规则：domains/* 跨域只准 import 本包；本包禁止 import foundation 其他模块。
"""

from foundation.contracts import events, gateway, ports, tools, types  # noqa: F401

__all__ = ["events", "gateway", "ports", "tools", "types"]
