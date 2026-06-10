"""
Collection Metadata 工具

仅负责构造标准 metadata payload。
"""
from typing import Optional, Dict, Any
from datetime import datetime


def build_collection_metadata_payload(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    embedding_provider: str,
    embedding_model: str,
    embedding_model_name: Optional[str],
    dimension: int,
    updated_at: Optional[str] = None,
    enable_hybrid_search: bool = False,
    enable_parent_child: bool = False,
) -> Dict[str, Any]:
    """
    构造 Collection metadata payload。
    """
    return {
        "provider": provider,
        "vector_db_name": vector_db_name,
        "collection_name": collection_name,
        "enable_hybrid_search": enable_hybrid_search,
        "enable_parent_child": enable_parent_child,
        "embedding_models": {
            "primary": {
                "provider": embedding_provider,
                "model": embedding_model,
                "model_name": embedding_model_name,
                "dimension": dimension,
                "updated_at": updated_at or datetime.now().isoformat()
            }
        }
    }
