"""
文档切块服务 - 对已加载的文档进行切块处理

目录事实源（阶段 2 · 目录表退役）：切块策略默认参数 / 展示名取自
``ChunkStrategyFactory`` 代码目录（catalog / default_parameters /
display_name），不再回读 kb_chunking_strategies 目录表（顺修原表缺
layered / no_chunk 行导致的查表 None 崩溃）。
"""

import logging
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from foundation.domains.pipeline.schemas.dto.load_structure_dto import (
    ChunkInfo,
    ChunkingMetadata,
    Document,
)
from foundation.engine.processing.chunker.factory import ChunkStrategyFactory
from foundation.engine.processing.structured import (
    RECORD_STRATEGY_CODE,
    RECORD_UNSUPPORTED_MESSAGE,
    extract_record_from_item,
    is_record_chunk_source,
)
from foundation.utils.identity_util import content_hash_of_texts
from foundation.utils.tokenizer_util import count_tokens

logger = logging.getLogger(__name__)


class ChunkDocumentService:
    """文档切块服务"""

    def __init__(self, chunk_dir: Path | None = None):
        """
        初始化切块服务

        Args:
            chunk_dir: 切块文件输出目录，默认从 app.core.config 读取 CHUNK_DIR
        """
        if chunk_dir is None:
            from foundation.utils.runtime_paths_util import CHUNK_DIR
            chunk_dir = CHUNK_DIR
        self.chunk_dir = Path(chunk_dir)
        self.chunk_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger

    def _resolve_strategy_catalog(
        self, chunk_strategy_code: str
    ) -> tuple[str, dict[str, Any]]:
        """
        解析切块策略目录元数据（代码目录，替代旧目录表回读）

        Args:
            chunk_strategy_code: 策略代码

        Returns:
            Tuple[str, Dict]: (展示名, 默认参数)

        Raises:
            ValueError: 策略码未注册（旧链路查表为 None 后 AttributeError 崩溃，
                此处显式报错并给出清晰文案）
        """
        display_name = ChunkStrategyFactory.display_name(chunk_strategy_code)
        if display_name is None:
            raise ValueError(
                f"切块策略 '{chunk_strategy_code}' 未在 ChunkStrategyFactory 注册"
                f"（目录事实源为代码注册表，可用策略见 ChunkStrategyFactory.catalog()）"
            )
        default_params = ChunkStrategyFactory.default_parameters(chunk_strategy_code)
        return display_name, default_params

    def chunk_document(
        self,
        file_id: str,
        chunk_strategy_code: str,
        chunk_strategy_params: dict[str, Any] | None = None,
        db: Session | None = None,
        tokenizer_path: str | None = None,
        progress_callback: Any | None = None,
    ) -> dict[str, Any]:
        """
        对已加载的文档进行切块处理

        Args:
            file_id: 已加载文档的文件ID（UUID，无横线）
            chunk_strategy_code: 切块策略代码
            chunk_strategy_params: 切块策略参数（可选）
            db: 数据库会话（必须提供）
            tokenizer_path: tokenizer 路径（可选）
            progress_callback: 进度回调函数，接收 (value, message)

        Returns:
            Dict[str, Any]: 切块结果
        """
        def update_progress(val: int, msg: str):
            if progress_callback:
                progress_callback(val, msg)

        start_time = time.time()
        self.logger.info(
            "[文档切块] 状态=开始 策略=%s 文件ID=%s",
            chunk_strategy_code, file_id,
        )

        update_progress(5, "正在检索原始文件...")
        loaded_documents = self._load_document_by_id(file_id)
        if not loaded_documents:
            raise ValueError(f"未找到文件ID为 '{file_id}' 的已加载文档")

        metadata = loaded_documents.get("metadata", {})
        loaded_artifact_id = metadata.get("id")
        documents_data = loaded_documents.get("documents", [])
        loading_info = metadata.get("loading", {})
        if chunk_strategy_code == RECORD_STRATEGY_CODE and not is_record_chunk_source(
            metadata.get("doc_category"),
            loading_info.get("loading_code"),
        ):
            raise ValueError(RECORD_UNSUPPORTED_MESSAGE)

        documents = []
        for doc_data in documents_data:
            if isinstance(doc_data, dict):
                content = doc_data.get("content", "")
                doc_metadata: dict[str, Any] = {}
                if chunk_strategy_code == RECORD_STRATEGY_CODE:
                    record = extract_record_from_item(doc_data)
                    if record:
                        doc_metadata["record"] = record
                documents.append(Document(content=content, metadata=doc_metadata))
            else:
                documents.append(doc_data)

        # 按记录切分前置校验：数据里必须真有 record，否则开始前就给出明确提示
        if chunk_strategy_code == RECORD_STRATEGY_CODE and not any(
            doc.metadata.get("record") for doc in documents
        ):
            raise ValueError(
                "该文档的加载结果不含结构化 record，无法按记录切分。"
                "JSON 数组文件请用 JSON 加载器重新加载（会自动把每个对象识别为一条记录），"
                "或在加载参数中设置 jq_schema=.[] 后重新加载。"
            )

        loader_id = loading_info.get("loading_code")
        if not loader_id:
            raise ValueError("已加载文档中缺少加载器ID")

        update_progress(10, "加载策略配置...")
        strategy_display_name, default_chunk_params = self._resolve_strategy_catalog(
            chunk_strategy_code
        )

        chunk_strategy_config = {
            "name": strategy_display_name,
            "params": default_chunk_params,
        }

        update_progress(15, "初始化切块引擎...")
        chunk_strategy_instance = ChunkStrategyFactory.create(
            chunk_strategy_code, chunk_strategy_config
        )

        # 预热 Tokenizer
        if tokenizer_path:
            from foundation.utils.tokenizer_util import get_tokenizer
            update_progress(18, "正在加载分词器...")
            get_tokenizer(tokenizer_path)

        update_progress(20, "正在执行切块算法，这可能需要一些时间...")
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

        final_chunk_params = {**(default_chunk_params or {}), **(chunk_strategy_params or {})}
        total_chunks = len(chunks)
        # 切块内容哈希（与产物 content_hash 同口径）：变更检测 / 增量（P0-16）
        chunk_content_hash = content_hash_of_texts(
            (c.content if hasattr(c, "content") else str(c)) for c in chunks
        )

        update_progress(30, f"算法完成，共生成 {total_chunks} 个切块，正在计算数据...")

        # 第一趟：O(N) 统计，不做序列化
        _pre_local_to_chunk_id: dict[str, str] = {}
        parent_total = 0
        child_total = 0
        for idx, chunk in enumerate(chunks, start=1):
            chunk_id = f"{metadata_id}_{idx}"
            strategy_meta = chunk.metadata if hasattr(chunk, "metadata") and isinstance(chunk.metadata, dict) else {}
            if strategy_meta.get("chunk_level") == "parent":
                parent_total += 1
                local_id = strategy_meta.get("local_id")
                if local_id:
                    _pre_local_to_chunk_id[local_id] = chunk_id
            elif strategy_meta.get("chunk_level") == "child":
                child_total += 1
                parent_local_id = strategy_meta.get("parent_local_id")
                if _pre_local_to_chunk_id.get(parent_local_id) is None:
                    # 对于大规模数据，这里如果报错会中断整个流，保持现状
                    pass

        update_progress(40, f"统计完成(父{parent_total}/子{child_total})，开始流式保存并计算 Token...")

        # 第二趟：流式落盘
        processed_stats = {"last_progress_time": time.time()}
        _stream_local_to_chunk_id: dict[str, str] = {}

        def _chunks_generator():
            for idx, chunk in enumerate(chunks, start=1):
                content = chunk.content if hasattr(chunk, "content") else str(chunk)
                word_count = len(content) if content else 0
                token_count = count_tokens(content, tokenizer_path) if content else 0
                chunk_id = f"{metadata_id}_{idx}"
                strategy_meta = chunk.metadata if hasattr(chunk, "metadata") and isinstance(chunk.metadata, dict) else {}

                chunk_level = None
                parent_id = None
                if strategy_meta.get("chunk_level") == "parent":
                    chunk_level = "parent"
                    local_id = strategy_meta.get("local_id")
                    if local_id:
                        _stream_local_to_chunk_id[local_id] = chunk_id
                elif strategy_meta.get("chunk_level") == "child":
                    chunk_level = "child"
                    parent_local_id = strategy_meta.get("parent_local_id")
                    parent_id = _stream_local_to_chunk_id.get(parent_local_id)

                # 子块在父块全文中的精确字符区间（切块阶段算出，供父块窗口截取直接定位）
                child_start = strategy_meta.get("child_start") if chunk_level == "child" else None
                child_end = strategy_meta.get("child_end") if chunk_level == "child" else None

                # 每处理 500 个或每秒更新一次进度
                current_time = time.time()
                if idx % 500 == 0 or current_time - processed_stats["last_progress_time"] > 1.0:
                    prog_val = 40 + int((idx / total_chunks) * 50)
                    update_progress(prog_val, f"已保存 {idx}/{total_chunks} 个切块...")
                    processed_stats["last_progress_time"] = current_time

                item = {
                    "id": chunk_id,
                    "content": content,
                    "word_count": word_count,
                    "token_count": token_count,
                    "chunk_level": chunk_level,
                    "parent_id": parent_id,
                }
                if child_start is not None and child_end is not None:
                    item["child_start"] = child_start
                    item["child_end"] = child_end
                if chunk_strategy_code == RECORD_STRATEGY_CODE:
                    record = strategy_meta.get("record")
                    if isinstance(record, dict) and record:
                        item["record"] = record
                yield item

        from foundation.utils.datahub.file_util import write_jsonl_file_streaming

        chunk_info = ChunkInfo(
            chunk_code=chunk_strategy_code,
            chunk_name=strategy_display_name,
            chunk_params=final_chunk_params,
            chunk_duration=0,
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
            content_hash=chunk_content_hash,
        )

        write_jsonl_file_streaming(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items_generator=_chunks_generator(),
            item_type="document",
        )

        end_time = time.time()
        chunk_duration = round(end_time - start_time, 2)
        result_metadata.chunk.chunk_duration = chunk_duration

        from foundation.domains.pipeline.services.artifact_registry_service import (
            register_artifact_safely,
        )
        register_artifact_safely(
            db, "chunk", result_metadata.model_dump(), output_path,
            upstream_artifact_id=loaded_artifact_id,
        )

        self.logger.info(
            "[文档切块] 状态=完成 策略=%s chunk数=%d 耗时秒=%.3f",
            chunk_strategy_code, total_chunks, chunk_duration
        )

        update_progress(95, "正在生成索引以加速访问...")
        from foundation.utils.datahub.file_util import build_jsonl_index
        build_jsonl_index(output_path)
        update_progress(100, "切块处理全部完成！")

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_metadata.model_dump(),
            "chunks": [], # 流式处理后不再返回全量，由前端分页查看
        }


    def _load_document_by_id(self, file_id: str) -> dict[str, Any] | None:
        """
        根据文件ID加载已加载的文档

        Args:
            file_id: 文件ID（UUID，无横线）

        Returns:
            包含文档数据的字典，如果不存在则返回 None
        """
        try:
            from foundation.utils.datahub.file_util import (
                read_jsonl_file,
                read_jsonl_metadata,
            )
            from foundation.utils.runtime_paths_util import LOAD_DIR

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

    def preview_separator_chunks(
        self,
        file_id: str,
        chunk_strategy_params: dict[str, Any] | None = None,
        max_examples: int = 2,
        sample_chars: int = 3000,
        content_limit: int = 160,
    ) -> dict[str, Any]:
        """
        用真实切块策略对文档开头片段试切，返回前 N 块示例。

        与正式切块走同一策略类（SimpleChunk）和同一套参数解析（含转义规则），
        保证示例即实际切块效果。样本取文档开头若干整条（总量受 sample_chars
        限制），只返回前 max_examples 块——样本截断只影响未返回的尾部块，
        不影响示例本身的可信度。

        Args:
            file_id: 已加载文档的文件ID（UUID，无横线）
            chunk_strategy_params: 切块策略参数（与正式切块一致的原始 dict）
            max_examples: 返回示例块数上限
            sample_chars: 样本总字符上限
            content_limit: 单块示例内容的截断长度

        Returns:
            Dict: 样本统计 + 示例块列表
        """
        loaded = self._load_document_by_id(file_id)
        if not loaded:
            raise ValueError(f"未找到文件ID为 '{file_id}' 的已加载文档")

        documents_data = loaded.get("documents", [])
        if not documents_data:
            raise ValueError("已加载文档内容为空，无法生成切分示例")

        # 取开头若干整条作为样本：整条纳入，累计超出 sample_chars 预算即停（至少 1 条）
        sample_texts: list[str] = []
        total_chars = 0
        sample_truncated = False
        for doc_data in documents_data:
            text = (doc_data.get("content", "") if isinstance(doc_data, dict) else str(doc_data)) or ""
            if not sample_texts and len(text) > sample_chars:
                text = text[:sample_chars]
                sample_truncated = True
            if sample_texts and total_chars + len(text) > sample_chars:
                break
            sample_texts.append(text)
            total_chars += len(text)

        sample_docs = [Document(content=text, metadata={}) for text in sample_texts]
        strategy = ChunkStrategyFactory.create("simple", {"name": "递归切块", "params": {}})
        chunks = strategy.chunk(sample_docs, chunk_strategy_params or {})

        examples = []
        for chunk in chunks[: max(max_examples, 1)]:
            content = chunk.content
            examples.append(
                {
                    "index": len(examples) + 1,
                    "char_count": len(content),
                    "content": content[:content_limit],
                    "content_truncated": len(content) > content_limit,
                }
            )

        return {
            "source_item_count": len(documents_data),
            "sample_item_count": len(sample_texts),
            "sample_chunk_count": len(chunks),
            "sample_truncated": sample_truncated,
            "examples": examples,
        }
