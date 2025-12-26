"""
文档加载服务 - 专注于文档加载
"""

import json
import re
import uuid
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Set
from sqlalchemy.orm import Session
from sqlalchemy import select

from src.core.config import LOAD_DIR
from src.models.document_loader import DocumentLoader
from src.models.file_type import FileType
from src.services.config.document_loaders_service import DocumentLoaderService
from src.services.function.loaders import LoaderFactory
from src.core.logger import setup_logger
from src.utils.parameter_utils import extract_default_values
from src.schemas.document_structure import (
    LoadingMetadata,
    LoadingInfo,
    LoadingDocumentItem,
    LoadingDocumentMetadata,
)

class LoadingService:
    """文档加载服务"""

    # 类级别的缓存：文件类型扩展名映射表
    # 所有实例共享同一个缓存，避免重复查询数据库
    _file_type_extension_map_cache: Optional[Dict[str, Set[str]]] = None

    def __init__(self):
        self.load_dir = LOAD_DIR
        self.load_dir.mkdir(parents=True, exist_ok=True)
        self.logger = setup_logger(__name__)

    @staticmethod
    def _build_file_type_extension_map(db: Session) -> Dict[str, Set[str]]:
        """
        从数据库动态构建文件类型扩展名映射表
        
        查询所有 file_types，构建 type_code -> extensions 的映射关系
        这样确保当数据库中的文件类型配置发生变化时，映射关系会自动更新
        
        Args:
            db: 数据库会话
            
        Returns:
            Dict[str, Set[str]]: 文件类型扩展名映射表，key 是 type_code，value 是该类型的所有扩展名集合
        """
        try:
            # 查询所有文件类型
            stmt = select(FileType)
            result = db.execute(stmt)
            file_types = result.scalars().all()
            
            # 构建映射表
            extension_map: Dict[str, Set[str]] = {}
            for file_type in file_types:
                # 统一处理扩展名格式：去掉点号并转为小写
                extensions = {
                    ext.lstrip(".").lower() 
                    for ext in file_type.extensions
                }
                extension_map[file_type.type_code.lower()] = extensions
            
            return extension_map
        except Exception as e:
            logger = setup_logger(__name__)
            logger.error(f"构建文件类型扩展名映射表失败: {str(e)}")
            # 如果查询失败，返回空字典
            return {}

    @classmethod
    def _get_file_type_extension_map(cls, db: Session) -> Dict[str, Set[str]]:
        """
        获取文件类型扩展名映射表（带类级别缓存）
        
        首次调用时从数据库查询并缓存，后续直接返回缓存结果
        所有实例共享同一个缓存，避免重复查询数据库
        
        Args:
            db: 数据库会话
            
        Returns:
            Dict[str, Set[str]]: 文件类型扩展名映射表
        """
        if cls._file_type_extension_map_cache is None:
            cls._file_type_extension_map_cache = cls._build_file_type_extension_map(db)
        return cls._file_type_extension_map_cache

    @classmethod
    def clear_file_type_extension_map_cache(cls) -> None:
        """
        清除文件类型扩展名映射表的缓存
        
        当数据库中的文件类型配置发生变化时，可以调用此方法清除缓存
        下次调用时会重新从数据库查询
        """
        cls._file_type_extension_map_cache = None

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

        # 获取文件类型扩展名映射表（从数据库动态获取）
        extension_map = self._get_file_type_extension_map(db)
        
        # 构建扩展名到文件类型代码的反向映射（用于文件类型推断）
        # 这允许 loader 根据扩展名推断文件类型，而不是硬编码
        extension_to_file_type_map = {}
        for file_type_code, extensions in extension_map.items():
            for ext in extensions:
                # 如果扩展名已存在，选择更具体的类型（可以通过优先级或保留第一个）
                # 这里简单处理：如果已存在，保留第一个（可以通过配置文件设置优先级）
                if ext not in extension_to_file_type_map:
                    extension_to_file_type_map[ext] = file_type_code
        
        # 查询数据库中所有使用该 loader_code 的加载器记录
        # 这样可以支持一个 loader 关联多个文件类型的情况（如 text_loader 可以处理 txt, yaml, markdown 等）
        loader_stmt = select(DocumentLoader).where(
            DocumentLoader.loader_code == loader_id,
            DocumentLoader.is_enable == True
        )
        loader_result = db.execute(loader_stmt)
        loader_records = loader_result.scalars().all()
        
        # 收集所有关联的文件类型代码
        associated_file_type_codes = set()
        for record in loader_records:
            associated_file_type_codes.add(record.file_type_code.lower())
        
        # 从扩展名映射表中获取所有这些文件类型的所有扩展名并合并
        file_types = set()
        for file_type_code in associated_file_type_codes:
            if file_type_code in extension_map:
                file_types.update(extension_map[file_type_code])
        
        # 转换为列表
        file_types = list(file_types)
        
        # 获取文件类型代码（用于metadata）
        file_type_code = loader.file_type_code if loader else None
        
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

        # 4. 生成文件ID和metadata的id（UUID，去掉横线）
        doc_id = str(uuid.uuid4()).replace("-", "")  # 原始文件ID
        metadata_id = str(uuid.uuid4()).replace("-", "")  # metadata的唯一主键ID
        
        file_name = Path(file_path).stem
        # 移除文件名中的特殊字符，只保留字母、数字、下划线和连字符
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # 文件名格式：{文件名称}_{时间戳}.jsonl
        output_filename = f"{safe_file_name}_{timestamp}.jsonl"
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
            loading_name=loader_config.get("name", loader_id),
            loading_params=final_loader_params,
            loading_duration=load_duration,
        )
        
        # 构建 LoadingMetadata
        result_metadata = LoadingMetadata(
            id=metadata_id,
            doc_id=doc_id,
            doc_name=str(Path(file_path).name),  # 只保存文件名，不包含路径
            doc_category=file_type_code,
            doc_size=file_size,
            timestamp=datetime.now().isoformat(),
            source_type="loading",
            loading=loading_info,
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
        
        # 构建返回结果（保持向后兼容的字段名）
        result_data = {
            "metadata": result_metadata.model_dump(),
            "documents": documents_list,
        }
        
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
