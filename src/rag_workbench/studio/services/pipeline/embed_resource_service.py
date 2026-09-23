"""
嵌入文档服务层

列表/详情/删除以产物登记表（studio_pipeline_artifacts）为数据源；
嵌入为流水线末端阶段，无下游产物；登记表未命中时回退目录扫描。
"""

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.schemas.pipeline.resp.embed_resp import (
    EmbeddedDocumentListItem,
    EmbeddedDocumentListResponse,
)
from rag_workbench.schemas.pipeline.resp.pagination_resp import PaginationInfo

logger = logging.getLogger(__name__)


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
        # 懒加载 embed_dir，避免在模块导入时强依赖 app.core.config
        self._embed_dir: Optional[Path] = None

    @property
    def embed_dir(self) -> Path:
        """懒加载嵌入文件目录"""
        if self._embed_dir is None:
            from rag_workbench.utils.runtime_paths_util import EMBED_DIR
            self._embed_dir = EMBED_DIR
        return self._embed_dir

    def _get_all_json_files(self) -> List[Path]:
        """
        获取所有 JSONL 文件（按修改时间倒序）

        Returns:
            List[Path]: 文件路径列表
        """
        if not self.embed_dir.exists():
            return []

        json_files = [
            f for f in self.embed_dir.iterdir()
            if f.is_file() and f.suffix == ".jsonl"
        ]
        json_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return json_files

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

    async def get_embedded_documents_paginated(
        self, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        分页查询嵌入文档列表（数据源：产物登记表）

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20
            search: 搜索关键字，按文档名称过滤（大小写不敏感）

        Returns:
            包含文档列表和分页信息的字典
        """
        try:
            from rag_workbench.studio.services.pipeline.artifact_registry_service import (
                with_registry,
            )

            def _query(registry):
                return self._list_from_registry_sync(registry, page, page_size, search)

            # DB 查询放线程池，避免阻塞 event loop
            return await asyncio.to_thread(with_registry, _query)
        except Exception as e:
            self.logger.error("分页查询嵌入文档列表失败 错误=%s", e, exc_info=True)
            raise

    def _list_from_registry_sync(
        self, registry, page: int, page_size: int, search: Optional[str]
    ) -> Dict[str, Any]:
        """按登记表构建嵌入文档列表（同步）"""
        rows, total = registry.list_paginated("embed", page, page_size, search)

        items = []
        for row in rows:
            embedding_meta = (row.metadata_json or {}).get("embedding", {}) or {}
            provider_code = row.stage_code or ""
            items.append(
                EmbeddedDocumentListItem(
                    id=row.artifact_id,
                    doc_id=row.doc_id,
                    doc_name=row.doc_name or "",
                    doc_category=row.doc_category,
                    doc_size=row.doc_size,
                    timestamp=(row.metadata_json or {}).get("timestamp", ""),
                    total=row.item_count or 0,
                    provider_code=provider_code,
                    provider_name=embedding_meta.get("provider_name") or provider_code,
                    embedding_model=embedding_meta.get("embedding_model", ""),
                    embedding_model_name=row.stage_name or "",
                    embedding_duration=row.duration_seconds or 0.0,
                    embedding_params=row.stage_params or {},
                    file_path=row.file_path,
                    result_file_size=row.file_size or 0,
                        status=row.status or "completed",
                        job_id=row.job_id,
                        error_message=row.error_message,
                )
            )

        total_pages = (total + page_size - 1) // page_size if total > 0 else 0

        response = EmbeddedDocumentListResponse(
            items=items,
            pagination=PaginationInfo(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        )
        return {
            "success": True,
            "data": response.model_dump(),
        }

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
            from rag_workbench.studio.services.pipeline.artifact_registry_service import (
                with_registry,
            )
            from rag_workbench.utils.datahub.file_util import read_jsonl_items

            def _resolve(registry):
                row = registry.find_by_artifact_id(embed_file_id, stage="embed")
                return row.file_path if row else None

            target_file: Optional[Path] = None
            file_path_str = await asyncio.to_thread(with_registry, _resolve)
            if file_path_str and Path(file_path_str).exists():
                target_file = Path(file_path_str)
            else:
                # 回退：登记表未命中时按目录扫描兜底
                for file_path in self._get_all_json_files():
                    metadata = self._load_metadata_only(file_path)
                    if metadata and metadata.get("id") == embed_file_id:
                        target_file = file_path
                        break

            if target_file is None:
                return None

            file_path = target_file
            metadata = self._load_metadata_only(file_path) or {}
            raw_embeddings = read_jsonl_items(
                file_path, page=page, page_size=page_size, item_type="document"
            )

            embeddings = []
            for raw_embedding in raw_embeddings:
                if isinstance(raw_embedding, dict):
                    content = raw_embedding.get("content", "")
                    embedding_vector = raw_embedding.get("vector", [])
                    embedding_id = raw_embedding.get("id", "")
                    word_count = raw_embedding.get("word_count", len(content) if content else 0)
                    dim = raw_embedding.get("dimension", len(embedding_vector) if embedding_vector else 0)
                    item = {
                        "embedding_id": embedding_id,
                        "content": content,
                        "word_count": word_count,
                        "dimension": dim,
                        "token_count": raw_embedding.get("token_count"),
                        "chunk_level": raw_embedding.get("chunk_level"),
                        "parent_id": raw_embedding.get("parent_id"),
                        "ref_chunk_id": raw_embedding.get("ref_chunk_id"),
                        "vector": embedding_vector,
                    }
                    record = raw_embedding.get("record")
                    if isinstance(record, dict) and record:
                        item["record"] = record
                    embeddings.append(item)

            embedding_info = metadata.get("embedding", {})
            total = embedding_info.get("total")
            if total is None:
                from rag_workbench.utils.datahub.file_util import count_jsonl_items
                total = count_jsonl_items(file_path, item_type="document")

            return {
                "success": True,
                "data": {
                    "metadata": metadata,
                    "embeddings": embeddings,
                },
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": (total + page_size - 1) // page_size if total > 0 else 0,
                }
            }
        except Exception as e:
            self.logger.error("查询嵌入文档详情失败 错误=%s", e)
            raise

    async def delete_embedded_document(
        self, embed_file_id: str, cascade: bool = False
    ) -> Dict[str, Any]:
        """
        删除嵌入文档（登记表删除；嵌入为末端阶段，cascade 参数仅为接口对齐）

        Args:
            embed_file_id: 嵌入文件ID（UUID）
            cascade: 兼容参数，嵌入产物无下游，行为与 cascade=False 相同

        Returns:
            包含删除结果的字典
        """
        try:
            from rag_workbench.studio.services.pipeline.artifact_registry_service import (
                with_registry,
            )

            def _delete(registry):
                return self._delete_with_registry_sync(registry, embed_file_id)

            return await asyncio.to_thread(with_registry, _delete)
        except Exception as e:
            self.logger.error("删除嵌入文档失败 错误=%s", e)
            raise

    def _delete_with_registry_sync(self, registry, embed_file_id: str) -> Dict[str, Any]:
        """登记表删除（同步）：命中则删文件与登记行，未命中回退目录扫描"""
        row = registry.find_by_artifact_id(embed_file_id, stage="embed")
        if row is None:
            return self._delete_by_scan(embed_file_id)

        ok, message, _cascade_deleted = registry.delete(row, cascade=True)
        return {"success": ok, "message": message}

    def _delete_by_scan(self, embed_file_id: str) -> Dict[str, Any]:
        """目录扫描兜底删除（登记表无该产物时的旧行为）"""
        try:
            from rag_workbench.utils.datahub.file_util import delete_jsonl_file

            for file_path in self._get_all_json_files():
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("id") == embed_file_id:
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
                            "message": f"删除文件失败: {str(e)}",
                        }

            return {
                "success": False,
                "message": f"未找到嵌入文件ID为 '{embed_file_id}' 的文档",
            }
        except Exception as e:
            self.logger.error("目录扫描删除嵌入文档失败 错误=%s", e)
            raise
