"""
文档加载服务 - 整合加载器和切块策略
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
from src.models.chunking_strategy import ChunkingStrategy
from src.models.file_type import FileType
from src.services.config.document_loaders_service import DocumentLoaderService
from src.services.config.chunk_strategy_service import ChunkStrategyService
from src.services.function.loaders import LoaderFactory
from src.services.function.chunks import ChunkStrategyFactory
from src.core.logger import setup_logger
from src.utils.parameter_utils import extract_default_values


class LoadingService:
    """文档加载服务"""

    def __init__(self):
        self.load_dir = LOAD_DIR
        self.load_dir.mkdir(parents=True, exist_ok=True)
        self.logger = setup_logger(__name__)

    # 使用通用的参数工具函数
    def _extract_defaults(
        self, parameters: Optional[List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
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
        chunk_strategy_code: str,
        chunk_strategy_params: Optional[Dict[str, Any]] = None,
        loader_params: Optional[Dict[str, Any]] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        加载文档并应用切块策略

        Args:
            file_path: 文件路径
            loader_id: 加载器ID（对应 document_loaders 表的 loader_code）
            chunk_strategy_code: 切块策略代码（对应 chunking_strategies 表的 strategy_code）
            chunk_strategy_params: 切块策略参数（可选）
            loader_params: 加载器参数（可选），会覆盖配置中的默认参数
            db: 数据库会话（必须提供）

        Returns:
            Dict[str, Any]: 加载结果，包含保存的文件路径和文档信息
        """
        start_time = time.time()
        self.logger.info(
            f"开始加载文档: file_path={file_path}, loader_id={loader_id}, "
            f"chunk_strategy_code={chunk_strategy_code}"
        )

        # 1. 获取指定加载器配置（从数据库读取）
        loader = DocumentLoaderService.get_document_loader_by_code_sync(db, loader_id)
        self.logger.info(
            f"获取加载器配置: loader_code={loader.loader_code}, name={loader.display_name}"
        )
        default_params = self._extract_defaults(loader.parameters)

        # 获取文件类型信息
        file_type_stmt = select(FileType).where(
            FileType.type_code == loader.file_type_code
        )
        file_type_result = db.execute(file_type_stmt)
        file_type = file_type_result.scalar_one_or_none()
        # 统一处理扩展名格式：去掉点号并转为小写
        raw_extensions = file_type.extensions if file_type else []
        file_types = [ext.lstrip(".").lower() for ext in raw_extensions]

        loader_config = {
            "id": loader.loader_code,
            "name": loader.display_name,
            "file_types": file_types,
            "params": default_params,
            "enable": loader.is_enable,
        }

        # 2. 获取指定切块策略配置（从数据库读取）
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

        # 3. 创建加载器实例
        loader = LoaderFactory.create(loader_id, loader_config)
        self.logger.info(f"创建加载器实例: loader_id={loader_id}")

        # 4. 加载文档（传递加载器参数）
        documents = loader.load(file_path, **(loader_params or {}))
        self.logger.info(f"文档加载完成: 文档数量={len(documents)}")

        # 5. 创建切块策略实例并执行切块
        chunk_strategy_instance = ChunkStrategyFactory.create(
            chunk_strategy_code, chunk_strategy_config
        )
        self.logger.info(f"创建切块策略实例: strategy_code={chunk_strategy_code}")
        chunks = chunk_strategy_instance.chunk(
            documents,
            chunk_strategy_params or {},
        )
        self.logger.info(f"文档切块完成: 切块数量={len(chunks)}")

        # 7. 生成文件ID（UUID，去掉横线）和文件名
        file_id = str(uuid.uuid4()).replace("-", "")  # UUID去掉横线
        file_name = Path(file_path).stem
        # 移除文件名中的特殊字符，只保留字母、数字、下划线和连字符
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # 文件名格式：{文件名称}_{时间戳}.json（加载器和切分器信息已存储在元数据中）
        output_filename = f"{safe_file_name}_{timestamp}.json"
        output_path = self.load_dir / output_filename

        # 8. 为每个chunk添加文件ID和切片序号（从0开始递增），并转换为字典格式
        chunks_dict = []
        # 判断文件类型是否支持页码（PDF、DOCX、PPT等）
        file_ext = Path(file_path).suffix.lower()
        supports_pagination = file_ext in [".pdf", ".docx", ".doc", ".pptx", ".ppt"]

        for idx, chunk in enumerate(chunks):
            chunk.metadata["file_id"] = file_id
            chunk.metadata["chunk_index"] = idx
            # chunk_id格式：文件ID（UUID无横线）_切片序号（0, 1, 2, 3...）
            chunk.metadata["chunk_id"] = f"{file_id}_{idx}"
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
                    page_number = (
                        int(page_number)
                        if isinstance(page_number, str)
                        else page_number
                    )
                    page_number = max(1, page_number)
                    chunk.metadata["page_number"] = page_number

                    page_range = chunk.metadata.get("page_range")
                    if page_range is not None:
                        if (
                            isinstance(page_range, (list, tuple))
                            and len(page_range) == 2
                        ):
                            chunk.metadata["page_range"] = (
                                f"{page_range[0]}-{page_range[1]}"
                            )
                        elif isinstance(page_range, (int, str)):
                            chunk.metadata["page_range"] = (
                                int(page_range)
                                if isinstance(page_range, str)
                                else page_range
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

        # 9. 计算总耗时（从开始加载到保存JSON之前）
        end_time = time.time()
        load_duration = round(end_time - start_time, 2)  # 保留2位小数

        # 10. 构建保存的数据结构（符合主流格式）
        result_data = {
            "metadata": {
                "file_id": file_id,  # UUID格式的文件ID（无横线）
                "file_name": str(Path(file_path).name),  # 只保存文件名，不包含路径
                "loader_id": loader_id,
                "loader_name": loader_config.get("name", loader_id),
                "chunk_strategy_code": chunk_strategy_code,
                "chunk_strategy_params": chunk_strategy_params or {},
                "timestamp": datetime.now().isoformat(),
                "total_documents": len(documents),
                "total_chunks": len(chunks),
                "load_duration": load_duration,  # 加载时间（秒）
            },
            "chunks": chunks_dict,
        }

        # 11. 保存JSON文件（需要先转换 PosixPath 对象为字符串）
        def convert_paths_to_strings(obj):
            """递归地将 PosixPath 对象转换为字符串"""
            from pathlib import Path

            if isinstance(obj, Path):
                return str(obj)
            elif isinstance(obj, dict):
                return {
                    key: convert_paths_to_strings(value) for key, value in obj.items()
                }
            elif isinstance(obj, list):
                return [convert_paths_to_strings(item) for item in obj]
            elif isinstance(obj, tuple):
                return tuple(convert_paths_to_strings(item) for item in obj)
            else:
                return obj

        # 转换所有路径对象为字符串
        result_data_serializable = convert_paths_to_strings(result_data)

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result_data_serializable, f, ensure_ascii=False, indent=2)
        self.logger.info(
            f"文档处理完成: file_id={file_id}, output_path={output_path}, "
            f"耗时={load_duration}秒"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_data["metadata"],
            "chunks": chunks_dict,
        }
