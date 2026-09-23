"""
已切块文档服务层

列表/详情/删除以产物登记表（studio_pipeline_artifacts）为数据源；
删除前校验下游嵌入产物，支持级联；登记表未命中时回退目录扫描。
"""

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
        """分页查询切块文档列表（数据源：产物登记表，DB 查询放线程池避免阻塞 event loop）"""
        from rag_workbench.studio.services.pipeline.artifact_registry_service import (
            with_registry,
        )

        def _query(registry):
            return self._list_from_registry_sync(registry, page, page_size, search)

        return await asyncio.to_thread(with_registry, _query)

    def _list_from_registry_sync(
        self, registry, page: int, page_size: int, search: Optional[str]
    ) -> Dict[str, Any]:
        """按登记表构建切块文档列表（同步）"""
        try:
            rows, total = registry.list_paginated("chunk", page, page_size, search)

            items: List[ChunkedDocumentListItem] = []
            for row in rows:
                items.append(
                    ChunkedDocumentListItem(
                        id=row.artifact_id,
                        doc_id=row.doc_id,
                        doc_name=row.doc_name or "",
                        doc_category=row.doc_category,
                        doc_size=row.doc_size,
                        timestamp=(row.metadata_json or {}).get("timestamp", ""),
                        total=row.item_count or 0,
                        chunk_code=row.stage_code or "",
                        chunk_name=row.stage_name or "",
                        chunk_duration=row.duration_seconds or 0.0,
                        chunk_params=row.stage_params or {},
                        file_path=row.file_path,
                        result_file_size=row.file_size or 0,
                        status=row.status or "completed",
                        job_id=row.job_id,
                        error_message=row.error_message,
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
            from rag_workbench.studio.services.pipeline.artifact_registry_service import (
                with_registry,
            )
            from rag_workbench.utils.datahub.file_util import count_jsonl_items, read_jsonl_items

            def _resolve(registry):
                row = registry.find_by_artifact_id(chunk_file_id, stage="chunk")
                return row.file_path if row else None

            target_file: Optional[Path] = None
            file_path_str = with_registry(_resolve)
            if file_path_str and Path(file_path_str).exists():
                target_file = Path(file_path_str)
            else:
                # 回退：登记表未命中时按目录扫描兜底
                for file_path in self._get_all_json_files():
                    metadata = self._load_metadata_only(file_path)
                    if metadata and metadata.get("id") == chunk_file_id:
                        target_file = file_path
                        break

            if target_file is None:
                return None

            file_path = target_file
            metadata = self._load_metadata_only(file_path) or {}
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
        except Exception as e:
            self.logger.error("查询切块文档详情失败 错误=%s", e)
            raise

    async def delete_chunked_document(
        self, chunk_file_id: str, cascade: bool = False
    ) -> Dict[str, Any]:
        """删除切块文档（登记表校验下游嵌入产物，cascade=True 时级联删除）"""
        from rag_workbench.studio.services.pipeline.artifact_registry_service import (
            with_registry,
        )

        def _delete(registry):
            return self._delete_with_registry_sync(registry, chunk_file_id, cascade)

        return await asyncio.to_thread(with_registry, _delete)

    def _delete_with_registry_sync(self, registry, chunk_file_id: str, cascade: bool) -> Dict[str, Any]:
        """登记表删除（同步）：命中则校验下游，未命中回退目录扫描"""
        row = registry.find_by_artifact_id(chunk_file_id, stage="chunk")
        if row is None:
            return self._delete_by_scan(chunk_file_id)

        ok, message, cascade_deleted = registry.delete(row, cascade=cascade)
        result: Dict[str, Any] = {"success": ok, "message": message}
        if cascade_deleted:
            result["cascade_deleted"] = cascade_deleted
        return result

    def _delete_by_scan(self, chunk_file_id: str) -> Dict[str, Any]:
        """目录扫描兜底删除（登记表无该产物时的旧行为）"""
        try:
            from rag_workbench.utils.datahub.file_util import delete_jsonl_file

            for file_path in self._get_all_json_files():
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("id") == chunk_file_id:
                    try:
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
