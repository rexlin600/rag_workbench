"""
加载阶段资源服务
- DocumentLoaderService: 加载器配置 CRUD
- LoadedDocumentService:  已加载文档资源管理
"""

from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

import logging

from services.base_service import BaseService
from models.document_loader import DocumentLoader
from schemas.datahub.configuration.req.document_loader_req import (
    DocumentLoaderCreate,
    DocumentLoaderUpdate,
)
from schemas.datahub.configuration.resp.document_loader_resp import DocumentLoaderRead

logger = logging.getLogger(__name__)


class DocumentLoaderService(BaseService):
    """文档加载器服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_document_loaders_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """
        分页查询文档加载器列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20

        Returns:
            包含文档加载器列表和分页信息的字典
        """
        try:
            from sqlalchemy import func

            offset = (page - 1) * page_size

            count_stmt = select(func.count()).select_from(DocumentLoader)
            count_stmt = self.filter_not_deleted(count_stmt, DocumentLoader)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            stmt = select(DocumentLoader)
            stmt = self.filter_not_deleted(stmt, DocumentLoader)
            stmt = stmt.order_by(DocumentLoader.loader_code).offset(offset).limit(page_size)
            result = await self.session.execute(stmt)
            loaders = result.scalars().all()

            items = [DocumentLoaderRead.model_validate(loader) for loader in loaders]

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
            self.logger.error(f"分页查询文档加载器失败: {str(e)}")
            raise

    async def get_document_loaders_grouped_by_file_type(self) -> Dict[str, Any]:
        """
        查询文档加载器列表，按照 support_file_type 分组
        (从 Factory 获取支持的文件类型)

        Returns:
            包含按文件类型分组的加载器列表的字典
        """
        try:
            from services.pipeline.engine.loaders.factory import LoaderFactory

            stmt = select(DocumentLoader).order_by(DocumentLoader.id)
            result = await self.session.execute(stmt)
            loaders = result.scalars().all()

            all_file_types = set()
            loader_to_types = {}
            for loader in loaders:
                if LoaderFactory.is_registered(loader.loader_code):
                    loader_cls = LoaderFactory.get_loader_class(loader.loader_code)
                    if loader_cls and hasattr(loader_cls, 'file_types'):
                        try:
                            file_types = loader_cls.file_types() if callable(loader_cls.file_types) else loader_cls.file_types
                            loader_to_types[loader.id] = file_types
                            for ft in file_types:
                                all_file_types.add(ft)
                        except Exception as e:
                            self.logger.warning(f"获取加载器 {loader.loader_code} 的文件类型失败: {str(e)}")
                            continue

            sorted_file_types = sorted(all_file_types)

            grouped_loaders: Dict[str, List[Dict[str, Any]]] = {}
            for file_type in sorted_file_types:
                grouped_loaders[file_type] = []

            for loader in loaders:
                if loader.id in loader_to_types:
                    enriched_data = DocumentLoaderRead.model_validate(loader)
                    loader_dict = enriched_data.model_dump()

                    for file_type in loader_to_types[loader.id]:
                        if file_type in grouped_loaders:
                            if not any(l.get("id") == loader_dict.get("id") for l in grouped_loaders[file_type]):
                                grouped_loaders[file_type].append(loader_dict)

            result_list = [
                {
                    "file_type": file_type,
                    "loaders": loaders_list,
                }
                for file_type, loaders_list in grouped_loaders.items()
            ]

            return {
                "success": True,
                "data": result_list,
            }
        except Exception as e:
            self.logger.error(f"查询文档加载器列表失败: {str(e)}")
            raise

    async def get_all_supported_file_types(self) -> Dict[str, Any]:
        """
        获取所有支持的文件类型
        (通过 Factory 遍历所有已注册的加载器类获取)

        Returns:
            包含文件类型列表的字典
        """
        try:
            from services.pipeline.engine.loaders.factory import LoaderFactory

            all_file_types = set()
            for loader_id in LoaderFactory.list_loaders():
                loader_cls = LoaderFactory.get_loader_class(loader_id)
                if loader_cls:
                    try:
                        for ft in loader_cls.file_types():
                            all_file_types.add(ft)
                    except Exception:
                        continue

            sorted_file_types = sorted(all_file_types)

            return {
                "success": True,
                "data": sorted_file_types,
            }
        except Exception as e:
            self.logger.error(f"获取支持的文件类型列表失败: {str(e)}")
            raise

    async def create_document_loader(
        self, loader_data: DocumentLoaderCreate
    ) -> Dict[str, Any]:
        """
        创建新的文档加载器

        Args:
            loader_data: 文档加载器创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            stmt = select(DocumentLoader).where(
                DocumentLoader.loader_code == loader_data.loader_code
            )
            stmt = self.filter_not_deleted(stmt, DocumentLoader)
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"文档加载器代码 '{loader_data.loader_code}' 已存在",
                }

            new_loader = DocumentLoader(**loader_data.model_dump())
            self.session.add(new_loader)
            await self.session.commit()
            await self.session.refresh(new_loader)

            return {
                "success": True,
                "message": "文档加载器创建成功",
                "data": DocumentLoaderRead.model_validate(new_loader),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"创建文档加载器失败: {str(e)}")
            raise

    async def update_document_loader(
        self, loader_code: str, loader_data: DocumentLoaderUpdate
    ) -> Dict[str, Any]:
        """
        更新文档加载器
        注意：不允许修改 is_enable 和 file_type_code

        Args:
            loader_code: 文档加载器代码（业务主键）
            loader_data: 文档加载器更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            loader = await self._get_loader_safe_async(self.session, loader_code)

            if not loader:
                return {
                    "success": False,
                    "message": f"文档加载器 '{loader_code}' 不存在",
                }

            update_data = loader_data.model_dump(exclude_unset=True)
            update_data.pop("is_enable", None)
            for field, value in update_data.items():
                setattr(loader, field, value)

            await self.session.commit()
            await self.session.refresh(loader)

            return {
                "success": True,
                "message": "文档加载器更新成功",
                "data": DocumentLoaderRead.model_validate(loader),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新文档加载器失败: {str(e)}")
            raise

    async def toggle_enable_status(
        self, loader_code: str, is_enable: bool
    ) -> Dict[str, Any]:
        """
        启用或禁用文档加载器

        Args:
            loader_code: 文档加载器代码（业务主键）
            is_enable: 是否启用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            loader = await self._get_loader_safe_async(self.session, loader_code)

            if not loader:
                return {
                    "success": False,
                    "message": f"文档加载器 '{loader_code}' 不存在",
                }

            loader.is_enable = is_enable
            await self.session.commit()
            await self.session.refresh(loader)

            status_text = "启用" if is_enable else "禁用"
            return {
                "success": True,
                "message": f"文档加载器{status_text}成功",
                "data": DocumentLoaderRead.model_validate(loader),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"{'启用' if is_enable else '禁用'}文档加载器失败: {str(e)}")
            raise

    @staticmethod
    async def _get_loader_safe_async(
        session: AsyncSession, loader_code: str
    ) -> Optional[DocumentLoader]:
        """
        安全地查询文档加载器（异步版本）
        优先返回启用的记录，否则返回最新的（按 id 降序）

        Args:
            session: 异步数据库会话
            loader_code: 加载器代码

        Returns:
            Optional[DocumentLoader]: 文档加载器对象，如果不存在则返回 None
        """
        stmt = select(DocumentLoader).where(
            DocumentLoader.loader_code == loader_code,
            DocumentLoader.is_enable == True
        ).order_by(DocumentLoader.id.desc())
        result = await session.execute(stmt)
        loader = result.scalars().first()

        if loader:
            return loader

        stmt = select(DocumentLoader).where(
            DocumentLoader.loader_code == loader_code
        ).order_by(DocumentLoader.id.desc())
        result = await session.execute(stmt)
        loader = result.scalars().first()

        return loader

    @staticmethod
    def get_document_loader_by_code_sync(
        db: Session, loader_code: str
    ) -> Optional[DocumentLoader]:
        """
        根据 loader_code 查询对应的加载器内容（同步版本）
        优先返回启用的记录，否则返回最新的（按 id 降序）

        Args:
            db: 同步数据库会话
            loader_code: 加载器代码

        Returns:
            Optional[DocumentLoader]: 文档加载器对象，如果不存在则返回 None
        """
        try:
            stmt = select(DocumentLoader).where(
                DocumentLoader.loader_code == loader_code,
                DocumentLoader.is_enable == True
            ).order_by(DocumentLoader.id.desc())
            result = db.execute(stmt)
            loader = result.scalars().first()

            if loader:
                return loader

            stmt = select(DocumentLoader).where(
                DocumentLoader.loader_code == loader_code
            ).order_by(DocumentLoader.id.desc())
            result = db.execute(stmt)
            loader = result.scalars().first()

            return loader
        except Exception as e:
            logger.error(f"查询文档加载器失败: loader_code={loader_code}, 错误={str(e)}")
            raise

    async def get_document_loader_by_code(self, loader_code: str) -> Dict[str, Any]:
        """
        根据加载器代码查询文档加载器

        Args:
            loader_code: 加载器代码（业务主键）

        Returns:
            包含加载器信息的字典
        """
        try:
            loader = await self._get_loader_safe_async(self.session, loader_code)

            if not loader:
                return {
                    "success": False,
                    "message": f"文档加载器 '{loader_code}' 不存在",
                }

            return {
                "success": True,
                "data": DocumentLoaderRead.model_validate(loader),
            }
        except Exception as e:
            self.logger.error(f"查询文档加载器失败: loader_code={loader_code}, 错误={str(e)}")
            raise

    async def get_document_loaders_by_file_extension(
        self, file_extension: str
    ) -> Dict[str, Any]:
        """
        根据文件扩展名查询文档加载器列表

        Args:
            file_extension: 文件扩展名（如 ".txt" 或 "txt"）

        Returns:
            包含加载器列表的字典
        """
        try:
            from services.pipeline.engine.loaders.factory import LoaderFactory

            matching_ids = LoaderFactory.get_loaders_for_extension(file_extension)

            if not matching_ids:
                return {
                    "success": True,
                    "data": [],
                }

            stmt = select(DocumentLoader)
            stmt = self.filter_not_deleted(stmt, DocumentLoader)
            stmt = stmt.where(DocumentLoader.is_enable == True).where(
                DocumentLoader.loader_code.in_(matching_ids)
            )
            result = await self.session.execute(stmt)
            loaders = result.scalars().all()

            items = [DocumentLoaderRead.model_validate(loader) for loader in loaders]

            id_to_item = {item.loader_code: item for item in items}
            sorted_items = [id_to_item[lid] for lid in matching_ids if lid in id_to_item]

            return {
                "success": True,
                "data": sorted_items,
            }
        except Exception as e:
            self.logger.error(f"根据文件扩展名查询文档加载器失败: file_extension={file_extension}, 错误={str(e)}")
            raise

    async def delete_documentloader(self, id: int) -> Dict[str, Any]:
        """
        软删除记录

        Args:
            id: 记录ID

        Returns:
            包含操作结果的字典
        """
        try:
            obj = await self.get_by_id(DocumentLoader, id, include_deleted=False)
            if not obj:
                return {
                    "success": False,
                    "message": "记录不存在",
                }
            await self.soft_delete(obj, self.session)
            return {
                "success": True,
                "message": "记录已删除",
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"删除记录失败: {str(e)}")
            raise

    async def restore_documentloader(self, id: int) -> Dict[str, Any]:
        """
        恢复已删除的记录

        Args:
            id: 记录ID

        Returns:
            包含操作结果和数据的字典
        """
        try:
            from sqlalchemy import and_
            stmt = select(DocumentLoader).where(
                and_(
                    DocumentLoader.id == id,
                    DocumentLoader.deleted_flag == True,
                )
            )
            result = await self.session.execute(stmt)
            obj = result.scalar_one_or_none()
            if not obj:
                return {
                    "success": False,
                    "message": "未找到已删除的记录",
                }
            await self.restore(obj, self.session)
            return {
                "success": True,
                "message": "记录已恢复",
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"恢复记录失败: {str(e)}")
            raise


