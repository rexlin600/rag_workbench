"""逻辑知识库与物理 Collection 映射的内部服务（Phase 1 桩化）。

原「Collection 元数据自动回填逻辑知识库」桥接依赖 knowledge_base_collections
映射表；该表已随数据模型精简退役（物理 Collection 现记录在
knowledge_index_revisions.collection_manifest，知识库只能经直配链创建），
自动回填不再成立。调用方（collection_resource_service）将在 Phase 4 随
kb_collection_metadata 退役整体移除，此前保持 no-op 桩以维持编译与调用面。
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

_DIRECT_PHYSICAL_NAME_RE = None  # 延迟编译，避免导入期开销


def _direct_physical_name_re():
    global _DIRECT_PHYSICAL_NAME_RE
    if _DIRECT_PHYSICAL_NAME_RE is None:
        import re

        _DIRECT_PHYSICAL_NAME_RE = re.compile(r"^kb_\d+_r\d+_(primary|shard|graph_aux)$")
    return _DIRECT_PHYSICAL_NAME_RE


def is_derived_collection(collection_name: str) -> bool:
    """图谱索引 / 知识库直配物理 Collection 不是独立用户可管理知识库。"""
    name = (collection_name or "").strip().lower()
    return name.endswith("_graphrag") or bool(_direct_physical_name_re().match(name))


class KnowledgeBaseBindingService:
    """保留调用面的 no-op 桩：不再从 Collection 自动回填知识库。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def ensure_for_collection(self, record: CollectionMetadata) -> KnowledgeBase | None:
        return None

    async def detach_collection(self, collection_metadata_id: int) -> None:
        return None


class SyncKnowledgeBaseBindingService:
    """同步工作流同口径 no-op 桩。"""

    def __init__(self, session: Session):
        self.session = session

    def ensure_for_collection(self, record: CollectionMetadata) -> KnowledgeBase | None:
        return None

    def detach_collection(self, collection_metadata_id: int) -> None:
        return None
