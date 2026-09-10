import asyncio
import json
import logging
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.schemas.pipeline.resp.load_resp import (
    LoadedDocumentDetail,
    LoadedDocumentListItem,
    LoadedDocumentListResponse,
)
from rag_workbench.schemas.pipeline.resp.pagination_resp import PaginationInfo

logger = logging.getLogger(__name__)


class LoadedDocumentService:
    """加载文档服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话（虽然当前不需要数据库，但保持接口一致性）
        """
        self.session = session
        self.logger = logger
        self._load_dir: Optional[Path] = None

    @property
    def load_dir(self) -> Path:
        """懒加载文档目录"""
        if self._load_dir is None:
            from rag_workbench.utils.runtime_paths_util import LOAD_DIR
            self._load_dir = LOAD_DIR
        return self._load_dir

    def _get_all_json_files(self) -> List[Path]:
        """
        获取所有 JSON/JSONL 文件（按修改时间倒序）

        Returns:
            List[Path]: 文件路径列表
        """
        if not self.load_dir.exists():
            return []

        json_files = [
            f for f in self.load_dir.iterdir()
            if f.is_file() and f.suffix == ".jsonl"
        ]
        json_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return json_files

    def _load_json_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """
        加载 JSONL 文件

        Args:
            file_path: 文件路径

        Returns:
            Dict[str, Any]: 文件内容，如果加载失败则返回 None
        """
        try:
            from rag_workbench.utils.datahub.file_util import read_jsonl_file
            return read_jsonl_file(file_path)
        except Exception as e:
            self.logger.error("加载文件失败 路径=%s 错误=%s", file_path, e)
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
            from rag_workbench.utils.datahub.file_util import read_jsonl_metadata
            return read_jsonl_metadata(file_path)
        except Exception as e:
            self.logger.error("读取 metadata 失败 路径=%s 错误=%s", file_path, e)
            return None

    async def get_loaded_documents_paginated(
        self, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        分页查询加载文档列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20
            search: 搜索关键字，按文档名称过滤（大小写不敏感）

        Returns:
            包含文档列表和分页信息的字典
        """
        try:
            json_files = self._get_all_json_files()

            if search:
                search_lower = search.lower()
                json_files = [f for f in json_files if search_lower in f.stem.lower()]

            total = len(json_files)
            offset = (page - 1) * page_size
            paginated_files = json_files[offset : offset + page_size]

            items = []
            for file_path in paginated_files:
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    loading = metadata.get("loading", {})
                    items.append(
                        LoadedDocumentListItem(
                            id=metadata.get("id", ""),
                            doc_id=metadata.get("doc_id", ""),
                            doc_name=metadata.get("doc_name", ""),
                            doc_category=metadata.get("doc_category"),
                            doc_size=metadata.get("doc_size"),
                            timestamp=metadata.get("timestamp", ""),
                            loading_code=loading.get("loading_code", ""),
                            loading_name=loading.get("loading_name", ""),
                            loading_params=loading.get("loading_params", {}),
                            loading_duration=loading.get("loading_duration", 0.0),
                            file_path=str(file_path),
                            result_file_size=file_path.stat().st_size if file_path.exists() else 0,
                        )
                    )

            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            return {
                "success": True,
                "data": LoadedDocumentListResponse(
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
            self.logger.error("分页查询加载文档列表失败 错误=%s", e)
            raise

    async def get_loaded_document_by_id(
        self, file_id: str, page: int = 1, page_size: int = 20
    ) -> Optional[Dict[str, Any]]:
        """
        根据文件ID获取加载文档详情（支持分页）

        Args:
            file_id: 文件ID（UUID，无横线）
            page: 页码（从1开始）
            page_size: 每页数量

        Returns:
            包含文档详情的字典，如果不存在则返回 None
        """
        try:
            from rag_workbench.utils.datahub.file_util import count_jsonl_items, read_jsonl_items

            json_files = self._get_all_json_files()

            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("doc_id") == file_id:
                    raw_documents = read_jsonl_items(
                        file_path, page=page, page_size=page_size, item_type="document"
                    )

                    documents = []
                    for raw_doc in raw_documents:
                        if isinstance(raw_doc, dict):
                            content = raw_doc.get("content", "")
                            documents.append({
                                "document_id": raw_doc.get("id", ""),
                                "content": content,
                                "word_count": raw_doc.get("word_count", len(content) if content else 0),
                            })

                    loading_info = metadata.get("loading", {})
                    total = loading_info.get("total")
                    if total is None:
                        total = count_jsonl_items(file_path, item_type="document")

                    if metadata:
                        detail = LoadedDocumentDetail(
                            metadata=metadata,
                            documents=documents,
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
            self.logger.error("查询加载文档详情失败 错误=%s", e)
            raise

    async def delete_loaded_document(self, file_id: str) -> Dict[str, Any]:
        """
        删除加载文档

        Args:
            file_id: 文件ID（UUID，无横线）

        Returns:
            包含删除结果的字典
        """
        try:
            json_files = self._get_all_json_files()

            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    if metadata.get("doc_id") == file_id:
                        try:
                            from rag_workbench.utils.datahub.file_util import delete_jsonl_file
                            if delete_jsonl_file(file_path):
                                return {
                                    "success": True,
                                    "message": "删除成功",
                                }
                            else:
                                return {
                                    "success": False,
                                    "message": "文件删除失败或文件不存在",
                                }
                        except Exception as e:
                            self.logger.error("删除文件失败 路径=%s 错误=%s", file_path, e)
                            return {
                                "success": False,
                                "message": f"删除文件失败: {str(e)}",
                            }

            return {
                "success": False,
                "message": f"未找到文件ID为 '{file_id}' 的加载文档",
            }
        except Exception as e:
            self.logger.error("删除加载文档失败 错误=%s", e)
            raise

    async def get_loaded_document_by_id_stream(
        self,
        file_id: str,
        batch_size: int = 10,
    ) -> AsyncGenerator[str, None]:
        """
        流式获取加载文档详情（异步生成器）

        Args:
            file_id: 文件ID（UUID，无横线）
            batch_size: 每批返回的文档数量

        Yields:
            str: JSON 格式的 SSE 事件
                - {"type": "progress", "value": int, "message": str}
                - {"type": "metadata", "data": dict}
                - {"type": "document_batch", "documents": list, "batch_index": int, "total": int}
                - {"type": "done", "total": int}
                - {"type": "error", "message": str}
        """
        try:
            from rag_workbench.utils.datahub.file_util import count_jsonl_items, read_jsonl_items_batch

            yield json.dumps({"type": "progress", "value": 10, "message": "正在查找文件..."})
            await asyncio.sleep(0)

            json_files = self._get_all_json_files()

            target_file = None
            target_metadata = None

            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("doc_id") == file_id:
                    target_file = file_path
                    target_metadata = metadata
                    break

            if not target_file or not target_metadata:
                yield json.dumps({"type": "error", "message": f"未找到文件ID为 '{file_id}' 的加载文档"})
                return

            yield json.dumps({
                "type": "metadata",
                "data": target_metadata
            })
            await asyncio.sleep(0)

            loading_info = target_metadata.get("loading", {})
            total = loading_info.get("total")
            if total is None:
                yield json.dumps({"type": "progress", "value": 20, "message": "正在统计文档数量..."})
                await asyncio.sleep(0)
                total = count_jsonl_items(target_file, item_type="document")

            yield json.dumps({"type": "progress", "value": 30, "message": f"找到文件，共 {total} 个文档，开始读取..."})
            await asyncio.sleep(0)

            batch_index = 0
            total_batches = (total + batch_size - 1) // batch_size

            while batch_index < total_batches:
                raw_documents = read_jsonl_items_batch(
                    target_file,
                    start_index=batch_index * batch_size,
                    batch_size=batch_size,
                    item_type="document"
                )

                documents = []
                for raw_doc in raw_documents:
                    if isinstance(raw_doc, dict):
                        content = raw_doc.get("content", "")
                        documents.append({
                            "document_id": raw_doc.get("id", ""),
                            "content": content,
                            "word_count": raw_doc.get("word_count", len(content) if content else 0),
                        })

                yield json.dumps({
                    "type": "document_batch",
                    "documents": documents,
                    "batch_index": batch_index,
                    "batch_size": len(documents),
                    "total": total
                })

                progress = 30 + int((batch_index + 1) / total_batches * 60)
                yield json.dumps({
                    "type": "progress",
                    "value": progress,
                    "message": f"已读取 {min((batch_index + 1) * batch_size, total)}/{total} 个文档..."
                })

                await asyncio.sleep(0)
                batch_index += 1

            yield json.dumps({
                "type": "done",
                "total": total
            })

            self.logger.info("流式读取文档详情完成 file_id=%s 文档数=%s", file_id, total)

        except Exception as e:
            self.logger.error("流式读取文档详情失败 错误=%s", e, exc_info=True)
            yield json.dumps({"type": "error", "message": str(e)})
