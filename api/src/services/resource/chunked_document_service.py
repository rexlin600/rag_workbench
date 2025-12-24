"""
切块文档服务层
提供切块文档的业务逻辑处理
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logger import setup_logger
from src.schemas.chunked_document import (
    ChunkedDocumentDetail,
    ChunkedDocumentListItem,
    ChunkedDocumentListResponse,
    PaginationInfo,
)
from src.services.function.chunk_document_service import CHUNK_DIR

logger = setup_logger(__name__)


class ChunkedDocumentService:
    """切块文档服务类"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.logger = logger
        self.chunk_dir = CHUNK_DIR

    def _get_all_json_files(self) -> List[Path]:
        """获取所有 JSON/JSONL 文件（按修改时间倒序）"""
        if not self.chunk_dir.exists():
            return []
        # 支持 .json 和 .jsonl 文件（兼容旧格式）
        json_files = [
            f for f in self.chunk_dir.iterdir() 
            if f.is_file() and (f.suffix == ".json" or f.suffix == ".jsonl")
        ]
        json_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return json_files

    def _load_json_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """加载 JSON/JSONL 文件（兼容旧格式）"""
        try:
            from src.utils.file_utils import read_jsonl_file
            return read_jsonl_file(file_path)
        except Exception as e:
            self.logger.error(f"加载文件失败: {file_path}, 错误: {str(e)}")
            return None

    def _load_metadata_only(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """只读取文件的 metadata（优化：只读第一行）"""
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

    async def get_chunked_documents_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """分页查询切块文档列表"""
        try:
            json_files = self._get_all_json_files()
            total = len(json_files)
            offset = (page - 1) * page_size
            paginated_files = json_files[offset : offset + page_size]

            items: List[ChunkedDocumentListItem] = []
            for file_path in paginated_files:
                # 优化：只读取 metadata
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    items.append(
                        ChunkedDocumentListItem(
                            chunk_file_id=metadata.get("chunk_file_id", ""),
                            file_id=metadata.get("file_id", ""),
                            file_name=metadata.get("file_name", ""),
                            file_type=metadata.get("file_type"),
                            file_size=metadata.get("file_size"),
                            loader_id=metadata.get("loader_id", ""),
                            loader_name=metadata.get("loader_name", ""),
                            chunk_strategy_code=metadata.get("chunk_strategy_code", ""),
                            chunk_strategy_name=metadata.get("chunk_strategy_name"),
                            timestamp=metadata.get("timestamp", ""),
                            total_documents=metadata.get("total_documents", 0),
                            total_chunks=metadata.get("total_chunks", 0),
                            chunk_duration=metadata.get("chunk_duration", 0.0),
                            file_path=str(file_path),
                        )
                    )

            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return {
                "success": True,
                "data": ChunkedDocumentListResponse(
                    items=items,
                    pagination=PaginationInfo(
                        page=page,
                        page_size=page_size,
                        total=total,
                        total_pages=total_pages,
                    ),
                ),
            }
        except Exception as e:
            self.logger.error(f"分页查询切块文档列表失败: {str(e)}")
            raise

    async def get_chunked_document_by_id(
        self, chunk_file_id: str, page: int = 1, page_size: int = 20
    ) -> Optional[Dict[str, Any]]:
        """根据切块文件ID获取详情（支持分页）"""
        try:
            from src.utils.file_utils import read_jsonl_items
            
            json_files = self._get_all_json_files()
            for file_path in json_files:
                # 先快速检查 metadata
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("chunk_file_id") == chunk_file_id:
                    # 读取完整数据（兼容旧格式）
                    data = self._load_json_file(file_path)
                    if data:
                        # 如果是 JSONL 格式，支持分页读取
                        if file_path.suffix == ".jsonl":
                            chunks = read_jsonl_items(
                                file_path, page=page, page_size=page_size, item_type="chunk"
                            )
                        else:
                            # 旧 JSON 格式，返回所有 chunks
                            chunks = data.get("items", [])
                        
                        detail = ChunkedDocumentDetail(
                            metadata=data["metadata"],
                            chunks=chunks,
                        )
                        return {"success": True, "data": detail}
            return None
        except Exception as e:
            self.logger.error(f"查询切块文档详情失败: {str(e)}")
            raise

    async def delete_chunked_document(self, chunk_file_id: str) -> Dict[str, Any]:
        """删除切块文档"""
        try:
            json_files = self._get_all_json_files()
            for file_path in json_files:
                data = self._load_json_file(file_path)
                if data and "metadata" in data:
                    m = data["metadata"]
                    if m.get("chunk_file_id") == chunk_file_id:
                        try:
                            file_path.unlink()
                            self.logger.info(
                                f"删除切块文档成功: chunk_file_id={chunk_file_id}, path={file_path}"
                            )
                            return {"success": True, "message": "删除成功"}
                        except Exception as e:
                            self.logger.error(f"删除文件失败: {file_path}, 错误: {str(e)}")
                            return {"success": False, "message": f"删除失败: {str(e)}"}
            return {"success": False, "message": f"未找到切块文件ID为 '{chunk_file_id}' 的文档"}
        except Exception as e:
            self.logger.error(f"删除切块文档失败: {str(e)}")
            raise
