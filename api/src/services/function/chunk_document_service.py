"""
文档切块服务 - 对已加载的文档进行切块处理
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
from src.schemas.document import Document
from src.schemas.document_structure import (
    ChunkInfo,
    ChunkingDocumentItem,
    ChunkingDocumentMetadata,
    ChunkingMetadata,
)
from src.services.config.chunk_strategy_service import ChunkStrategyService
from src.services.config.document_loaders_service import DocumentLoaderService
from src.services.function.chunks import ChunkStrategyFactory
from src.services.function.chunks.field_value_extractor import FieldValueExtractor
from src.utils.parameter_utils import extract_default_values

# 切块结果保存目录
CHUNK_DIR = LOAD_DIR.parent / "chunked_document"
CHUNK_DIR.mkdir(parents=True, exist_ok=True)


class ChunkDocumentService:
    """文档切块服务"""

    def __init__(self):
        self.chunk_dir = CHUNK_DIR
        self.chunk_dir.mkdir(parents=True, exist_ok=True)
        self.logger = setup_logger(__name__)

    def _extract_defaults(self, parameters: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
        """
        从参数定义列表中提取默认值（使用通用工具函数）

        Args:
            parameters: 参数定义列表

        Returns:
            Dict[str, Any]: 包含参数名和默认值的字典
        """
        return extract_default_values(parameters)

    def chunk_document(
        self,
        file_id: str,
        chunk_strategy_code: str,
        chunk_strategy_params: Optional[Dict[str, Any]] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        对已加载的文档进行切块处理

        Args:
            file_id: 已加载文档的文件ID（UUID，无横线）
            chunk_strategy_code: 切块策略代码（对应 chunking_strategies 表的 strategy_code）
            chunk_strategy_params: 切块策略参数（可选）
            db: 数据库会话（必须提供）

        Returns:
            Dict[str, Any]: 切块结果，包含保存的文件路径和切块信息
        """
        start_time = time.time()
        self.logger.info(
            f"开始切块文档: file_id={file_id}, chunk_strategy_code={chunk_strategy_code}"
        )

        # 1. 从已加载文档中读取文档数据
        loaded_documents = self._load_document_by_id(file_id)
        if not loaded_documents:
            raise ValueError(f"未找到文件ID为 '{file_id}' 的已加载文档")

        metadata = loaded_documents.get("metadata", {})
        documents_data = loaded_documents.get("documents", [])

        # 将字典转换为 Document 对象（新结构：{"document_id": "...", "content": "...", "word_count": 123}）
        documents = []
        for doc_data in documents_data:
            if isinstance(doc_data, dict):
                content = doc_data.get("content", "")
                # 创建空的 metadata，因为新结构中没有 metadata 字段
                documents.append(Document(content=content, metadata={}))
            else:
                # 如果已经是 Document 对象，直接使用
                documents.append(doc_data)

        self.logger.info(f"读取已加载文档: 文档数量={len(documents)}")

        # 2. 获取加载器信息（用于获取支持的切块策略）
        loading_info = metadata.get("loading", {})
        loader_id = loading_info.get("loading_code")
        if not loader_id:
            raise ValueError("已加载文档中缺少加载器ID")

        loader = DocumentLoaderService.get_document_loader_by_code_sync(db, loader_id)
        self.logger.info(
            f"获取加载器配置: loader_code={loader.loader_code}, name={loader.display_name}"
        )

        # 3. 获取指定切块策略配置（从数据库读取）
        chunk_strategy = ChunkStrategyService.get_chunk_strategy_by_code_sync(
            db, chunk_strategy_code
        )
        self.logger.info(
            f"获取切块策略配置: strategy_code={chunk_strategy.strategy_code}, "
            f"name={chunk_strategy.display_name}"
        )
        default_chunk_params = self._extract_defaults(chunk_strategy.parameters)

        chunk_strategy_config = {
            "name": chunk_strategy.display_name,
            "params": default_chunk_params,
        }

        # 4. 创建切块策略实例并执行切块
        chunk_strategy_instance = ChunkStrategyFactory.create(
            chunk_strategy_code, chunk_strategy_config
        )
        self.logger.info(f"创建切块策略实例: strategy_code={chunk_strategy_code}")
        chunks = chunk_strategy_instance.chunk(
            documents,
            chunk_strategy_params or {},
        )
        self.logger.info(f"文档切块完成: 切块数量={len(chunks)}")

        # 5. 生成 metadata 的 id 和文件名
        metadata_id = str(uuid.uuid4()).replace("-", "")  # metadata的唯一主键ID
        doc_id = metadata.get("doc_id")  # 来源于加载文档的 doc_id
        doc_name = metadata.get("doc_name")
        doc_category = metadata.get("doc_category")
        doc_size = metadata.get("doc_size")

        if not doc_id:
            raise ValueError("已加载文档中缺少 doc_id")

        # ⭐ 读取 Schema
        schema_dict = {}  # 默认空字典
        if db:
            try:
                from src.services.function.schema_extraction.schema_extraction_service import (
                    SchemaExtractionService,
                )
                from src.services.function.schema_extraction.schema_mapper import SchemaMapper
                from src.schemas.document_schema import FieldDefinition

                schema_service = SchemaExtractionService(db)
                doc_schema = schema_service.get_by_doc_id(doc_id)

                if doc_schema:
                    # 转换为简化版
                    schema_dict = SchemaMapper.to_simplified(
                        doc_type=doc_schema.doc_type.value,
                        file_type=doc_schema.file_type,
                        fields=[FieldDefinition(**f) for f in doc_schema.fields],
                    )
                    self.logger.info(
                        f"读取到 Schema: doc_id={doc_id}, fields={len(doc_schema.fields)}"
                    )
            except Exception as e:
                self.logger.warning(f"读取 Schema 失败: {str(e)}")

        file_name = Path(doc_name).stem if doc_name else "unknown"
        # 移除文件名中的特殊字符，只保留字母、数字、下划线和连字符
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # 文件名格式：{文件名称}_{切块策略代码}_{时间戳}.jsonl
        output_filename = f"{safe_file_name}_{chunk_strategy_code}_{timestamp}.jsonl"
        output_path = self.chunk_dir / output_filename

        # 6. 构建 chunk 项列表 - 使用 Pydantic 模型
        # chunk_id 格式：{id}_{从1自增}
        chunks_list = []
        # 合并默认参数和传入参数（传入参数优先）
        final_chunk_params = {**(default_chunk_params or {}), **(chunk_strategy_params or {})}

        total_chunks = len(chunks)
        for idx, chunk in enumerate(chunks, start=1):
            content = chunk.content if hasattr(chunk, 'content') else str(chunk)
            word_count = len(content) if content else 0

            # ⭐ schema 字段：使用读取到的 Schema
            schema = schema_dict

            # ⭐ 提取字段值（从 content 中提取结构化数据）
            field_values = {}
            if schema and content:
                try:
                    # 获取分块自带的 metadata（如果有）
                    chunk_metadata_dict = chunk.metadata if hasattr(chunk, 'metadata') else {}
                    field_values = FieldValueExtractor.extract(
                        content=content,
                        schema=schema,
                        metadata=chunk_metadata_dict,
                    )
                    if field_values:
                        self.logger.debug(f"提取到 {len(field_values)} 个字段值: {list(field_values.keys())}")
                except Exception as e:
                    self.logger.warning(f"字段值提取失败: {str(e)}")

            # 构建 metadata 子对象
            chunk_metadata = ChunkingDocumentMetadata(
                chunk_id=f"{metadata_id}_{idx}",
                word_count=word_count,
                total=total_chunks,
                token_count=None,  # TODO: 计算 token_count
                schema=schema,
                field_values=field_values,
            )

            # 构建 ChunkingDocumentItem
            chunk_item = ChunkingDocumentItem(
                content=content,
                metadata=chunk_metadata.model_dump(),
            )
            chunks_list.append(chunk_item.model_dump())

        # 7. 计算总耗时
        end_time = time.time()
        chunk_duration = round(end_time - start_time, 2)  # 保留2位小数

        # 8. 构建保存的数据结构 - 使用 Pydantic 模型
        chunk_info = ChunkInfo(
            chunk_code=chunk_strategy_code,
            chunk_name=chunk_strategy.display_name,
            chunk_params=final_chunk_params,
            chunk_duration=chunk_duration,
            total=total_chunks,
        )

        result_metadata = ChunkingMetadata(
            id=metadata_id,
            doc_id=doc_id,
            doc_name=doc_name,
            doc_category=doc_category,
            doc_size=doc_size,
            timestamp=datetime.now().isoformat(),
            source_type="chunking",
            chunk=chunk_info,
        )

        # 9. 保存为 JSONL 格式文件
        from src.utils.file_utils import write_jsonl_file

        # 使用 JSONL 格式写入（将 Pydantic 模型转换为字典）
        write_jsonl_file(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items=chunks_list,
            item_type="document"  # 注意：JSONL 格式中 type=document
        )

        self.logger.info(
            f"文档切块完成: id={metadata_id}, doc_id={doc_id}, output_path={output_path}, "
            f"耗时={chunk_duration}秒"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_metadata.model_dump(),
            "chunks": chunks_list,
        }

    def _load_document_by_id(self, file_id: str) -> Optional[Dict[str, Any]]:
        """
        根据文件ID加载已加载的文档（兼容 JSONL 和 JSON 格式）

        Args:
            file_id: 文件ID（UUID，无横线）

        Returns:
            包含文档数据的字典，如果不存在则返回 None
        """
        try:
            from src.utils.file_utils import read_jsonl_file, read_jsonl_metadata

            # 获取所有 JSON/JSONL 文件
            if not LOAD_DIR.exists():
                return None

            json_files = [
                f for f in LOAD_DIR.iterdir() 
                if f.is_file() and f.suffix == ".jsonl"
            ]

            # 查找匹配的文件
            for file_path in json_files:
                try:
                    # 先快速检查 metadata
                    metadata = read_jsonl_metadata(file_path)
                    if metadata and metadata.get("doc_id") == file_id:
                            # 读取完整数据
                            data = read_jsonl_file(file_path)
                            if data:
                                # 转换为期望的格式
                                return {
                                    "metadata": data["metadata"],
                                    "documents": data["items"]
                                }
                except Exception as e:
                    self.logger.warning(f"加载文件失败: {file_path}, 错误: {str(e)}")
                    continue

            return None
        except Exception as e:
            self.logger.error(f"查找已加载文档失败: {str(e)}")
            raise
