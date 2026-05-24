"""
加载文档服务层
提供加载文档的业务逻辑处理
"""

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import LOAD_DIR
from src.core.logging import setup_logger
from src.schemas.pipeline.resp.loaded_document_resp import LoadedDocumentDetail, LoadedDocumentListItem, LoadedDocumentListResponse
from src.schemas.common.resp.pagination_resp import PaginationInfo

logger = setup_logger(__name__)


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
        self.load_dir = LOAD_DIR

    def _get_all_json_files(self) -> List[Path]:
        """
        获取所有 JSON/JSONL 文件（按修改时间倒序）

        Returns:
            List[Path]: 文件路径列表
        """
        if not self.load_dir.exists():
            return []

        # 支持 .json 和 .jsonl 文件（兼容旧格式）
        json_files = [
            f for f in self.load_dir.iterdir() 
            if f.is_file() and f.suffix == ".jsonl"
        ]
        # 按修改时间倒序排序（最新的在前）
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
            from src.utils.file_utils import read_jsonl_file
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
            from src.utils.file_utils import read_jsonl_metadata

            # 读取 JSONL 格式的 metadata（只读第一行）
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
            # 获取所有 JSON 文件
            json_files = self._get_all_json_files()

            # 按搜索关键字过滤（基于文件名 stem，大小写不敏感）
            if search:
                search_lower = search.lower()
                json_files = [f for f in json_files if search_lower in f.stem.lower()]

            total = len(json_files)

            # 计算偏移量
            offset = (page - 1) * page_size

            # 分页获取文件
            paginated_files = json_files[offset : offset + page_size]

            # 加载文件并转换为列表项（优化：只读取 metadata）
            items = []
            for file_path in paginated_files:
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    # 适配新的 metadata 结构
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

            # 计算总页数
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
            from src.utils.file_utils import count_jsonl_items, read_jsonl_items

            # 获取所有 JSON/JSONL 文件
            json_files = self._get_all_json_files()

            # 查找匹配的文件
            for file_path in json_files:
                # 先快速检查 metadata
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("doc_id") == file_id:
                    # 读取完整数据，支持分页读取
                    raw_documents = read_jsonl_items(
                        file_path, page=page, page_size=page_size, item_type="document"
                    )

                    # 转换数据结构：从嵌套的 metadata 结构转换为 Document 模型期望的扁平结构
                    documents = []
                    for raw_doc in raw_documents:
                        if isinstance(raw_doc, dict):
                            content = raw_doc.get("content", "")
                            doc_metadata = raw_doc.get("metadata", {})
                            if isinstance(doc_metadata, dict):
                                document_id = doc_metadata.get("document_id", "")
                                word_count = doc_metadata.get("word_count", len(content) if content else 0)
                            else:
                                # 兼容旧格式：如果 metadata 不是字典，尝试从顶层获取
                                document_id = raw_doc.get("document_id", "")
                                word_count = raw_doc.get("word_count", len(content) if content else 0)

                            documents.append({
                                "document_id": document_id,
                                "content": content,
                                "word_count": word_count,
                            })

                    # 统计总数（优先从 metadata 中获取，如果没有则统计行数）
                    loading_info = metadata.get("loading", {})
                    total = loading_info.get("total")
                    if total is None:
                        total = count_jsonl_items(file_path, item_type="document")

                    # 只读取 metadata（用于构建详情），避免加载完整文件
                    if metadata:
                        # 添加分页信息到响应中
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
            # 获取所有 JSON 文件
            json_files = self._get_all_json_files()

            # 查找匹配的文件
            for file_path in json_files:
                # 优化：只读取 metadata 检查 ID
                metadata = self._load_metadata_only(file_path)
                if metadata:
                    if metadata.get("doc_id") == file_id:
                        # 删除文件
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
            from src.utils.file_utils import count_jsonl_items, read_jsonl_items_batch

            # 发送进度：开始查找
            yield json.dumps({"type": "progress", "value": 10, "message": "正在查找文件..."})
            await asyncio.sleep(0)

            # 获取所有 JSON/JSONL 文件
            json_files = self._get_all_json_files()

            # 查找匹配的文件
            target_file = None
            target_metadata = None

            for file_path in json_files:
                # 先快速检查 metadata
                metadata = self._load_metadata_only(file_path)
                if metadata and metadata.get("doc_id") == file_id:
                    target_file = file_path
                    target_metadata = metadata
                    break

            if not target_file or not target_metadata:
                yield json.dumps({"type": "error", "message": f"未找到文件ID为 '{file_id}' 的加载文档"})
                return

            # 发送元数据
            yield json.dumps({
                "type": "metadata",
                "data": target_metadata
            })
            await asyncio.sleep(0)

            # 获取总文档数
            loading_info = target_metadata.get("loading", {})
            total = loading_info.get("total")
            if total is None:
                yield json.dumps({"type": "progress", "value": 20, "message": "正在统计文档数量..."})
                await asyncio.sleep(0)
                total = count_jsonl_items(target_file, item_type="document")

            # 发送进度：开始读取文档
            yield json.dumps({"type": "progress", "value": 30, "message": f"找到文件，共 {total} 个文档，开始读取..."})
            await asyncio.sleep(0)

            # 分批读取文档并返回
            batch_index = 0
            total_batches = (total + batch_size - 1) // batch_size

            while batch_index < total_batches:
                # 读取当前批次
                raw_documents = read_jsonl_items_batch(
                    target_file,
                    start_index=batch_index * batch_size,
                    batch_size=batch_size,
                    item_type="document"
                )

                # 转换数据结构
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

                # 发送文档批次
                yield json.dumps({
                    "type": "document_batch",
                    "documents": documents,
                    "batch_index": batch_index,
                    "batch_size": len(documents),
                    "total": total
                })

                # 更新进度
                progress = 30 + int((batch_index + 1) / total_batches * 60)  # 30% - 90%
                yield json.dumps({
                    "type": "progress",
                    "value": progress,
                    "message": f"已读取 {min((batch_index + 1) * batch_size, total)}/{total} 个文档..."
                })

                await asyncio.sleep(0)
                batch_index += 1

            # 发送完成事件
            yield json.dumps({
                "type": "done",
                "total": total
            })

            self.logger.info(f"流式读取文档详情完成: {file_id}, 文档数: {total}")

        except Exception as e:
            self.logger.error(f"流式读取文档详情失败: {str(e)}", exc_info=True)
            yield json.dumps({"type": "error", "message": str(e)})
