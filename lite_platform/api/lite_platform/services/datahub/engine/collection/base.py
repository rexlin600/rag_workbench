"""
集合管理策略基类
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Tuple

from lite_platform.schemas.datahub.configuration.req.collection_req import CollectionCreate
from lite_platform.schemas.datahub.configuration.resp.collection_resp import CollectionInfo, CollectionListResponse


class BaseCollectionStrategy(ABC):
    """集合管理策略基类"""

    def __init__(self, provider_config: Dict[str, Any]):
        """
        初始化策略

        Args:
            provider_config: 供应商配置参数
        """
        self.config = provider_config

    def check_connection(self) -> Tuple[bool, str]:
        """
        检查连接状态

        Returns:
            Tuple[bool, str]: (是否连接成功, 错误信息或成功信息)
        """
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
