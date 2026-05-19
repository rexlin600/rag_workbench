"""
文档加载服务 - 专注于文档加载
"""

import asyncio
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from src.core.config import LOAD_DIR
from src.core.logging import setup_logger
from src.schemas.pipeline.dto.document_structure_dto import LoadingDocumentItem, LoadingDocumentMetadata, LoadingInfo, LoadingMetadata
from src.services.configuration.document_loaders_service import DocumentLoaderService
from src.services.pipeline.engine.loaders.factory import LoaderFactory
from src.utils.parameter_utils import extract_default_values


class LoadingService:
    """文档加载服务"""

    def __init__(self):
        self.load_dir = LOAD_DIR
        self.load_dir.mkdir(parents=True, exist_ok=True)
        self.logger = setup_logger(__name__)

    # 使用通用的参数工具函数
    def _extract_defaults(self, parameters: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
        """
        从参数定义列表中提取默认值（使用通用工具函数）

        Args:
            parameters: 参数定义列表

        Returns:
            Dict[str, Any]: 包含参数名和默认值的字典
        """
        return extract_default_values(parameters)

    def load_document(
        self,
        file_path: str,
        loader_id: str,
        loader_params: Optional[Dict[str, Any]] = None,
        file_size: Optional[int] = None,
        file_extension: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        加载文档

        Args:
            file_path: 文件路径
            loader_id: 加载器ID（对应 document_loaders 表的 loader_code）
            loader_params: 加载器参数（可选），会覆盖配置中的默认参数
            file_size: 文件大小（字节），可选
            file_extension: 文件扩展名，可选
            db: 数据库会话（必须提供）

        Returns:
            Dict[str, Any]: 加载结果，包含保存的文件路径和文档信息
        """
        start_time = time.time()

        # 1. 获取指定加载器配置（从数据库读取）
        loader = DocumentLoaderService.get_document_loader_by_code_sync(db, loader_id)
        default_params = self._extract_defaults(loader.parameters)

        # 从 LoaderFactory 获取支持的文件类型
        file_types = []
        loader_cls = LoaderFactory.get_loader_class(loader_id)
        if loader_cls:
            try:
                # file_types() 是类方法，返回如 ['.pdf', '.txt']
                raw_types = loader_cls.file_types()
                # 统一处理扩展名格式：去掉点号并转为小写
                file_types = [ext.lstrip(".").lower() for ext in raw_types]
            except Exception as e:
                self.logger.warning(f"无法获取加载器 {loader_id} 的文件类型: {str(e)}")

        # 构建扩展名到文件类型的映射（用于文件类型推断）
        # 这里使用扩展名本身作为类型标识
        extension_to_file_type_map = {}
        for ext in file_types:
            # ext 已经是去掉点号并小写的格式
            extension_to_file_type_map[ext] = ext

        # 如果没有传入文件大小，尝试从文件获取
        if file_size is None:
            try:
                file_size = Path(file_path).stat().st_size
            except Exception as e:
                self.logger.warning(f"无法获取文件大小: {str(e)}")
                file_size = None

        self.logger.info(
            "[文档加载] 状态=开始 文件=%s 大小KB=%.1f 加载器=%s",
            Path(file_path).name, (file_size or 0) / 1024, loader_id,
        )

        loader_config = {
            "id": loader.loader_code,
            "name": loader.display_name,
            "file_types": file_types,
            "params": default_params,
            "enable": loader.is_enable,
            "class_path": loader.class_path,
            # 添加扩展名到文件类型的映射，用于文件类型推断
            "extension_to_file_type_map": extension_to_file_type_map,
        }

        # 2. 创建加载器实例
        loader = LoaderFactory.create(loader_id, loader_config)

        # 3. 加载文档（传递加载器参数）
        documents = loader.load(file_path, **(loader_params or {}))

        # 4. 生成 doc_id 和 metadata_id
        doc_id = str(uuid.uuid4()).replace("-", "")  # 原始文件ID
        metadata_id = str(uuid.uuid4()).replace("-", "")  # metadata的唯一主键ID

        file_name = Path(file_path).stem
        # 移除文件名中的特殊字符，只保留字母、数字、下划线和连字符
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # 文件名格式：{文件名称}_{加载器}_{时间戳}.jsonl
        output_filename = f"{safe_file_name}_{loader_id}_{timestamp}.jsonl"
        output_path = self.load_dir / output_filename

        # 5. 计算总耗时（从开始加载到保存JSON之前）
        end_time = time.time()
        load_duration = round(end_time - start_time, 2)
        _total_chars = sum(len(d.content if hasattr(d, "content") else str(d)) for d in documents)
        self.logger.info(
            "[文档加载] 状态=完成 文件=%s 加载器=%s 文档数=%d 总字符数=%d 耗时秒=%.3f",
            Path(file_path).name, loader_id, len(documents), _total_chars, load_duration,
        )

        # 6. 获取文件扩展名（用于metadata）
        file_ext = Path(file_path).suffix.lower().lstrip(".")
        if not file_ext and file_extension:
            file_ext = file_extension.lstrip(".").lower()

        # 7. 构建保存的数据结构 - 使用 Pydantic 模型
        # 合并默认参数和传入参数（传入参数优先）
        final_loader_params = {**(default_params or {}), **(loader_params or {})}

        # 构建 LoadingInfo
        loading_info = LoadingInfo(
            loading_code=loader_id,
            loading_name=loader.name,
            loading_params=final_loader_params,
            loading_duration=load_duration,
            total=len(documents),
        )

        # 获取文件扩展名（用于metadata）
        file_ext = Path(file_path).suffix.lower().lstrip(".")
        if not file_ext and file_extension:
            file_ext = file_extension.lstrip(".").lower()

        # 构建 LoadingMetadata（包含原始文件路径）
        result_metadata = LoadingMetadata(
            id=metadata_id,
            doc_id=doc_id,
            doc_name=output_filename,  # 使用生成的输出文件名作为文档名称
            doc_category=file_ext,  # 使用文件扩展名作为类型
            doc_size=file_size,
            timestamp=datetime.now().isoformat(),
            source_type="loading",
            loading=loading_info,
            original_file_path=str(file_path),  # 保存原始文件路径，用于切块时提取 schema
        )

        # 7. 构建 document 项列表 - 使用 Pydantic 模型
        # document_id 格式：{id}_{从1自增}
        documents_list = []
        for idx, doc in enumerate(documents, start=1):
            content = doc.content if hasattr(doc, 'content') else str(doc)
            word_count = len(content) if content else 0

            # 构建 metadata 子对象
            document_metadata = LoadingDocumentMetadata(
                document_id=f"{metadata_id}_{idx}",
                word_count=word_count,
            )

            # 构建 LoadingDocumentItem
            document_item = LoadingDocumentItem(
                content=content,
                metadata=document_metadata.model_dump(),
            )
            documents_list.append(document_item.model_dump())

        # 8. 保存为 JSONL 格式文件
        from src.utils.file_utils import write_jsonl_file

        # 使用 JSONL 格式写入（将 Pydantic 模型转换为字典）
        write_jsonl_file(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items=documents_list,
            item_type="document"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_metadata.model_dump(),
            "documents": documents_list,
        }

    async def load_document_stream(
        self,
        file_path: str,
        loader_id: str,
        loader_params: Optional[Dict[str, Any]] = None,
        file_size: Optional[int] = None,
        file_extension: Optional[str] = None,
        db: Optional[Session] = None,
        batch_size: int = 10,
        progress_callback: Optional[Callable[[int, str], str]] = None,
    ) -> AsyncGenerator[str, None]:
        """
        流式加载文档（异步生成器）

        Args:
            file_path: 文件路径
            loader_id: 加载器ID
            loader_params: 加载器参数
            file_size: 文件大小
            file_extension: 文件扩展名
            db: 数据库会话
            batch_size: 每批返回的文档数量
            progress_callback: 进度回调函数 (value, message) -> json_string

        Yields:
            str: JSON 格式的 SSE 事件
                - {"type": "progress", "value": int, "message": str}
                - {"type": "document_batch", "documents": list, "batch_index": int}
                - {"type": "done", "metadata": dict, "total_documents": int}
                - {"type": "error", "message": str}
        """
        import json

        def yield_progress(value: int, message: str):
            """发送进度更新"""
            if progress_callback:
                return progress_callback(value, message)
            return json.dumps({"type": "progress", "value": value, "message": message})

        try:
            if db is None:
                yield json.dumps({"type": "error", "message": "数据库会话未提供"})
                return

            start_time = time.time()

            # 1. 获取加载器配置
            yield yield_progress(5, "加载加载器配置...")
            await asyncio.sleep(0)  # 让出控制权

            loader = DocumentLoaderService.get_document_loader_by_code_sync(db, loader_id)
            default_params = self._extract_defaults(loader.parameters)

            # 获取文件类型
            file_types = []
            loader_cls = LoaderFactory.get_loader_class(loader_id)
            if loader_cls:
                try:
                    raw_types = loader_cls.file_types()
                    file_types = [ext.lstrip(".").lower() for ext in raw_types]
                except Exception as e:
                    self.logger.warning(f"无法获取加载器 {loader_id} 的文件类型: {str(e)}")

            extension_to_file_type_map = {}
            for ext in file_types:
                extension_to_file_type_map[ext] = ext

            # 获取文件大小
            if file_size is None:
                try:
                    file_size = Path(file_path).stat().st_size
                except Exception as e:
                    self.logger.warning(f"无法获取文件大小: {str(e)}")
                    file_size = None

            loader_config = {
                "id": loader.loader_code,
                "name": loader.display_name,
                "file_types": file_types,
                "params": default_params,
                "enable": loader.is_enable,
                "class_path": loader.class_path,
                "extension_to_file_type_map": extension_to_file_type_map,
            }

            # 2. 创建加载器实例
            yield yield_progress(10, "初始化加载器...")
            await asyncio.sleep(0)

            loader = LoaderFactory.create(loader_id, loader_config)

            # 3. 加载文档（同步操作，但在后台线程执行）
            yield yield_progress(20, "开始解析文档...")
            await asyncio.sleep(0)

            # 在线程池中执行耗时的文档加载操作
            loop = asyncio.get_event_loop()
            documents = await loop.run_in_executor(
                None,
                lambda: loader.load(file_path, **(loader_params or {}))
            )

            total_docs = len(documents)
            yield yield_progress(50, f"已解析 {total_docs} 个文档，正在处理...")

            # 4. 生成 ID 和文件名
            doc_id = str(uuid.uuid4()).replace("-", "")
            metadata_id = str(uuid.uuid4()).replace("-", "")

            file_name = Path(file_path).stem
            safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            output_filename = f"{safe_file_name}_{loader_id}_{timestamp}.jsonl"
            output_path = self.load_dir / output_filename

            # 获取文件扩展名
            file_ext = Path(file_path).suffix.lower().lstrip(".")
            if not file_ext and file_extension:
                file_ext = file_extension.lstrip(".").lower()

            # 合并参数
            final_loader_params = {**(default_params or {}), **(loader_params or {})}

            # 5. 分批处理和返回文档
            loading_info = LoadingInfo(
                loading_code=loader_id,
                loading_name=loader.name,
                loading_params=final_loader_params,
                loading_duration=0,  # 稍后更新
                total=total_docs,
            )

            result_metadata = LoadingMetadata(
                id=metadata_id,
                doc_id=doc_id,
                doc_name=output_filename,
                doc_category=file_ext,
                doc_size=file_size,
                timestamp=datetime.now().isoformat(),
                source_type="loading",
                loading=loading_info,
                original_file_path=str(file_path),
            )

            # 收集所有文档用于保存
            all_documents_list = []

            # 分批发送文档
            for i in range(0, total_docs, batch_size):
                batch = documents[i:i + batch_size]
                batch_documents = []

                for idx, doc in enumerate(batch, start=i + 1):
                    content = doc.content if hasattr(doc, 'content') else str(doc)
                    word_count = len(content) if content else 0

                    document_metadata = LoadingDocumentMetadata(
                        document_id=f"{metadata_id}_{idx}",
                        word_count=word_count,
                    )

                    document_item = LoadingDocumentItem(
                        content=content,
                        metadata=document_metadata.model_dump(),
                    )
                    batch_documents.append(document_item.model_dump())
                    all_documents_list.append(document_item.model_dump())

                # 发送文档批次
                batch_event = json.dumps({
                    "type": "document_batch",
                    "documents": batch_documents,
                    "batch_index": i // batch_size,
                    "batch_size": len(batch_documents),
                })
                yield batch_event

                # 更新进度
                progress = 50 + int((i + len(batch)) / total_docs * 40)  # 50% - 90%
                yield yield_progress(progress, f"已处理 {i + len(batch)}/{total_docs} 个文档...")

                await asyncio.sleep(0)  # 让出控制权

            # 6. 保存文件
            yield yield_progress(92, "正在保存文件...")
            await asyncio.sleep(0)

            from src.utils.file_utils import write_jsonl_file

            write_jsonl_file(
                file_path=output_path,
                metadata=result_metadata.model_dump(),
                items=all_documents_list,
                item_type="document"
            )

            # 7. 计算最终耗时
            end_time = time.time()
            load_duration = round(end_time - start_time, 2)

            # 更新 metadata 中的耗时
            result_metadata.loading.loading_duration = load_duration

            # 8. 发送完成事件
            done_event = json.dumps({
                "type": "done",
                "metadata": result_metadata.model_dump(),
                "total_documents": total_docs,
                "file_path": str(output_path),
                "load_duration": load_duration,
            })
            yield done_event

            self.logger.info(
                "[文档加载] 状态=流式完成 文件=%s 加载器=%s 文档数=%d 耗时秒=%.3f",
                output_filename, loader_id, total_docs, load_duration,
            )

        except Exception as e:
            self.logger.error(f"流式文档加载失败: {str(e)}", exc_info=True)
            yield json.dumps({"type": "error", "message": str(e)})
