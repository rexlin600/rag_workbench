import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.schemas.pipeline.resp.chunk_resp import (
    ChunkedDocumentDetail,
    ChunkedDocumentListItem,
    ChunkedDocumentListResponse,
)
from rag_workbench.schemas.pipeline.resp.pagination_resp import PaginationInfo

logger = logging.getLogger(__name__)


class ChunkedDocumentService:
    """切块文档服务类"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.logger = logger
        self._chunk_dir: Optional[Path] = None

    @property
    def chunk_dir(self) -> Path:
        """懒加载切块文件目录"""
        if self._chunk_dir is None:
            from rag_workbench.utils.runtime_paths_util import CHUNK_DIR
            self._chunk_dir = CHUNK_DIR
        return self._chunk_dir

    def _get_all_json_files(self) -> List[Path]:
        """获取所有 JSON/JSONL 文件（按修改时间倒序）"""
        if not self.chunk_dir.exists():
            return []
        # 支持 .jsonl 文件（兼容旧格式）
        json_files = [
            f for f in self.chunk_dir.iterdir()
            if f.is_file() and f.suffix == ".jsonl"
        ]
        json_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return json_files

    def _load_json_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """加载 JSONL 文件"""
        try:
            from rag_workbench.utils.datahub.file_util import read_jsonl_file
            return read_jsonl_file(file_path)
        except Exception as e:
            self.logger.error("加载文件失败 路径=%s 错误=%s", file_path, e)
            return None

    def _load_metadata_only(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """只读取文件的 metadata（优化：只读第一行）"""
        try:
            from rag_workbench.utils.datahub.file_util import read_jsonl_metadata
            return read_jsonl_metadata(file_path)
        except Exception as e:
            self.logger.error("读取 metadata 失败 路径=%s 错误=%s", file_path, e)
            return None

    async def get_chunked_documents_paginated(
        self, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Dict[str, Any]:
        """分页查询切块文档列表（文件 I/O 放到线程池避免阻塞 event loop）"""
        return await asyncio.to_thread(
            self._get_chunked_documents_paginated_sync, page, page_size, search
        )

    def _get_chunked_documents_paginated_sync(
        self, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Dict[str, Any]:
        try:
            json_files = self._get_all_json_files()

            if search:
                search_lower = search.lower()
                json_files = [f for f in json_files if search_lower in f.stem.lower()]

            total = len(json_files)
            offset = (page - 1) * page_size
            paginated_files = json_files[offset : offset + page_size]

            items: List[ChunkedDocumentListItem] = []
            for file_path in paginated_files:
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
            self.logger.error("分页查询切块文档列表失败 错误=%s", e)
            raise

    async def get_chunked_document_by_id(
        self, chunk_file_id: str, page: int = 1, page_size: int = 20
    ) -> Optional[Dict[str, Any]]:
        """根据切块文件ID获取详情（文件 I/O 放到线程池避免阻塞 event loop）"""
        return await asyncio.to_thread(
            self._get_chunked_document_by_id_sync, chunk_file_id, page, page_size
        )

    def _get_chunked_document_by_id_sync(
        self, chunk_file_id: str, page: int = 1, page_size: int = 20
    ) -> Optional[Dict[str, Any]]:
        try:
            from rag_workbench.utils.datahub.file_util import count_jsonl_items, read_jsonl_items

            json_files = self._get_all_json_files()
            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("id") == chunk_file_id:
                    raw_chunks = read_jsonl_items(
                        file_path, page=page, page_size=page_size, item_type="document"
                    )

                    chunks = []
                    for raw_chunk in raw_chunks:
                        if isinstance(raw_chunk, dict):
                            content = raw_chunk.get("content", "")
                            item: Dict[str, Any] = {
                                "chunk_id": raw_chunk.get("id", ""),
                                "content": content,
                                "word_count": raw_chunk.get("word_count", len(content) if content else 0),
                                "token_count": raw_chunk.get("token_count"),
                                "chunk_level": raw_chunk.get("chunk_level"),
                                "parent_id": raw_chunk.get("parent_id"),
                            }
                            chunks.append(item)

                    chunk_info = metadata.get("chunk", {})
                    total = chunk_info.get("total")
                    if total is None:
                        total = count_jsonl_items(file_path, item_type="document")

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
            self.logger.error("查询切块文档详情失败 错误=%s", e)
            raise

    async def delete_chunked_document(self, chunk_file_id: str) -> Dict[str, Any]:
        """删除切块文档（文件 I/O 放到线程池避免阻塞 event loop）"""
        return await asyncio.to_thread(self._delete_chunked_document_sync, chunk_file_id)

    def _delete_chunked_document_sync(self, chunk_file_id: str) -> Dict[str, Any]:
        try:
            json_files = self._get_all_json_files()
            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("id") == chunk_file_id:
                    try:
                        from rag_workbench.utils.datahub.file_util import delete_jsonl_file
                        if delete_jsonl_file(file_path):
                            return {"success": True, "message": "删除成功"}
                        else:
                            return {"success": False, "message": "文件删除失败或文件不存在"}
                    except Exception as e:
                        self.logger.error("删除文件失败 路径=%s 错误=%s", file_path, e)
                        return {"success": False, "message": f"删除失败: {str(e)}"}
            return {"success": False, "message": f"未找到切块文件ID为 '{chunk_file_id}' 的文档"}
        except Exception as e:
            self.logger.error("删除切块文档失败 错误=%s", e)
            raise
