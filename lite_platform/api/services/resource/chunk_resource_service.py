"""
切块阶段资源服务
- ChunkStrategyService:  分块策略配置 CRUD
- ChunkedDocumentService: 已切块文档资源管理
"""

from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

import logging

from services.base_service import BaseService
from models.chunking_strategy import ChunkingStrategy
from schemas.datahub.configuration.req.chunking_strategy_req import (
    ChunkingStrategyCreate,
    ChunkingStrategyUpdate,
)
from schemas.datahub.configuration.resp.chunking_strategy_resp import ChunkingStrategyRead

logger = logging.getLogger(__name__)


class ChunkStrategyService(BaseService):
    """分块策略服务类"""

    def __init__(self, session: AsyncSession):
        """
        初始化服务

        Args:
            session: 数据库会话
        """
        super().__init__(session)

    async def get_chunk_strategies_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        """
        分页查询分块策略列表

        Args:
            page: 页码，从1开始
            page_size: 每页数量，默认20

        Returns:
            包含分块策略列表和分页信息的字典
        """
        try:
            offset = (page - 1) * page_size

            count_stmt = select(func.count()).select_from(ChunkingStrategy)
            count_stmt = self.filter_not_deleted(count_stmt, ChunkingStrategy)
            count_result = await self.session.execute(count_stmt)
            total = count_result.scalar() or 0

            stmt = select(ChunkingStrategy)
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)
            stmt = stmt.order_by(ChunkingStrategy.id).offset(offset).limit(page_size)
            result = await self.session.execute(stmt)
            chunk_strategies = result.scalars().all()

            items = [ChunkingStrategyRead.model_validate(cs) for cs in chunk_strategies]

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
            self.logger.error(f"分页查询分块策略失败: {str(e)}")
            raise

    async def create_chunk_strategy(
        self, chunk_strategy_data: ChunkingStrategyCreate
    ) -> Dict[str, Any]:
        """
        创建新的分块策略

        Args:
            chunk_strategy_data: 分块策略创建数据

        Returns:
            包含创建结果和数据的字典
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == chunk_strategy_data.strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                return {
                    "success": False,
                    "message": f"分块策略代码 '{chunk_strategy_data.strategy_code}' 已存在",
                }

            new_chunk_strategy = ChunkingStrategy(**chunk_strategy_data.model_dump())
            self.session.add(new_chunk_strategy)
            await self.session.commit()
            await self.session.refresh(new_chunk_strategy)

            return {
                "success": True,
                "message": "分块策略创建成功",
                "data": ChunkingStrategyRead.model_validate(new_chunk_strategy),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"创建分块策略失败: {str(e)}")
            raise

    async def update_chunk_strategy(
        self, strategy_code: str, chunk_strategy_data: ChunkingStrategyUpdate
    ) -> Dict[str, Any]:
        """
        更新分块策略

        Args:
            strategy_code: 分块策略代码（业务主键）
            chunk_strategy_data: 分块策略更新数据

        Returns:
            包含更新结果和数据的字典
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategy = result.scalar_one_or_none()

            if not chunk_strategy:
                return {
                    "success": False,
                    "message": f"分块策略 '{strategy_code}' 不存在",
                }

            update_data = chunk_strategy_data.model_dump(exclude_unset=True)
            update_data.pop("is_enable", None)
            for field, value in update_data.items():
                setattr(chunk_strategy, field, value)

            await self.session.commit()
            await self.session.refresh(chunk_strategy)

            return {
                "success": True,
                "message": "分块策略更新成功",
                "data": ChunkingStrategyRead.model_validate(chunk_strategy),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"更新分块策略失败: {str(e)}")
            raise

    async def toggle_enable_status(
        self, strategy_code: str, is_enable: bool
    ) -> Dict[str, Any]:
        """
        启用或禁用分块策略

        Args:
            strategy_code: 分块策略代码（业务主键）
            is_enable: 是否启用

        Returns:
            包含操作结果和数据的字典
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategy = result.scalar_one_or_none()

            if not chunk_strategy:
                return {
                    "success": False,
                    "message": f"分块策略 '{strategy_code}' 不存在",
                }

            chunk_strategy.is_enable = is_enable
            await self.session.commit()
            await self.session.refresh(chunk_strategy)

            status_text = "启用" if is_enable else "禁用"
            return {
                "success": True,
                "message": f"分块策略{status_text}成功",
                "data": ChunkingStrategyRead.model_validate(chunk_strategy),
            }
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"{'启用' if is_enable else '禁用'}分块策略失败: {str(e)}")
            raise

    @staticmethod
    def get_chunk_strategy_by_code_sync(
        db: Session, strategy_code: str
    ) -> Optional[ChunkingStrategy]:
        """
        根据 strategy_code 查询对应的切块策略内容（同步版本）

        Args:
            db: 同步数据库会话
            strategy_code: 切块策略代码

        Returns:
            Optional[ChunkingStrategy]: 切块策略对象，如果不存在则返回 None
        """
        try:
            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code == strategy_code
            )
            result = db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"查询切块策略失败: strategy_code={strategy_code}, 错误={str(e)}")
            raise

    async def get_chunk_strategies_by_codes(
        self, strategy_codes: List[str]
    ) -> Dict[str, Any]:
        """
        根据策略代码列表查询切块策略列表

        Args:
            strategy_codes: 策略代码列表

        Returns:
            包含切块策略列表的字典
        """
        try:
            if not strategy_codes:
                return {
                    "success": True,
                    "data": [],
                }

            stmt = select(ChunkingStrategy).where(
                ChunkingStrategy.strategy_code.in_(strategy_codes),
                ChunkingStrategy.is_enable == True,
            )
            stmt = self.filter_not_deleted(stmt, ChunkingStrategy)

            result = await self.session.execute(stmt)
            chunk_strategies = result.scalars().all()

            strategy_dict = {
                cs.strategy_code: ChunkingStrategyRead.model_validate(cs)
                for cs in chunk_strategies
            }

            items = [
                strategy_dict[code] for code in strategy_codes if code in strategy_dict
            ]

            return {
                "success": True,
                "data": items,
            }
        except Exception as e:
            self.logger.error(f"根据策略代码列表查询切块策略失败: strategy_codes={strategy_codes}, 错误={str(e)}")
            raise

    async def delete_chunkingstrategy(self, id: int) -> Dict[str, Any]:
        """软删除记录"""
        try:
            obj = await self.get_by_id(ChunkingStrategy, id, include_deleted=False)
            if not obj:
                return {"success": False, "message": "记录不存在"}
            await self.soft_delete(obj, self.session)
            return {"success": True, "message": "记录已删除"}
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"删除记录失败: {str(e)}")
            raise

    async def restore_chunkingstrategy(self, id: int) -> Dict[str, Any]:
        """恢复已删除的记录"""
        try:
            from sqlalchemy import and_
            stmt = select(ChunkingStrategy).where(
                and_(
                    ChunkingStrategy.id == id,
                    ChunkingStrategy.deleted_flag == True,
                )
            )
            result = await self.session.execute(stmt)
            obj = result.scalar_one_or_none()
            if not obj:
                return {"success": False, "message": "未找到已删除的记录"}
            await self.restore(obj, self.session)
            return {"success": True, "message": "记录已恢复"}
        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"恢复记录失败: {str(e)}")
            raise


from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

import logging
from schemas.datahub.pipeline.resp.chunked_document_resp import (
    ChunkedDocumentDetail,
    ChunkedDocumentListItem,
    ChunkedDocumentListResponse,
)
from schemas.datahub.pipeline.resp.pagination_resp import PaginationInfo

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
            from utils.runtime_paths_util import CHUNK_DIR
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
            from utils.datahub.file_util import read_jsonl_file
            return read_jsonl_file(file_path)
        except Exception as e:
            self.logger.error(f"加载文件失败: {file_path}, 错误: {str(e)}")
            return None

    def _load_metadata_only(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """只读取文件的 metadata（优化：只读第一行）"""
        try:
            from utils.datahub.file_util import read_jsonl_metadata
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
            from utils.datahub.file_util import count_jsonl_items, read_jsonl_items

            json_files = self._get_all_json_files()
            for file_path in json_files:
                # 先快速检查 metadata
                metadata = self._load_metadata_only(file_path)
                # 使用 id 字段匹配
                if metadata and metadata.get("id") == chunk_file_id:
                    # 读取完整数据，支持分页读取
                    raw_chunks = read_jsonl_items(
                        file_path, page=page, page_size=page_size, item_type="document"
                    )

                    # 转换数据结构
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
                                # 兼容旧格式
                                chunk_id = raw_chunk.get("chunk_id", "")
                                word_count = raw_chunk.get("word_count", len(content) if content else 0)
                                schema = raw_chunk.get("schema", {})

                            chunks.append({
                                "chunk_id": chunk_id,
                                "content": content,
                                "word_count": word_count,
                                "schema": schema,
                            })

                    # 统计总数
                    chunk_info = metadata.get("chunk", {})
                    total = chunk_info.get("total")
                    if total is None:
                        total = count_jsonl_items(file_path, item_type="document")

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
            for file_path in json_files:
                metadata = self._load_metadata_only(file_path)
                if metadata:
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
