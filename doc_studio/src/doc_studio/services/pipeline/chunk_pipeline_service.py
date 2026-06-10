"""
文档切块服务 - 对已加载的文档进行切块处理
"""

import logging
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from schemas.pipeline.dto.load_structure_dto import (
    ChunkInfo,
    ChunkingDocumentItem,
    ChunkingDocumentMetadata,
    ChunkingMetadata,
    Document,
)
from services.configuration.chunk_configuration_service import ChunkConfigurationService
from services.configuration.load_configuration_service import LoadConfigurationService
from services.pipeline.engine.chunk.factory import ChunkStrategyFactory
from utils.parameter_util import extract_default_values
from utils.tokenizer_util import count_tokens

logger = logging.getLogger(__name__)


class ChunkDocumentService:
    """文档切块服务"""

    def __init__(self, chunk_dir: Optional[Path] = None):
        """
        初始化切块服务

        Args:
            chunk_dir: 切块文件输出目录，默认从 app.core.config 读取 CHUNK_DIR
        """
        if chunk_dir is None:
            from utils.runtime_paths_util import CHUNK_DIR
            chunk_dir = CHUNK_DIR
        self.chunk_dir = Path(chunk_dir)
        self.chunk_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger

    def _extract_defaults(self, parameters: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
        """从参数定义列表中提取默认值"""
        return extract_default_values(parameters)

    def chunk_document(
        self,
        file_id: str,
        chunk_strategy_code: str,
        chunk_strategy_params: Optional[Dict[str, Any]] = None,
        db: Optional[Session] = None,
        tokenizer_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        对已加载的文档进行切块处理

        Args:
            file_id: 已加载文档的文件ID（UUID，无横线）
            chunk_strategy_code: 切块策略代码
            chunk_strategy_params: 切块策略参数（可选）
            db: 数据库会话（必须提供）
            tokenizer_path: tokenizer 路径（可选）

        Returns:
            Dict[str, Any]: 切块结果
        """
        start_time = time.time()
        self.logger.info(
            "[文档切块] 状态=开始 策略=%s 文件ID=%s",
            chunk_strategy_code, file_id,
        )

        loaded_documents = self._load_document_by_id(file_id)
        if not loaded_documents:
            raise ValueError(f"未找到文件ID为 '{file_id}' 的已加载文档")

        metadata = loaded_documents.get("metadata", {})
        documents_data = loaded_documents.get("documents", [])

        documents = []
        for doc_data in documents_data:
            if isinstance(doc_data, dict):
                content = doc_data.get("content", "")
                documents.append(Document(content=content, metadata={}))
            else:
                documents.append(doc_data)

        loading_info = metadata.get("loading", {})
        loader_id = loading_info.get("loading_code")
        if not loader_id:
            raise ValueError("已加载文档中缺少加载器ID")

        LoadConfigurationService.get_document_loader_by_code_sync(db, loader_id)

        chunk_strategy = ChunkConfigurationService.get_chunk_strategy_by_code_sync(
            db, chunk_strategy_code
        )
        default_chunk_params = self._extract_defaults(chunk_strategy.parameters)

        chunk_strategy_config = {
            "name": chunk_strategy.display_name,
            "params": default_chunk_params,
        }

        chunk_strategy_instance = ChunkStrategyFactory.create(
            chunk_strategy_code, chunk_strategy_config
        )
        chunks = chunk_strategy_instance.chunk(
            documents,
            chunk_strategy_params or {},
        )

        metadata_id = str(uuid.uuid4()).replace("-", "")
        doc_id = metadata.get("doc_id")
        doc_name = metadata.get("doc_name")
        doc_category = metadata.get("doc_category")
        doc_size = metadata.get("doc_size")

        if not doc_id:
            raise ValueError("已加载文档中缺少 doc_id")

        file_name = Path(doc_name).stem if doc_name else "unknown"
        safe_file_name = re.sub(r"[^\w\-]", "_", file_name)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_filename = f"{safe_file_name}_{chunk_strategy_code}_{timestamp}.jsonl"
        output_path = self.chunk_dir / output_filename

        chunks_list = []
        final_chunk_params = {**(default_chunk_params or {}), **(chunk_strategy_params or {})}

        total_chunks = len(chunks)
        _chunk_lengths = [len(c.content if hasattr(c, "content") else str(c)) for c in chunks]
        # 父子切块：策略输出顺序为父在前、子紧随，单趟即可完成 local_id → chunk_id 映射
        local_to_chunk_id: Dict[str, str] = {}
        parent_total = 0
        child_total = 0
        for idx, chunk in enumerate(chunks, start=1):
            content = chunk.content if hasattr(chunk, 'content') else str(chunk)
            word_count = len(content) if content else 0
            token_count = count_tokens(content, tokenizer_path) if content else 0
            chunk_id = f"{metadata_id}_{idx}"

            chunk_level = None
            parent_id = None
            strategy_meta = chunk.metadata if hasattr(chunk, "metadata") and isinstance(chunk.metadata, dict) else {}
            if strategy_meta.get("chunk_level") == "parent":
                chunk_level = "parent"
                parent_total += 1
                local_id = strategy_meta.get("local_id")
                if local_id:
                    local_to_chunk_id[local_id] = chunk_id
            elif strategy_meta.get("chunk_level") == "child":
                chunk_level = "child"
                child_total += 1
                parent_local_id = strategy_meta.get("parent_local_id")
                parent_id = local_to_chunk_id.get(parent_local_id)
                if parent_id is None:
                    raise ValueError(
                        f"子块 {chunk_id} 无法找到父块（parent_local_id={parent_local_id}），"
                        "切块策略输出顺序必须为父块在前、其子块紧随"
                    )

            chunk_metadata = ChunkingDocumentMetadata(
                chunk_id=chunk_id,
                word_count=word_count,
                total=total_chunks,
                token_count=token_count,
                chunk_level=chunk_level,
                parent_id=parent_id,
            )

            chunk_item = ChunkingDocumentItem(
                content=content,
                metadata=chunk_metadata.model_dump(),
            )
            chunks_list.append(chunk_item.model_dump())

        end_time = time.time()
        chunk_duration = round(end_time - start_time, 2)
        if _chunk_lengths:
            self.logger.info(
                "[文档切块] 状态=完成 策略=%s chunk数=%d 平均长度=%d 最大长度=%d 最小长度=%d 耗时秒=%.3f",
                chunk_strategy_code, total_chunks,
                int(sum(_chunk_lengths) / len(_chunk_lengths)),
                max(_chunk_lengths), min(_chunk_lengths), chunk_duration,
            )
        else:
            self.logger.info(
                "[文档切块] 状态=完成 策略=%s chunk数=0 耗时秒=%.3f",
                chunk_strategy_code, chunk_duration,
            )

        chunk_info = ChunkInfo(
            chunk_code=chunk_strategy_code,
            chunk_name=chunk_strategy.display_name,
            chunk_params=final_chunk_params,
            chunk_duration=chunk_duration,
            total=total_chunks,
            parent_total=parent_total if parent_total > 0 else None,
            child_total=child_total if child_total > 0 else None,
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

        from utils.datahub.file_util import write_jsonl_file

        write_jsonl_file(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items=chunks_list,
            item_type="document"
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
        根据文件ID加载已加载的文档

        Args:
            file_id: 文件ID（UUID，无横线）

        Returns:
            包含文档数据的字典，如果不存在则返回 None
        """
        try:
            from utils.runtime_paths_util import LOAD_DIR
            from utils.datahub.file_util import read_jsonl_file, read_jsonl_metadata

            if not LOAD_DIR.exists():
                return None

            json_files = [
                f for f in LOAD_DIR.iterdir()
                if f.is_file() and f.suffix == ".jsonl"
            ]

            for file_path in json_files:
                try:
                    file_metadata = read_jsonl_metadata(file_path)
                    if file_metadata and file_metadata.get("doc_id") == file_id:
                        data = read_jsonl_file(file_path)
                        if data:
                            return {
                                "metadata": data["metadata"],
                                "documents": data["items"]
                            }
                except Exception as e:
                    self.logger.warning("加载文件失败, path=%s, 错误=%s", file_path, str(e))
                    continue

            return None
        except Exception as e:
            self.logger.error("查找已加载文档失败, 错误=%s", str(e))
            raise
