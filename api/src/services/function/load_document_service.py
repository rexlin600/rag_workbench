"""
文档加载服务 - 专注于文档加载
"""

import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from src.core.config import LOAD_DIR
from src.core.logger import setup_logger
from src.schemas.document_structure import (
    LoadingDocumentItem,
    LoadingDocumentMetadata,
    LoadingInfo,
    LoadingMetadata,
)
from src.services.config.document_loaders_service import DocumentLoaderService
from src.services.function.loaders import LoaderFactory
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
        self.logger.info(f"开始加载文档: file_path={file_path}, loader_id={loader_id}")

        # 1. 获取指定加载器配置（从数据库读取）
        loader = DocumentLoaderService.get_document_loader_by_code_sync(db, loader_id)
        self.logger.info(
            f"获取加载器配置: loader_code={loader.loader_code}, name={loader.display_name}"
        )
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
        self.logger.info(f"创建加载器实例: loader_id={loader_id}")

        # 3. 加载文档（传递加载器参数）
        documents = loader.load(file_path, **(loader_params or {}))
        self.logger.info(f"文档加载完成: 文档数量={len(documents)}")

        # 3.5 ⭐ Schema 抽取集成（获取文件扩展名需要在生成 doc_id 之前）
        # 先获取文件扩展名
        file_ext_temp = Path(file_path).suffix.lower().lstrip(".")
        if not file_ext_temp and file_extension:
            file_ext_temp = file_extension.lstrip(".").lower()

        # 生成 doc_id
        doc_id = str(uuid.uuid4()).replace("-", "")  # 原始文件ID

        # 尝试抽取 Schema（仅对结构化/半结构化文档）
        extracted_schema = None
        STRUCTURED_TYPES = {"csv", "tsv", "xlsx", "xls", "json", "jsonl", "parquet"}
        SEMI_STRUCTURED_TYPES = {"md", "markdown", "html", "xml", "rst", "yaml", "yml"}

        if file_ext_temp and file_ext_temp in (STRUCTURED_TYPES | SEMI_STRUCTURED_TYPES):
            try:
                from src.services.function.schema_extraction.schema_extraction_service import (
                    SchemaExtractionService,
                )

                schema_service = SchemaExtractionService()
                extracted_schema = schema_service.extract(
                    file_path=file_path,
                    file_type=file_ext_temp,
                    sample_rows=100,  # 可配置
                )
                self.logger.info(f"Schema 抽取成功: doc_id={doc_id}, fields={len(extracted_schema.get('fields', []))}")
            except Exception as e:
                self.logger.warning(f"Schema 抽取失败（不影响主流程）: {str(e)}")

        # 4. 生成metadata的id（UUID，去掉横线）
        # doc_id 已在上面生成（用于 Schema 关联）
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
        load_duration = round(end_time - start_time, 2)  # 保留2位小数

        # 6. 构建保存的数据结构 - 使用 Pydantic 模型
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

        # 构建 LoadingMetadata（包含 Schema）
        result_metadata = LoadingMetadata(
            id=metadata_id,
            doc_id=doc_id,
            doc_name=output_filename,  # 使用生成的输出文件名作为文档名称
            doc_category=file_ext,  # 使用文件扩展名作为类型
            doc_size=file_size,
            timestamp=datetime.now().isoformat(),
            source_type="loading",
            loading=loading_info,
            schema=extracted_schema,  # ⭐ 添加抽取的 Schema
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

        self.logger.info(
            f"文档处理完成: id={metadata_id}, doc_id={doc_id}, output_path={output_path}, "
            f"耗时={load_duration}秒"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_metadata.model_dump(),
            "documents": documents_list,
        }
