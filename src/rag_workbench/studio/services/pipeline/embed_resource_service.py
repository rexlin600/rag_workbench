"""
嵌入文档服务层
提供嵌入文档的业务逻辑处理
"""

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

    async def get_embedded_documents_paginated(
        self, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        分页查询嵌入文档列表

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
                try:
                    metadata = self._load_metadata_only(file_path)
                    if not metadata:
                        self.logger.warning("无法读取文件 metadata 路径=%s", file_path)
                        continue

                    embedding = metadata.get("embedding", {})
                    if not isinstance(embedding, dict):
                        self.logger.warning("文件 metadata 中缺少 embedding 字段或格式不正确 路径=%s", file_path)
                        embedding = {}

                    try:
                        item_id = metadata.get("id", "")
                        doc_id = metadata.get("doc_id", "")
                        doc_name = metadata.get("doc_name", "")
                        provider_code = embedding.get("provider_code", "")
                        provider_name = embedding.get("provider_name", "")
                        embedding_model = embedding.get("embedding_model", "")
                        embedding_model_name = embedding.get("embedding_model_name", "")
                        timestamp = metadata.get("timestamp", "")

                        if not item_id or not doc_id or not doc_name:
                            self.logger.warning("文件缺少必填字段 路径=%s id=%s doc_id=%s doc_name=%s", file_path, item_id, doc_id, doc_name)
                            continue

                        if not provider_code or not embedding_model or not embedding_model_name:
                            self.logger.warning("文件缺少嵌入信息字段 路径=%s provider_code=%s embedding_model=%s", file_path, provider_code, embedding_model)
                            continue

                        item = EmbeddedDocumentListItem(
                            id=item_id,
                            doc_id=doc_id,
                            doc_name=doc_name,
                            doc_category=metadata.get("doc_category"),
                            doc_size=metadata.get("doc_size"),
                            timestamp=timestamp,
                            total=embedding.get("total", 0),
                            provider_code=provider_code,
                            provider_name=provider_name or provider_code,
                            embedding_model=embedding_model,
                            embedding_model_name=embedding_model_name,
                            embedding_duration=embedding.get("embedding_duration", 0.0),
                            embedding_params=embedding.get("embedding_params", {}),
                            file_path=str(file_path),
                            result_file_size=file_path.stat().st_size if file_path.exists() else 0,
                        )
                        items.append(item)
                    except Exception as validation_error:
                        self.logger.error("数据验证失败 路径=%s 错误=%s", file_path, validation_error, exc_info=True)
                        continue
                except Exception as e:
                    self.logger.error("处理文件失败 路径=%s 错误=%s", file_path, e)
                    continue

            total_pages = (total + page_size - 1) // page_size if total > 0 else 0

            try:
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
            except Exception as response_error:
                self.logger.error("构建响应失败 items_count=%s 错误=%s", len(items), response_error)
                return {
                    "success": True,
                    "data": {
                        "items": [item.model_dump() if hasattr(item, 'model_dump') else item for item in items],
                        "pagination": {
                            "page": page,
                            "page_size": page_size,
                            "total": total,
                            "total_pages": total_pages,
                        },
                    },
                }
        except Exception as e:
            self.logger.error("分页查询嵌入文档列表失败 错误=%s", e, exc_info=True)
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
            from rag_workbench.utils.datahub.file_util import read_jsonl_items

            json_files = self._get_all_json_files()

            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("id") == embed_file_id:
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

                    if metadata:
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
            return None
        except Exception as e:
            self.logger.error("查询嵌入文档详情失败 错误=%s", e)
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
            json_files = self._get_all_json_files()

            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    if metadata.get("id") == embed_file_id:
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
                "message": f"未找到嵌入文件ID为 '{embed_file_id}' 的文档",
            }
        except Exception as e:
            self.logger.error("删除嵌入文档失败 错误=%s", e)
            raise
