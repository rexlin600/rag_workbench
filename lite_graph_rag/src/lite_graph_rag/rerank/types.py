"""Rerank 数据类型定义。

直接从 lite_data_hub 复用，保持两个包之间的类型一致性。
"""

from lite_data_hub.vectorstore.store.dto import RerankResponse, RerankResult

__all__ = ["RerankResult", "RerankResponse"]
