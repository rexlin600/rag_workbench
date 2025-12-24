"""
文档切块服务 - 对已加载的文档进行切块处理
"""

import json
import re
import uuid
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from src.core.config import LOAD_DIR
from src.models.document_loader import DocumentLoader
from src.services.config.document_loaders_service import DocumentLoaderService
from src.services.config.chunk_strategy_service import ChunkStrategyService
from src.services.function.chunks import ChunkStrategyFactory
from src.schemas.document import Document
from src.core.logger import setup_logger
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

        # 将字典转换为 Document 对象
        documents = []
        for doc_data in documents_data:
            if isinstance(doc_data, dict):
                content = doc_data.get("content", "")
                doc_metadata = doc_data.get("metadata", {})
                documents.append(Document(content=content, metadata=doc_metadata))
            else:
                # 如果已经是 Document 对象，直接使用
                documents.append(doc_data)

        self.logger.info(f"读取已加载文档: 文档数量={len(documents)}")

        # 2. 获取加载器信息（用于获取支持的切块策略）
        loader_id = metadata.get("loader_id")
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

        # 5. 生成切块文件ID和文件名
        chunk_file_id = str(uuid.uuid4()).replace("-", "")  # UUID去掉横线
        original_file_name = metadata.get("file_name", "unknown")
        file_name = Path(original_file_name).stem
        # 移除文件名中的特殊字符，只保留字母、数字、下划线和连字符
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # 文件名格式：{文件名称}_{切块策略代码}_{时间戳}.json
        output_filename = f"{safe_file_name}_{chunk_strategy_code}_{timestamp}.jsonl"
        output_path = self.chunk_dir / output_filename

        # 6. 为每个chunk添加文件ID和切片序号（从0开始递增），并转换为字典格式
        chunks_dict = []
        # 判断文件类型是否支持页码（PDF、DOCX、PPT等）
        file_name_ext = Path(original_file_name).suffix.lower()
        supports_pagination = file_name_ext in [".pdf", ".docx", ".doc", ".pptx", ".ppt"]

        for idx, chunk in enumerate(chunks):
            chunk.metadata["file_id"] = file_id  # 原始文件ID
            chunk.metadata["chunk_file_id"] = chunk_file_id  # 切块文件ID
            chunk.metadata["chunk_index"] = idx
            # chunk_id格式：切块文件ID（UUID无横线）_切片序号（0, 1, 2, 3...）
            chunk.metadata["chunk_id"] = f"{chunk_file_id}_{idx}"
            # 添加字符数统计
            chunk.metadata["word_count"] = len(chunk.content) if chunk.content else 0

            # 处理页码信息
            if supports_pagination:
                page_number = None
                for page_key in ["page", "page_number", "pageNumber", "page_num"]:
                    if page_key in chunk.metadata:
                        page_number = chunk.metadata.get(page_key)
                        break

                if page_number is not None and isinstance(page_number, (int, str)):
                    page_number = int(page_number) if isinstance(page_number, str) else page_number
                    page_number = max(1, page_number)
                    chunk.metadata["page_number"] = page_number

                    page_range = chunk.metadata.get("page_range")
                    if page_range is not None:
                        if isinstance(page_range, (list, tuple)) and len(page_range) == 2:
                            chunk.metadata["page_range"] = f"{page_range[0]}-{page_range[1]}"
                        elif isinstance(page_range, (int, str)):
                            chunk.metadata["page_range"] = (
                                int(page_range) if isinstance(page_range, str) else page_range
                            )
                        else:
                            chunk.metadata["page_range"] = page_number
                    else:
                        chunk.metadata["page_range"] = page_number
                else:
                    chunk.metadata["page_number"] = 1
                    chunk.metadata["page_range"] = 1
            else:
                chunk.metadata["page_number"] = 1
                chunk.metadata["page_range"] = 1

            chunks_dict.append(chunk.to_dict())

        # 7. 计算总耗时
        end_time = time.time()
        chunk_duration = round(end_time - start_time, 2)  # 保留2位小数

        # 8. 构建保存的数据结构
        result_data = {
            "metadata": {
                "chunk_file_id": chunk_file_id,  # 切块文件ID（UUID格式，无横线）
                "file_id": file_id,  # 原始文件ID
                "file_name": original_file_name,  # 原始文件名
                "file_type": metadata.get("file_type"),
                "file_size": metadata.get("file_size"),
                "loader_id": loader_id,
                "loader_name": metadata.get("loader_name", loader.display_name),
                "chunk_strategy_code": chunk_strategy_code,
                "chunk_strategy_name": chunk_strategy.display_name,
                "chunk_strategy_params": chunk_strategy_params or {},
                "timestamp": datetime.now().isoformat(),
                "total_documents": len(documents),
                "total_chunks": len(chunks),
                "chunk_duration": chunk_duration,  # 切块时间（秒）
            },
            "chunks": chunks_dict,
        }

        # 9. 保存为 JSONL 格式文件
        from src.utils.file_utils import write_jsonl_file
        
        # 使用 JSONL 格式写入
        write_jsonl_file(
            file_path=output_path,
            metadata=result_data["metadata"],
            items=chunks_dict,
            item_type="chunk"
        )
        
        self.logger.info(
            f"文档切块完成: chunk_file_id={chunk_file_id}, output_path={output_path}, "
            f"耗时={chunk_duration}秒"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_data["metadata"],
            "chunks": chunks_dict,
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
                if f.is_file() and (f.suffix == ".json" or f.suffix == ".jsonl")
            ]

            # 查找匹配的文件
            for file_path in json_files:
                try:
                    # 先快速检查 metadata
                    metadata = read_jsonl_metadata(file_path)
                    if metadata and metadata.get("file_id") == file_id:
                        # 读取完整数据
                        data = read_jsonl_file(file_path)
                        if data:
                            # 转换为旧格式兼容
                            return {
                                "metadata": data["metadata"],
                                "documents": data["items"]
                            }
                    
                    # 回退到旧 JSON 格式
                    if file_path.suffix == ".json":
                        with open(file_path, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        if data and "metadata" in data:
                            metadata = data["metadata"]
                            if metadata.get("file_id") == file_id:
                                return data
                except Exception as e:
                    self.logger.warning(f"加载文件失败: {file_path}, 错误: {str(e)}")
                    continue

            return None
        except Exception as e:
            self.logger.error(f"查找已加载文档失败: {str(e)}")
            raise
