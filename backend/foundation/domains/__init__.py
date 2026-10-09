"""领域层：按业务领域组织 model / schema / repository / service。

与 `foundation/engine`（能力层）的分工：engine 是可插拔、无业务语义的算法/后端能力；
本层承载有业务语义的资产（ORM、DTO、仓储、领域服务）。

**建表依赖**：`import foundation.domains` 必须链式导入全部领域的 `models`，
否则 `SQLModel.metadata.create_all` 会静默漏建表（不报错）。server / ingest / benchmark
三个入口都应 `import foundation.domains  # noqa: F401`。
"""
from foundation.domains import ai_config, eval, graph, pipeline, qa  # noqa: F401

__all__ = ["ai_config", "pipeline", "graph", "eval", "qa"]
