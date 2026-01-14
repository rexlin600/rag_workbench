"""
Collection Metadata 管理工具

用于在应用层维护 Collection 的元数据（如嵌入模型信息），
不依赖向量数据库的具体实现。
"""
import json
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

from src.core.config import COLLECTION_META_DIR
from src.core.logging import setup_logger

logger = setup_logger(__name__)


def get_collection_metadata_file(provider: str, vector_db_name: str, collection_name: str) -> Path:
    """
    获取 Collection metadata 文件路径

    文件命名规则：{provider}_{vector_db_name}_{collection_name}.json
    例如：milvus_milvus_my_collection.json

    Args:
        provider: 向量数据库提供商（如 "milvus", "dashvector"）
        vector_db_name: 向量数据库名称（如 "milvus", "my_vector_db"）
        collection_name: Collection 名称

    Returns:
        Path: metadata 文件路径
    """
    # 使用 provider + vector_db_name + collection_name 作为文件名，避免冲突
    # 替换路径分隔符，防止文件名问题
    safe_vector_db_name = vector_db_name.replace('/', '_').replace('\\', '_')
    filename = f"{provider}_{safe_vector_db_name}_{collection_name}.json"
    return COLLECTION_META_DIR / filename


def get_collection_metadata(provider: str, vector_db_name: str, collection_name: str) -> Optional[Dict[str, Any]]:
    """
    读取 Collection 的 metadata

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        collection_name: Collection 名称

    Returns:
        Dict 或 None: metadata 信息，如果文件不存在则返回 None
    """
    meta_file = get_collection_metadata_file(provider, vector_db_name, collection_name)

    if not meta_file.exists():
        return None

    try:
        with open(meta_file, 'r', encoding='utf-8') as f:
            metadata = json.load(f)
        logger.debug(f"读取 Collection '{provider}/{vector_db_name}/{collection_name}' metadata 成功")
        return metadata
    except Exception as e:
        logger.error(f"读取 Collection '{provider}/{vector_db_name}/{collection_name}' metadata 失败: {e}")
        return None


def update_collection_metadata(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    embedding_provider: str,
    embedding_model: str,
    embedding_model_name: str,
    dimension: int
) -> bool:
    """
    更新 Collection 的嵌入模型 metadata

    每次调用都会更新为最新的嵌入模型信息（覆盖式更新）

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        collection_name: Collection 名称
        embedding_provider: 嵌入模型提供商
        embedding_model: 嵌入模型名称
        embedding_model_name: 嵌入模型显示名称
        dimension: 向量维度

    Returns:
        bool: 是否更新成功
    """
    try:
        metadata = {
            "provider": provider,
            "vector_db_name": vector_db_name,
            "collection_name": collection_name,
            "embedding_models": {
                "primary": {
                    "provider": embedding_provider,
                    "model": embedding_model,
                    "model_name": embedding_model_name,
                    "dimension": dimension,
                    "updated_at": datetime.now().isoformat()
                }
            }
        }

        meta_file = get_collection_metadata_file(provider, vector_db_name, collection_name)

        with open(meta_file, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)

        logger.info(f"更新 Collection '{provider}/{vector_db_name}/{collection_name}' metadata 成功: {embedding_provider}/{embedding_model}")
        return True

    except Exception as e:
        logger.error(f"更新 Collection '{provider}/{vector_db_name}/{collection_name}' metadata 失败: {e}")
        return False


def delete_collection_metadata(provider: str, vector_db_name: str, collection_name: str) -> bool:
    """
    删除 Collection 的 metadata 文件

    Args:
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称
        collection_name: Collection 名称

    Returns:
        bool: 是否删除成功
    """
    try:
        meta_file = get_collection_metadata_file(provider, vector_db_name, collection_name)

        if meta_file.exists():
            meta_file.unlink()
            logger.info(f"删除 Collection '{provider}/{vector_db_name}/{collection_name}' metadata 成功")
            return True

        return False

    except Exception as e:
        logger.error(f"删除 Collection '{provider}/{vector_db_name}/{collection_name}' metadata 失败: {e}")
        return False


def attach_metadata_to_collection(
    collection_info: Any,
    provider: str,
    vector_db_name: str
) -> Any:
    """
    将 metadata 附加到 CollectionInfo 对象上

    Args:
        collection_info: CollectionInfo 对象
        provider: 向量数据库提供商
        vector_db_name: 向量数据库名称

    Returns:
        CollectionInfo: 附加了 metadata 的对象
    """
    metadata = get_collection_metadata(provider, vector_db_name, collection_info.name)

    if metadata and "embedding_models" in metadata:
        primary_model = metadata["embedding_models"].get("primary")

        if primary_model:
            # 添加嵌入模型信息到 CollectionInfo
            collection_info.embedding_models_used = metadata["embedding_models"]
            collection_info.recommended_query_model = {
                **primary_model,
                "reason": "此 Collection 中的向量使用此模型生成"
            }

    return collection_info
