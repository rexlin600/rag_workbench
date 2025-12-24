"""
嵌入文档服务层
提供嵌入文档的业务逻辑处理
"""

import json
from pathlib import Path
from typing import Dict, Any, Optional, List
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import LOAD_DIR
from src.core.logger import setup_logger

logger = setup_logger(__name__)

# 嵌入文档存储目录（与 embedding_document_service.py 保持一致）
EMBED_DIR = LOAD_DIR.parent / "embedded_document"


class EmbeddedDocumentService:
    """嵌入文档服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话（虽然当前不需要数据库，但保持接口一致性）
        """
        self.session = session
        self.logger = logger
        self.embed_dir = EMBED_DIR

    def _get_all_json_files(self) -> List[Path]:
        """
        获取所有 JSON/JSONL 文件（按修改时间倒序）

        Returns:
            List[Path]: 文件路径列表
        """
        if not self.embed_dir.exists():
            return []

        # 支持 .json 和 .jsonl 文件（兼容旧格式）
        json_files = [
            f for f in self.embed_dir.iterdir() 
            if f.is_file() and (f.suffix == ".json" or f.suffix == ".jsonl")
        ]
        # 按修改时间倒序排序（最新的在前）
        json_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return json_files

    def _load_json_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """
        加载 JSON/JSONL 文件（兼容旧格式）

        Args:
            file_path: 文件路径

        Returns:
            Dict[str, Any]: 文件内容，如果加载失败则返回 None
        """
        try:
            from src.utils.file_utils import read_jsonl_file
            return read_jsonl_file(file_path)
        except Exception as e:
            self.logger.error(f"加载文件失败: {file_path}, 错误: {str(e)}")
            return None

    def _load_metadata_only(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """
        只读取文件的 metadata（优化：只读第一行）

        Args:
            file_path: 文件路径

        Returns:
            Dict[str, Any]: metadata 字典，如果加载失败则返回 None
        """
        try:
            from src.utils.file_utils import read_jsonl_metadata, read_json_file
            
            # 先尝试 JSONL 格式（只读第一行）
            metadata = read_jsonl_metadata(file_path)
            if metadata:
                return metadata
            
            # 回退到旧 JSON 格式
            data = read_json_file(file_path)
            return data.get("metadata") if data else None
        except Exception as e:
            self.logger.error(f"读取 metadata 失败: {file_path}, 错误: {str(e)}")
            return None

    async def get_embedded_documents_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """
        分页查询嵌入文档列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20

        Returns:
            包含文档列表和分页信息的字典
        """
        try:
            # 获取所有 JSON 文件
            json_files = self._get_all_json_files()
            total = len(json_files)

            # 计算偏移量
            offset = (page - 1) * page_size

            # 分页获取文件
            paginated_files = json_files[offset : offset + page_size]

            # 加载文件并转换为列表项
            items = []
            for file_path in paginated_files:
                data = self._load_json_file(file_path)
                if data and "metadata" in data:
                    metadata = data["metadata"]
                    items.append(
                        {
                            "embed_file_id": metadata.get("embed_file_id", ""),
                            "source_type": metadata.get("source_type", ""),
                            "file_id": metadata.get("file_id"),
                            "chunk_file_id": metadata.get("chunk_file_id"),
                            "file_name": metadata.get("file_name", ""),
                            "file_type": metadata.get("file_type"),
                            "file_size": metadata.get("file_size"),
                            "loader_id": metadata.get("loader_id"),
                            "loader_name": metadata.get("loader_name"),
                            "chunk_strategy_code": metadata.get("chunk_strategy_code"),
                            "chunk_strategy_name": metadata.get("chunk_strategy_name"),
                            "embedding_provider": metadata.get("embedding_provider", ""),
                            "embedding_model_name": metadata.get("embedding_model_name", ""),
                            "embedding_model_display_name": metadata.get(
                                "embedding_model_display_name", ""
                            ),
                            "dimension": metadata.get("dimension"),
                            "max_input_length": metadata.get("max_input_length"),
                            "timestamp": metadata.get("timestamp", ""),
                            "total_items": metadata.get("total_items", 0),
                            "embed_duration": metadata.get("embed_duration", 0.0),
                            "file_path": str(file_path),
                        }
                    )

            # 计算总页数
            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return {
                "success": True,
                "data": {
                    "items": items,
                    "pagination": {
                        "page": page,
                        "page_size": page_size,
                        "total": total,
                        "total_pages": total_pages,
                    },
                },
            }
        except Exception as e:
            self.logger.error(f"分页查询嵌入文档列表失败: {str(e)}")
            raise

    async def get_embedded_document_by_id(
        self, embed_file_id: str, page: int = 1, page_size: int = 20
    ) -> Optional[Dict[str, Any]]:
        """
        根据嵌入文件ID获取嵌入文档详情（支持分页）

        Args:
            embed_file_id: 嵌入文件ID（UUID）
            page: 页码（从1开始）
            page_size: 每页数量

        Returns:
            包含文档详情的字典，如果不存在则返回 None
        """
        try:
            from src.utils.file_utils import read_jsonl_items
            
            # 获取所有 JSON/JSONL 文件
            json_files = self._get_all_json_files()

            # 查找匹配的文件
            for file_path in json_files:
                # 先快速检查 metadata
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("embed_file_id") == embed_file_id:
                    # 读取完整数据（兼容旧格式）
                    data = self._load_json_file(file_path)
                    if data:
                        # 如果是 JSONL 格式，支持分页读取
                        if file_path.suffix == ".jsonl":
                            embeddings = read_jsonl_items(
                                file_path, page=page, page_size=page_size, item_type="embedding"
                            )
                        else:
                            # 旧 JSON 格式，返回所有 embeddings
                            embeddings = data.get("items", [])
                        
                        return {
                            "success": True,
                            "data": {
                                "metadata": data["metadata"],
                                "embeddings": embeddings,
                            },
                        }
            return None
        except Exception as e:
            self.logger.error(f"查询嵌入文档详情失败: {str(e)}")
            raise

    async def delete_embedded_document(self, embed_file_id: str) -> Dict[str, Any]:
        """
        删除嵌入文档

        Args:
            embed_file_id: 嵌入文件ID（UUID）

        Returns:
            包含删除结果的字典
        """
        try:
            # 获取所有 JSON 文件
            json_files = self._get_all_json_files()

            # 查找匹配的文件
            for file_path in json_files:
                data = self._load_json_file(file_path)
                if data and "metadata" in data:
                    metadata = data["metadata"]
                    if metadata.get("embed_file_id") == embed_file_id:
                        # 删除文件
                        try:
                            file_path.unlink()
                            self.logger.info(
                                f"删除嵌入文档成功: embed_file_id={embed_file_id}, path={file_path}"
                            )
                            return {
                                "success": True,
                                "message": "删除成功",
                            }
                        except Exception as e:
                            self.logger.error(f"删除文件失败: {file_path}, 错误: {str(e)}")
                            return {
                                "success": False,
                                "message": f"删除文件失败: {str(e)}",
                            }

            return {
                "success": False,
                "message": f"未找到嵌入文件ID为 '{embed_file_id}' 的文档",
            }
        except Exception as e:
            self.logger.error(f"删除嵌入文档失败: {str(e)}")
            raise

