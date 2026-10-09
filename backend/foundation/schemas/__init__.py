"""跨服务共享的**契约层**：Pydantic DTO 与其派生/迁移逻辑，外加类型级契约。

- `common/` `configuration/` `eval/` `pipeline/`：按域分的 dto / req / resp
  （`configuration/dto/_migrate.py` 等含派生与迁移逻辑，故本包不止是「模式定义」）
- `retrieval_mode.py`：检索模式闭集类型（`RetrievalMode` Literal）与模式元数据，
  被本包 DTO、`server/schemas` 与编排侧共同引用

边界：本包只放**契约**（类型、字段、校验、派生），不放领域能力实现 ——
后者在 `engine/` `graph_pipeline/` `provider_registry/`。
"""