import asyncio
import json
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

import logging
from schemas.datahub.pipeline.resp.loaded_document_resp import (
    LoadedDocumentDetail,
    LoadedDocumentListItem,
    LoadedDocumentListResponse,
)
from schemas.datahub.pipeline.resp.pagination_resp import PaginationInfo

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
            from utils.runtime_paths_util import LOAD_DIR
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
            from utils.datahub.file_util import read_jsonl_file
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
            from utils.datahub.file_util import read_jsonl_metadata
            return read_jsonl_metadata(file_path)
        except Exception as e:
            self.logger.error(f"读取 metadata 失败: {file_path}, 错误: {str(e)}")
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
            self.logger.error(f"分页查询加载文档列表失败: {str(e)}")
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
            from utils.datahub.file_util import count_jsonl_items, read_jsonl_items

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
                            doc_metadata = raw_doc.get("metadata", {})
                            if isinstance(doc_metadata, dict):
                                document_id = doc_metadata.get("document_id", "")
                                word_count = doc_metadata.get("word_count", len(content) if content else 0)
                            else:
                                # 兼容旧格式
                                document_id = raw_doc.get("document_id", "")
                                word_count = raw_doc.get("word_count", len(content) if content else 0)

                            documents.append({
                                "document_id": document_id,
                                "content": content,
                                "word_count": word_count,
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
            self.logger.error(f"查询加载文档详情失败: {str(e)}")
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
                            file_path.unlink()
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
                "message": f"未找到文件ID为 '{file_id}' 的加载文档",
            }
        except Exception as e:
            self.logger.error(f"删除加载文档失败: {str(e)}")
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
            from utils.datahub.file_util import count_jsonl_items, read_jsonl_items_batch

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
                        doc_metadata = raw_doc.get("metadata", {})
                        if isinstance(doc_metadata, dict):
                            document_id = doc_metadata.get("document_id", "")
                            word_count = doc_metadata.get("word_count", len(content) if content else 0)
                        else:
                            document_id = raw_doc.get("document_id", "")
                            word_count = raw_doc.get("word_count", len(content) if content else 0)

                        documents.append({
                            "document_id": document_id,
                            "content": content,
                            "word_count": word_count,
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

            self.logger.info(f"流式读取文档详情完成: {file_id}, 文档数: {total}")

        except Exception as e:
            self.logger.error(f"流式读取文档详情失败: {str(e)}", exc_info=True)
            yield json.dumps({"type": "error", "message": str(e)})
