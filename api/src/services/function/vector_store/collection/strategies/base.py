from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from src.schemas.collection import CollectionCreate, CollectionUpdate, CollectionInfo, CollectionListResponse

class BaseCollectionStrategy(ABC):
    """集合管理策略基类"""

    def __init__(self, provider_config: Dict[str, Any]):
        """
        初始化策略
        
        Args:
            provider_config: 供应商配置参数 (来自 vector_database.parameters)
        """
        self.config = provider_config

    @abstractmethod
    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        pass

    @abstractmethod
    def create_collection(self, data: CollectionCreate) -> CollectionInfo:
        """新增集合"""
        pass

    @abstractmethod
    def update_collection(self, name: str, data: CollectionUpdate) -> CollectionInfo:
        """更新集合"""
        pass

    @abstractmethod
    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        pass

    @abstractmethod
    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        pass
