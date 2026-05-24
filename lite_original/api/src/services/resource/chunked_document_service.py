"""
切块文档服务层
提供切块文档的业务逻辑处理
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.logging import setup_logger
from src.schemas.pipeline.resp.chunked_document_resp import ChunkedDocumentDetail, ChunkedDocumentListItem, ChunkedDocumentListResponse
from src.schemas.common.resp.pagination_resp import PaginationInfo
from src.services.pipeline.chunk_document_service import CHUNK_DIR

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
            if f.is_file() and f.suffix == ".jsonl"
        ]
        json_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return json_files

    def _load_json_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """加载 JSONL 文件"""
        try:
            from src.utils.file_utils import read_jsonl_file
            return read_jsonl_file(file_path)
        except Exception as e:
            self.logger.error(f"加载文件失败: {file_path}, 错误: {str(e)}")
            return None

    def _load_metadata_only(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """只读取文件的 metadata（优化：只读第一行）"""
        try:
            from src.utils.file_utils import read_jsonl_metadata

            # 读取 JSONL 格式的 metadata（只读第一行）
            return read_jsonl_metadata(file_path)
        except Exception as e:
            self.logger.error(f"读取 metadata 失败: {file_path}, 错误: {str(e)}")
            return None

    async def get_chunked_documents_paginated(
        self, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        分页查询切块文档列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20
            search: 搜索关键字，按文档名称过滤（大小写不敏感）
        """
        try:
            json_files = self._get_all_json_files()

            # 按搜索关键字过滤（基于文件名 stem，大小写不敏感）
            if search:
                search_lower = search.lower()
                json_files = [f for f in json_files if search_lower in f.stem.lower()]

            total = len(json_files)
            offset = (page - 1) * page_size
            paginated_files = json_files[offset : offset + page_size]

            items: List[ChunkedDocumentListItem] = []
            for file_path in paginated_files:
                # 优化：只读取 metadata
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    chunk = metadata.get("chunk", {})
                    items.append(
                        ChunkedDocumentListItem(
                            id=metadata.get("id", ""),
                            doc_id=metadata.get("doc_id", ""),
                            doc_name=metadata.get("doc_name", ""),
                            doc_category=metadata.get("doc_category"),
                            doc_size=metadata.get("doc_size"),
                            timestamp=metadata.get("timestamp", ""),
                            total=chunk.get("total", 0),
                            chunk_code=chunk.get("chunk_code", ""),
                            chunk_name=chunk.get("chunk_name", ""),
                            chunk_duration=chunk.get("chunk_duration", 0.0),
                            chunk_params=chunk.get("chunk_params", {}),
                            file_path=str(file_path),
                            result_file_size=file_path.stat().st_size if file_path.exists() else 0,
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
            from src.utils.file_utils import count_jsonl_items, read_jsonl_items

            json_files = self._get_all_json_files()
            for file_path in json_files:
                # 先快速检查 metadata
                metadata = self._load_metadata_only(file_path)
                # 使用 id 字段匹配（新的metadata设计中，id 是唯一主键）
                if metadata and metadata.get("id") == chunk_file_id:
                    # 读取完整数据，支持分页读取
                    raw_chunks = read_jsonl_items(
                        file_path, page=page, page_size=page_size, item_type="document"
                    )

                    # 转换数据结构：从嵌套的 metadata 结构转换为 ChunkItem 模型期望的扁平结构
                    chunks = []
                    for raw_chunk in raw_chunks:
                        if isinstance(raw_chunk, dict):
                            content = raw_chunk.get("content", "")
                            chunk_metadata = raw_chunk.get("metadata", {})
                            if isinstance(chunk_metadata, dict):
                                chunk_id = chunk_metadata.get("chunk_id", "")
                                word_count = chunk_metadata.get("word_count", len(content) if content else 0)
                                schema = chunk_metadata.get("schema", {})
                            else:
                                # 兼容旧格式：如果 metadata 不是字典，尝试从顶层获取
                                chunk_id = raw_chunk.get("chunk_id", "")
                                word_count = raw_chunk.get("word_count", len(content) if content else 0)
                                schema = raw_chunk.get("schema", {})

                            chunks.append({
                                "chunk_id": chunk_id,
                                "content": content,
                                "word_count": word_count,
                                "schema": schema,
                            })

                    # 统计总数（优先从 metadata 中获取，如果没有则统计行数）
                    chunk_info = metadata.get("chunk", {})
                    total = chunk_info.get("total")
                    if total is None:
                        from src.utils.file_utils import count_jsonl_items
                        total = count_jsonl_items(file_path, item_type="document")

                    # 只读取 metadata（用于构建详情），避免加载完整文件
                    if metadata:
                        detail = ChunkedDocumentDetail(
                            metadata=metadata,
                            chunks=chunks,
                        )
                        return {
                            "success": True,
                            "data": detail,
                            "pagination": {
                                "page": page,
                                "page_size": page_size,
                                "total": total,
                                "total_pages": (total + page_size - 1) // page_size if total > 0 else 0,
                            }
                        }
            return None
        except Exception as e:
            self.logger.error(f"查询切块文档详情失败: {str(e)}")
            raise

    async def delete_chunked_document(self, chunk_file_id: str) -> Dict[str, Any]:
        """删除切块文档"""
        try:
            json_files = self._get_all_json_files()
            # 查找匹配的文件
            for file_path in json_files:
                # 优化：只读取 metadata 检查 ID
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    # 使用 id 字段匹配（新的metadata设计中，id 是唯一主键）
                    if metadata.get("id") == chunk_file_id:
                        try:
                            file_path.unlink()
                            return {"success": True, "message": "删除成功"}
                        except Exception as e:
                            self.logger.error(f"删除文件失败: {file_path}, 错误: {str(e)}")
                            return {"success": False, "message": f"删除失败: {str(e)}"}
            return {"success": False, "message": f"未找到切块文件ID为 '{chunk_file_id}' 的文档"}
        except Exception as e:
            self.logger.error(f"删除切块文档失败: {str(e)}")
            raise
