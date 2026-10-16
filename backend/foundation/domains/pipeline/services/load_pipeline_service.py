"""
文档加载服务 - 专注于文档加载

目录事实源（阶段 2 · 目录表退役）：加载器默认参数 / 展示名取自
``LoaderFactory`` 代码目录（catalog / default_parameters / metadata），
不再回读 kb_document_loaders 目录表。
"""

import asyncio
import logging
import re
import time
import uuid
from collections.abc import AsyncGenerator, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from foundation.domains.pipeline.schemas.dto.load_structure_dto import (
    LoadingInfo,
    LoadingMetadata,
)
from foundation.engine.processing.loader.factory import LoaderFactory
from foundation.engine.processing.structured import extract_record_from_metadata
from foundation.utils.identity_util import content_hash_of_texts, derive_doc_id

logger = logging.getLogger(__name__)


class LoadDocumentService:
    """文档加载服务"""

    def __init__(self, load_dir: Path | None = None):
        """
        初始化加载服务

        Args:
            load_dir: 加载文件输出目录，默认从 app.core.config 读取 LOAD_DIR
        """
        if load_dir is None:
            from foundation.utils.runtime_paths_util import LOAD_DIR
            load_dir = LOAD_DIR
        self.load_dir = Path(load_dir)
        self.load_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger

    @staticmethod
    def _serialize_loaded_item(doc: Any, item_id: str) -> dict[str, Any]:
        """落盘一条加载结果；结构化文档额外保留 record。"""
        content = doc.content if hasattr(doc, "content") else str(doc)
        item: dict[str, Any] = {
            "id": item_id,
            "content": content,
            "word_count": len(content) if content else 0,
        }
        record = extract_record_from_metadata(getattr(doc, "metadata", None))
        if record:
            item["record"] = record
        return item

    def _resolve_loader_catalog(self, loader_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """
        解析加载器目录元数据与默认参数（代码目录，替代旧目录表回读）

        Args:
            loader_id: 加载器ID

        Returns:
            Tuple[Dict, Dict]: (目录元数据, 默认参数)

        Raises:
            ValueError: 加载器码未注册（旧链路查表为 None 后 AttributeError 崩溃，
                此处显式报错并给出清晰文案）
        """
        metadata = LoaderFactory.metadata(loader_id)
        if metadata is None:
            raise ValueError(
                f"加载器 '{loader_id}' 未在 LoaderFactory 注册"
                f"（目录事实源为代码注册表，可用加载器见 LoaderFactory.catalog()）"
            )
        default_params = LoaderFactory.default_parameters(loader_id)
        return metadata, default_params

    def load_document(
        self,
        file_path: str,
        loader_id: str,
        loader_params: dict[str, Any] | None = None,
        file_size: int | None = None,
        file_extension: str | None = None,
        db: Session | None = None,
    ) -> dict[str, Any]:
        """
        加载文档

        Args:
            file_path: 文件路径
            loader_id: 加载器ID（LoaderFactory 注册码，即旧目录表 loader_code）
            loader_params: 加载器参数（可选），会覆盖目录中的默认参数
            file_size: 文件大小（字节），可选
            file_extension: 文件扩展名，可选
            db: 数据库会话（必须提供）

        Returns:
            Dict[str, Any]: 加载结果，包含保存的文件路径和文档信息
        """
        start_time = time.time()

        loader_meta, default_params = self._resolve_loader_catalog(loader_id)

        file_types = []
        loader_cls = LoaderFactory.get_loader_class(loader_id)
        if loader_cls:
            try:
                raw_types = loader_cls.file_types()
                file_types = [ext.lstrip(".").lower() for ext in raw_types]
            except Exception as e:
                self.logger.warning("无法获取加载器 %s 的文件类型, 错误=%s", loader_id, str(e))

        extension_to_file_type_map = {ext: ext for ext in file_types}

        if file_size is None:
            try:
                file_size = Path(file_path).stat().st_size
            except Exception as e:
                self.logger.warning("无法获取文件大小, 错误=%s", str(e))
                file_size = None

        self.logger.info(
            "[文档加载] 状态=开始 文件=%s 大小KB=%.1f 加载器=%s",
            Path(file_path).name, (file_size or 0) / 1024, loader_id,
        )

        loader_config = {
            "id": loader_id,
            "name": loader_meta["display_name"],
            "file_types": file_types,
            "params": default_params,
            "enable": True,
            "class_path": loader_meta.get("class_path"),
            "extension_to_file_type_map": extension_to_file_type_map,
        }

        loader_instance = LoaderFactory.create(loader_id, loader_config)
        documents = loader_instance.load(file_path, **(loader_params or {}))

        # 稳定文档身份：同源文件跨导入同 doc_id（P0-16；改名=新文档）
        doc_id = derive_doc_id(file_path)
        metadata_id = str(uuid.uuid4()).replace("-", "")

        file_name = Path(file_path).stem
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_filename = f"{safe_file_name}_{loader_id}_{timestamp}.jsonl"
        output_path = self.load_dir / output_filename

        end_time = time.time()
        load_duration = round(end_time - start_time, 2)
        _total_chars = sum(len(d.content if hasattr(d, "content") else str(d)) for d in documents)
        self.logger.info(
            "[文档加载] 状态=完成 文件=%s 加载器=%s 文档数=%d 总字符数=%d 耗时秒=%.3f",
            Path(file_path).name, loader_id, len(documents), _total_chars, load_duration,
        )

        file_ext = Path(file_path).suffix.lower().lstrip(".")
        if not file_ext and file_extension:
            file_ext = file_extension.lstrip(".").lower()

        final_loader_params = {**(default_params or {}), **(loader_params or {})}

        loading_info = LoadingInfo(
            loading_code=loader_id,
            loading_name=loader_instance.name,
            loading_params=final_loader_params,
            loading_duration=load_duration,
            total=len(documents),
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
            content_hash=content_hash_of_texts(
                (d.content if hasattr(d, "content") else str(d)) for d in documents
            ),
        )

        documents_list = []
        for idx, doc in enumerate(documents, start=1):
            documents_list.append(self._serialize_loaded_item(doc, f"{metadata_id}_{idx}"))

        from foundation.utils.datahub.file_util import write_jsonl_file

        write_jsonl_file(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items=documents_list,
            item_type="document"
        )

        from foundation.domains.pipeline.services.artifact_registry_service import (
            register_artifact_safely,
        )
        register_artifact_safely(db, "load", result_metadata.model_dump(), output_path)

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
        loader_params: dict[str, Any] | None = None,
        file_size: int | None = None,
        file_extension: str | None = None,
        db: Session | None = None,
        batch_size: int = 10,
        progress_callback: Callable[[int, str], str] | None = None,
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
            progress_callback: 进度回调函数

        Yields:
            str: JSON 格式的 SSE 事件
        """
        import json

        def yield_progress(value: int, message: str):
            if progress_callback:
                return progress_callback(value, message)
            return json.dumps({"type": "progress", "value": value, "message": message})

        try:
            if db is None:
                yield json.dumps({"type": "error", "message": "数据库会话未提供"})
                return

            start_time = time.time()

            yield yield_progress(5, "加载加载器配置...")
            await asyncio.sleep(0)

            loader_meta, default_params = self._resolve_loader_catalog(loader_id)

            file_types = []
            loader_cls = LoaderFactory.get_loader_class(loader_id)
            if loader_cls:
                try:
                    raw_types = loader_cls.file_types()
                    file_types = [ext.lstrip(".").lower() for ext in raw_types]
                except Exception as e:
                    self.logger.warning("无法获取加载器 %s 的文件类型, 错误=%s", loader_id, str(e))

            extension_to_file_type_map = {ext: ext for ext in file_types}

            if file_size is None:
                try:
                    file_size = Path(file_path).stat().st_size
                except Exception as e:
                    self.logger.warning("无法获取文件大小, 错误=%s", str(e))
                    file_size = None

            loader_config = {
                "id": loader_id,
                "name": loader_meta["display_name"],
                "file_types": file_types,
                "params": default_params,
                "enable": True,
                "class_path": loader_meta.get("class_path"),
                "extension_to_file_type_map": extension_to_file_type_map,
            }

            yield yield_progress(10, "初始化加载器...")
            await asyncio.sleep(0)

            loader_instance = LoaderFactory.create(loader_id, loader_config)

            yield yield_progress(20, "开始解析文档...")
            await asyncio.sleep(0)

            loop = asyncio.get_running_loop()
            documents = await loop.run_in_executor(
                None,
                lambda: loader_instance.load(file_path, **(loader_params or {}))
            )

            total_docs = len(documents)
            yield yield_progress(50, f"已解析 {total_docs} 个文档，正在处理...")

            doc_id = derive_doc_id(file_path)
            metadata_id = str(uuid.uuid4()).replace("-", "")

            file_name = Path(file_path).stem
            safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            output_filename = f"{safe_file_name}_{loader_id}_{timestamp}.jsonl"
            output_path = self.load_dir / output_filename

            file_ext = Path(file_path).suffix.lower().lstrip(".")
            if not file_ext and file_extension:
                file_ext = file_extension.lstrip(".").lower()

            final_loader_params = {**(default_params or {}), **(loader_params or {})}

            loading_info = LoadingInfo(
                loading_code=loader_id,
                loading_name=loader_instance.name,
                loading_params=final_loader_params,
                loading_duration=0,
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
                content_hash=content_hash_of_texts(
                    (d.content if hasattr(d, "content") else str(d)) for d in documents
                ),
            )

            all_documents_list = []

            for i in range(0, total_docs, batch_size):
                batch = documents[i:i + batch_size]
                batch_documents = []

                for idx, doc in enumerate(batch, start=i + 1):
                    item = self._serialize_loaded_item(doc, f"{metadata_id}_{idx}")
                    batch_documents.append(item)
                    all_documents_list.append(item)

                batch_event = json.dumps({
                    "type": "document_batch",
                    "documents": batch_documents,
                    "batch_index": i // batch_size,
                    "batch_size": len(batch_documents),
                })
                yield batch_event

                progress = 50 + int((i + len(batch)) / total_docs * 40)
                yield yield_progress(progress, f"已处理 {i + len(batch)}/{total_docs} 个文档...")

                await asyncio.sleep(0)

            yield yield_progress(92, "正在保存文件...")
            await asyncio.sleep(0)

            from foundation.utils.datahub.file_util import write_jsonl_file

            write_jsonl_file(
                file_path=output_path,
                metadata=result_metadata.model_dump(),
                items=all_documents_list,
                item_type="document"
            )

            end_time = time.time()
            load_duration = round(end_time - start_time, 2)

            result_metadata.loading.loading_duration = load_duration

            from foundation.domains.pipeline.services.artifact_registry_service import (
                register_artifact_safely,
            )
            register_artifact_safely(db, "load", result_metadata.model_dump(), output_path)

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
            self.logger.error("流式文档加载失败, 错误=%s", str(e), exc_info=True)
            yield json.dumps({"type": "error", "message": str(e)})
