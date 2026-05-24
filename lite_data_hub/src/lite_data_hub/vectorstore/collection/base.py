from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple
from lite_data_hub.vectorstore.collection.schemas import CollectionCreate
from lite_data_hub.vectorstore.collection.schemas import CollectionInfo, CollectionListResponse

class BaseCollectionStrategy(ABC):
    """集合管理策略基类"""

    def __init__(self, provider_config: Dict[str, Any]):
        """
        初始化策略

        Args:
            provider_config: 供应商配置参数 (来自 vector_database.parameters)
        """
        self.config = provider_config

    def check_connection(self) -> Tuple[bool, str]:
        """
        检查连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
        # 默认实现，子类可以覆盖
        return True, "连接正常"

    @abstractmethod
    def list_collections(self, page: int = 1, page_size: int = 20) -> CollectionListResponse:
        """分页查询集合列表"""
        pass

    @abstractmethod
    def create_collection(self, data: CollectionCreate, index_type: str = None) -> CollectionInfo:
        """新增集合"""
        pass

    @abstractmethod
    def delete_collection(self, name: str) -> bool:
        """删除集合"""
        pass

    @abstractmethod
    def get_collection(self, name: str) -> Optional[CollectionInfo]:
        """获取集合详情"""
        pass
