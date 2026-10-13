"""
已加载文档服务层

列表/详情/删除以产物登记表（studio_pipeline_artifacts）为数据源；
登记表未命中的存量文件回退目录扫描，保证升级前产物仍可访问。
"""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.schemas.resp.load_resp import (
    LoadedDocumentDetail,
    LoadedDocumentListItem,
    LoadedDocumentListResponse,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo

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
        self._load_dir: Path | None = None

    @property
    def load_dir(self) -> Path:
        """懒加载文档目录"""
        if self._load_dir is None:
            from foundation.utils.runtime_paths_util import LOAD_DIR
            self._load_dir = LOAD_DIR
        return self._load_dir

    def _get_all_json_files(self) -> list[Path]:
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

    def _load_metadata_only(self, file_path: Path) -> dict[str, Any] | None:
        """
        只读取文件的 metadata（优化：只读第一行）

        Args:
            file_path: 文件路径

        Returns:
            Dict[str, Any]: metadata 字典，如果加载失败则返回 None
        """
        try:
            from foundation.utils.datahub.file_util import read_jsonl_metadata
            return read_jsonl_metadata(file_path)
        except Exception as e:
            self.logger.error("读取 metadata 失败 路径=%s 错误=%s", file_path, e)
            return None

    async def get_loaded_documents_paginated(
        self, page: int = 1, page_size: int = 20, search: str | None = None
    ) -> dict[str, Any]:
        """
        分页查询加载文档列表（数据源：产物登记表）

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20
            search: 搜索关键字，按文档名称过滤（大小写不敏感）

        Returns:
            包含文档列表和分页信息的字典
        """
        try:
            from foundation.domains.pipeline.services.artifact_registry_service import (
                with_registry,
            )

            def _query(registry):
                return self._list_from_registry_sync(registry, page, page_size, search)

            # 文件 I/O 与 DB 查询放线程池，避免阻塞 event loop
            return await asyncio.to_thread(with_registry, _query)
        except Exception as e:
            self.logger.error("分页查询加载文档列表失败 错误=%s", e)
            raise

    def _list_from_registry_sync(
        self, registry, page: int, page_size: int, search: str | None
    ) -> dict[str, Any]:
        """按登记表构建加载文档列表（同步）"""
        rows, total = registry.list_paginated("load", page, page_size, search)

        items = []
        for row in rows:
            items.append(
                LoadedDocumentListItem(
                    id=row.artifact_id,
                    doc_id=row.doc_id,
                    doc_name=row.doc_name or "",
                    doc_category=row.doc_category,
                    doc_size=row.doc_size,
                    timestamp=(row.metadata_json or {}).get("timestamp", ""),
                    loading_code=row.stage_code or "",
                    loading_name=row.stage_name or "",
                    loading_params=row.stage_params or {},
                    loading_duration=row.duration_seconds or 0.0,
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

    async def get_loaded_document_by_id(
        self, file_id: str, page: int = 1, page_size: int = 20
    ) -> dict[str, Any] | None:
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
            from foundation.domains.pipeline.services.artifact_registry_service import (
                with_registry,
            )
            from foundation.utils.datahub.file_util import (
                count_jsonl_items,
                read_jsonl_items,
            )

            def _resolve(registry):
                row = registry.find_latest_load_by_doc_id(file_id)
                return row.file_path if row else None

            file_path_str = await asyncio.to_thread(with_registry, _resolve)

            target_file: Path | None = None
            if file_path_str and Path(file_path_str).exists():
                target_file = Path(file_path_str)
            else:
                # 回退：登记表未命中时按目录扫描兜底
                for file_path in self._get_all_json_files():
                    metadata = self._load_metadata_only(file_path)
                    if metadata and metadata.get("doc_id") == file_id:
                        target_file = file_path
                        break

            if target_file is None:
                return None

            file_path = target_file
            metadata = self._load_metadata_only(file_path) or {}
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
        except Exception as e:
            self.logger.error("查询加载文档详情失败 错误=%s", e)
            raise

    async def delete_loaded_document(
        self, file_id: str, cascade: bool = False
    ) -> dict[str, Any]:
        """
        删除加载文档（登记表校验下游产物，cascade=True 时级联删除）

        Args:
            file_id: 文件ID（UUID，无横线）
            cascade: 是否级联删除下游切块/嵌入产物

        Returns:
            包含删除结果的字典
        """
        try:
            from foundation.domains.pipeline.services.artifact_registry_service import (
                with_registry,
            )

            def _delete(registry):
                return self._delete_with_registry_sync(registry, file_id, cascade)

            return await asyncio.to_thread(with_registry, _delete)
        except Exception as e:
            self.logger.error("删除加载文档失败 错误=%s", e)
            raise

    def _delete_with_registry_sync(self, registry, file_id: str, cascade: bool) -> dict[str, Any]:
        """登记表删除（同步）：命中则校验下游，未命中回退目录扫描"""
        row = registry.find_latest_load_by_doc_id(file_id)
        if row is None:
            return self._delete_by_scan(file_id)

        ok, message, cascade_deleted = registry.delete(row, cascade=cascade)
        result: dict[str, Any] = {"success": ok, "message": message}
        if cascade_deleted:
            result["cascade_deleted"] = cascade_deleted
        return result

    def _delete_by_scan(self, file_id: str) -> dict[str, Any]:
        """目录扫描兜底删除（登记表无该产物时的旧行为）"""
        try:
            from foundation.utils.datahub.file_util import delete_jsonl_file

            for file_path in self._get_all_json_files():
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("doc_id") == file_id:
                    try:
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
                            "message": f"删除文件失败: {e!s}",
                        }

            return {
                "success": False,
                "message": f"未找到文件ID为 '{file_id}' 的加载文档",
            }
        except Exception as e:
            self.logger.error("目录扫描删除加载文档失败 错误=%s", e)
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
            from foundation.utils.datahub.file_util import (
                count_jsonl_items,
                read_jsonl_items_batch,
            )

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
