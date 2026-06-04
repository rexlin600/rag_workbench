"""
文档嵌入服务 - 对已加载或已切块的文档进行向量嵌入
"""

import logging
import math
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from schemas.pipeline.dto.load_structure_dto import (
    EmbeddingDocumentItem,
    EmbeddingDocumentMetadata,
    EmbeddingInfo,
    EmbeddingMetadata,
)
from utils.tokenizer_util import count_tokens, truncate_by_tokens

logger = logging.getLogger(__name__)


class EmbeddingDocumentService:
    """文档嵌入服务"""

    def __init__(self, embed_dir: Optional[Path] = None):
        """
        初始化嵌入服务

        Args:
            embed_dir: 嵌入文件输出目录，默认从 app.core.config 读取 EMBED_DIR
        """
        if embed_dir is None:
            from utils.runtime_paths_util import EMBED_DIR
            embed_dir = EMBED_DIR
        self.embed_dir = Path(embed_dir)
        self.embed_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger

    def embed_document(
        self,
        source_type: str,
        source_id: str,
        provider: str,
        model_name: str,
        dimension: Optional[int] = None,
        max_input_length: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        对已加载或已切块的文档进行向量嵌入

        Args:
            source_type: 源类型，"loaded" 或 "chunked"
            source_id: 源ID
            provider: 嵌入模型提供商
            model_name: 嵌入模型名称
            dimension: 向量维度（可选，默认使用模型第一个维度）
            max_input_length: 最大输入长度（可选）
            db: 数据库会话（必须提供）

        Returns:
            Dict[str, Any]: 嵌入结果
        """
        from services.pipeline.engine.embed.factory import EmbeddingStrategyFactory

        start_time = time.time()

        embedding_model = self._get_embedding_model(db, provider, model_name)
        if not embedding_model:
            raise ValueError(f"未找到嵌入模型: {provider}/{model_name}")

        if not embedding_model.is_enabled:
            raise ValueError(f"嵌入模型 {provider}/{model_name} 未启用")

        if dimension is None:
            if not embedding_model.dimensions:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
            dimension = embedding_model.dimensions[0]
        elif dimension not in embedding_model.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {embedding_model.dimensions} 中"
            )

        db_max_input_length = embedding_model.max_input_length
        if max_input_length is None:
            max_input_length = db_max_input_length
        else:
            if db_max_input_length is not None and max_input_length > db_max_input_length:
                raise ValueError(
                    f"提供的最大输入长度 {max_input_length} 超过了数据库中维护的值 {db_max_input_length}"
                )

        self.logger.info(
            "[向量嵌入] 状态=开始 提供方=%s 模型=%s 维度=%s 源类型=%s 源ID=%s",
            provider, model_name, dimension, source_type, source_id,
        )

        chunks_info_map = {}

        if source_type == "loaded":
            source_data = self._load_loaded_document(source_id)
            if not source_data:
                raise ValueError(f"未找到文件ID为 '{source_id}' 的已加载文档")
            documents = source_data.get("documents", [])
            metadata = source_data.get("metadata", {})
            doc_id = metadata.get("doc_id")
            doc_name = metadata.get("doc_name")
            doc_category = metadata.get("doc_category")
            doc_size = metadata.get("doc_size")

            if not doc_id:
                raise ValueError("已加载文档中缺少 doc_id")

            processed_docs = []
            for doc in documents:
                if isinstance(doc, dict):
                    content = doc.get("content", "")
                    processed_docs.append({"content": content})
                else:
                    processed_docs.append({"content": str(doc)})
            documents = processed_docs
        elif source_type == "chunked":
            source_data = self._load_chunked_document(source_id)
            if not source_data:
                raise ValueError(f"未找到切块文件ID为 '{source_id}' 的已切块文档")
            chunks = source_data.get("chunks", [])
            metadata = source_data.get("metadata", {})
            doc_id = metadata.get("doc_id")
            doc_name = metadata.get("doc_name")
            doc_category = metadata.get("doc_category")
            doc_size = metadata.get("doc_size")

            if not doc_id:
                raise ValueError("已切块文档中缺少 doc_id")

            documents = []
            for chunk in chunks:
                if isinstance(chunk, dict):
                    content = chunk.get("content", "")
                    chunk_meta = chunk.get("metadata", {})
                    chunk_id = chunk_meta.get("chunk_id", "") if isinstance(chunk_meta, dict) else ""
                    token_count = chunk_meta.get("token_count") if isinstance(chunk_meta, dict) else None
                    if chunk_id:
                        chunks_info_map[chunk_id] = {"token_count": token_count}
                    documents.append({"content": content, "chunk_id": chunk_id})
                else:
                    documents.append({"content": str(chunk), "chunk_id": ""})
        else:
            raise ValueError(f"不支持的源类型: {source_type}，必须是 'loaded' 或 'chunked'")

        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )

        preprocessed_docs = []
        for i, doc in enumerate(documents):
            content = doc.get("content", "") if isinstance(doc, dict) else str(doc)
            chunk_id = doc.get("chunk_id", "") if isinstance(doc, dict) else ""

            if max_input_length and embedding_model.tokenizer_path:
                original_token_count = count_tokens(content, embedding_model.tokenizer_path)
                if original_token_count > max_input_length:
                    content = truncate_by_tokens(content, max_input_length, embedding_model.tokenizer_path)

            preprocessed_docs.append({
                "content": content,
                "chunk_id": chunk_id,
                "index": i,
            })

        texts = [doc["content"] for doc in preprocessed_docs]

        try:
            embeddings = embedding_strategy.embed_batch(texts, dimension)
            if len(embeddings) != len(preprocessed_docs):
                raise ValueError(
                    f"嵌入结果数量 {len(embeddings)} 与文档数量 {len(preprocessed_docs)} 不匹配"
                )
        except Exception as e:
            self.logger.error("批量生成向量嵌入失败, 错误=%s", str(e))
            raise ValueError(f"生成向量嵌入失败: {str(e)}")

        metadata_id = str(uuid.uuid4()).replace("-", "")

        embedded_items = []
        total_items = len(preprocessed_docs)

        for i, (doc, embedding) in enumerate(zip(preprocessed_docs, embeddings), start=1):
            content = doc["content"]
            word_count = len(content) if content else 0
            chunk_id = doc.get("chunk_id", "")
            chunk_info = chunks_info_map.get(chunk_id, {}) if chunk_id else {}
            token_count = chunk_info.get("token_count")

            if token_count is None:
                token_count = count_tokens(content, embedding_model.tokenizer_path)

            embedding_metadata = EmbeddingDocumentMetadata(
                embedding_id=f"{metadata_id}_{i}",
                ref_chunk_id=chunk_id if chunk_id else None,
                word_count=word_count,
                token_count=token_count,
                dimension=dimension,
                total=total_items,
            )

            item = EmbeddingDocumentItem(
                content=content,
                vector=embedding,
                metadata=embedding_metadata.model_dump(),
            )
            embedded_items.append(item.model_dump())

        def generate_embedded_items():
            for item in embedded_items:
                yield item

        safe_file_name = re.sub(r"[^\w\-]", "_", Path(doc_name).stem) if doc_name else "unknown"
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_filename = f"{safe_file_name}_{timestamp}.jsonl"
        output_path = self.embed_dir / output_filename

        end_time = time.time()
        embed_duration = round(end_time - start_time, 2)
        self.logger.info(
            "[向量嵌入] 状态=完成 提供方=%s 模型=%s 文本数=%d 向量维度=%d 耗时秒=%.3f",
            provider, model_name, total_items, dimension, embed_duration,
        )

        embedding_params = {"dimension": dimension, "max_input_length": max_input_length}

        embedding_info = EmbeddingInfo(
            provider_code=provider,
            provider_name=provider,
            embedding_model=model_name,
            embedding_model_name=embedding_model.model_display_name,
            embedding_params=embedding_params,
            embedding_duration=embed_duration,
            total=total_items,
        )

        result_metadata = EmbeddingMetadata(
            id=metadata_id,
            doc_id=doc_id,
            doc_name=doc_name,
            doc_category=doc_category,
            doc_size=doc_size,
            timestamp=datetime.now().isoformat(),
            source_type="embedding",
            embedding=embedding_info,
        )

        from utils.datahub.file_util import write_jsonl_file_streaming

        write_jsonl_file_streaming(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items_generator=generate_embedded_items(),
            item_type="document"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_metadata.model_dump(),
            "embeddings": embedded_items,
        }

    def embed_document_stream(
        self,
        source_type: str,
        source_id: str,
        provider: str,
        model_name: str,
        dimension: Optional[int] = None,
        max_input_length: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """
        流式执行文档嵌入，按批次输出进度事件

        Args:
            source_type: 源类型
            source_id: 源ID
            provider: 嵌入模型提供商
            model_name: 嵌入模型名称
            dimension: 向量维度
            max_input_length: 最大输入长度
            db: 数据库会话

        Yields:
            Dict: 进度事件或完成事件
        """
        from services.pipeline.engine.embed.factory import EmbeddingStrategyFactory

        start_time = time.time()

        embedding_model = self._get_embedding_model(db, provider, model_name)
        if not embedding_model:
            raise ValueError(f"未找到嵌入模型: {provider}/{model_name}")
        if not embedding_model.is_enabled:
            raise ValueError(f"嵌入模型 {provider}/{model_name} 未启用")

        if dimension is None:
            if not embedding_model.dimensions:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
            dimension = embedding_model.dimensions[0]
        elif dimension not in embedding_model.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {embedding_model.dimensions} 中"
            )

        db_max_input_length = embedding_model.max_input_length
        if max_input_length is None:
            max_input_length = db_max_input_length
        else:
            if db_max_input_length is not None and max_input_length > db_max_input_length:
                raise ValueError(
                    f"提供的最大输入长度 {max_input_length} 超过了数据库中维护的值 {db_max_input_length}"
                )

        chunks_info_map = {}

        if source_type == "loaded":
            source_data = self._load_loaded_document(source_id)
            if not source_data:
                raise ValueError(f"未找到文件ID为 '{source_id}' 的已加载文档")
            documents = source_data.get("documents", [])
            metadata = source_data.get("metadata", {})
            doc_id = metadata.get("doc_id")
            doc_name = metadata.get("doc_name")
            doc_category = metadata.get("doc_category")
            doc_size = metadata.get("doc_size")
            if not doc_id:
                raise ValueError("已加载文档中缺少 doc_id")
            processed_docs = []
            for doc in documents:
                if isinstance(doc, dict):
                    processed_docs.append({"content": doc.get("content", "")})
                else:
                    processed_docs.append({"content": str(doc)})
            documents = processed_docs
        elif source_type == "chunked":
            source_data = self._load_chunked_document(source_id)
            if not source_data:
                raise ValueError(f"未找到切块文件ID为 '{source_id}' 的已切块文档")
            chunks = source_data.get("chunks", [])
            metadata = source_data.get("metadata", {})
            doc_id = metadata.get("doc_id")
            doc_name = metadata.get("doc_name")
            doc_category = metadata.get("doc_category")
            doc_size = metadata.get("doc_size")
            if not doc_id:
                raise ValueError("已切块文档中缺少 doc_id")
            documents = []
            for chunk in chunks:
                if isinstance(chunk, dict):
                    content = chunk.get("content", "")
                    chunk_meta = chunk.get("metadata", {})
                    chunk_id = chunk_meta.get("chunk_id", "") if isinstance(chunk_meta, dict) else ""
                    token_count = chunk_meta.get("token_count") if isinstance(chunk_meta, dict) else None
                    if chunk_id:
                        chunks_info_map[chunk_id] = {"token_count": token_count}
                    documents.append({"content": content, "chunk_id": chunk_id})
                else:
                    documents.append({"content": str(chunk), "chunk_id": ""})
        else:
            raise ValueError(f"不支持的源类型: {source_type}")

        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )

        total_items = len(documents)
        if total_items == 0:
            raise ValueError("没有可嵌入的文档内容")

        # 进入耗时阶段前先推 started 事件，让前端立即从 0/0 转为 0/total
        yield {
            "type": "started",
            "total": total_items,
            "provider": provider,
            "model": model_name,
            "dimension": dimension,
        }

        # 预处理（token 计数 + 截断），按 _PREPROCESS_PROGRESS_STEP 推送进度
        _PREPROCESS_PROGRESS_STEP = 500
        preprocessed_docs = []
        for i, doc in enumerate(documents):
            content = doc.get("content", "") if isinstance(doc, dict) else str(doc)
            chunk_id = doc.get("chunk_id", "") if isinstance(doc, dict) else ""
            if max_input_length and embedding_model.tokenizer_path:
                if count_tokens(content, embedding_model.tokenizer_path) > max_input_length:
                    content = truncate_by_tokens(content, max_input_length, embedding_model.tokenizer_path)
            preprocessed_docs.append({"content": content, "chunk_id": chunk_id, "index": i})

            if (i + 1) % _PREPROCESS_PROGRESS_STEP == 0 or (i + 1) == total_items:
                yield {
                    "type": "preprocessing",
                    "current": i + 1,
                    "total": total_items,
                }

        texts = [doc["content"] for doc in preprocessed_docs]

        # 一次性把全部 texts 交给策略的流式接口，由策略内部按 api_batch_size + 并发
        # 子批粒度乱序到达 yield 进度；如果策略未重写则回退为单次 yield 整批。
        api_batch = getattr(embedding_strategy, "api_batch_size", 10) or 10
        concurrency = getattr(embedding_strategy, "concurrent_threads", 1) or 1
        self.logger.info(
            "[向量嵌入] 状态=开始(流式) 提供方=%s 模型=%s 维度=%d 总文本数=%d api_batch=%d 并发=%d",
            provider, model_name, dimension, total_items, api_batch, concurrency,
        )

        # 按原始位置组装最终向量列表（子批乱序到达）
        embeddings: list = [None] * total_items
        completed = 0
        batch_index = 0
        embed_loop_start = time.time()
        for sub_start, sub_end, sub_embeddings in embedding_strategy.embed_batch_stream(
            texts, dimension
        ):
            for offset, vec in enumerate(sub_embeddings):
                embeddings[sub_start + offset] = vec
            completed += (sub_end - sub_start)
            batch_index += 1
            yield {
                "type": "batch",
                "batch_index": batch_index,
                "current": completed,
                "total": total_items,
                "batch_size": sub_end - sub_start,
                "sub_range": [sub_start, sub_end],
                "latency_ms": round((time.time() - embed_loop_start) * 1000, 1),
            }

        if completed != total_items or any(v is None for v in embeddings):
            raise ValueError(
                f"嵌入结果不完整: 完成 {completed}/{total_items}"
            )

        if len(embeddings) != len(preprocessed_docs):
            raise ValueError(
                f"嵌入结果数量 {len(embeddings)} 与文档数量 {len(preprocessed_docs)} 不匹配"
            )

        metadata_id = str(uuid.uuid4()).replace("-", "")
        embedded_items = []

        for i, (doc, embedding) in enumerate(zip(preprocessed_docs, embeddings), start=1):
            content = doc["content"]
            word_count = len(content) if content else 0
            chunk_id = doc.get("chunk_id", "")
            chunk_info = chunks_info_map.get(chunk_id, {}) if chunk_id else {}
            token_count = chunk_info.get("token_count")
            if token_count is None:
                token_count = count_tokens(content, embedding_model.tokenizer_path)

            embedding_metadata = EmbeddingDocumentMetadata(
                embedding_id=f"{metadata_id}_{i}",
                ref_chunk_id=chunk_id if chunk_id else None,
                word_count=word_count,
                token_count=token_count,
                dimension=dimension,
                total=total_items,
            )
            item = EmbeddingDocumentItem(
                content=content,
                vector=embedding,
                metadata=embedding_metadata.model_dump(),
            )
            embedded_items.append(item.model_dump())

        safe_file_name = re.sub(r"[^\w\-]", "_", Path(doc_name).stem) if doc_name else "unknown"
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_filename = f"{safe_file_name}_{timestamp}.jsonl"
        output_path = self.embed_dir / output_filename

        end_time = time.time()
        embed_duration = round(end_time - start_time, 2)

        embedding_params = {"dimension": dimension, "max_input_length": max_input_length}

        embedding_info = EmbeddingInfo(
            provider_code=provider,
            provider_name=provider,
            embedding_model=model_name,
            embedding_model_name=embedding_model.model_display_name,
            embedding_params=embedding_params,
            embedding_duration=embed_duration,
            total=total_items,
        )

        result_metadata = EmbeddingMetadata(
            id=metadata_id,
            doc_id=doc_id,
            doc_name=doc_name,
            doc_category=doc_category,
            doc_size=doc_size,
            timestamp=datetime.now().isoformat(),
            source_type="embedding",
            embedding=embedding_info,
        )

        from utils.datahub.file_util import write_jsonl_file_streaming

        write_jsonl_file_streaming(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items_generator=(item for item in embedded_items),
            item_type="document",
        )

        yield {
            "type": "done",
            "data": {
                "success": True,
                "file_path": str(output_path),
                "filename": output_filename,
                "metadata": result_metadata.model_dump(),
                "embeddings": embedded_items,
            },
        }

    def _get_embedding_model(self, db: Session, provider: str, model_name: str):
        """从数据库获取嵌入模型配置"""
        from models.embedding_model import EmbeddingModel

        try:
            stmt = select(EmbeddingModel).where(
                EmbeddingModel.provider == provider,
                EmbeddingModel.model_name == model_name,
            )
            result = db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            self.logger.error("查询嵌入模型失败, 错误=%s", str(e))
            raise

    def _load_loaded_document(self, file_id: str) -> Optional[Dict[str, Any]]:
        """加载已加载文档"""
        try:
            from utils.runtime_paths_util import LOAD_DIR
            from utils.datahub.file_util import read_jsonl_file

            if not LOAD_DIR.exists():
                return None

            json_files = [f for f in LOAD_DIR.iterdir() if f.is_file() and f.suffix == ".jsonl"]

            for file_path in json_files:
                try:
                    data = read_jsonl_file(file_path)
                    if data and "metadata" in data:
                        if data["metadata"].get("doc_id") == file_id:
                            if "items" in data and "documents" not in data:
                                return {"metadata": data["metadata"], "documents": data["items"]}
                            return data
                except Exception as e:
                    self.logger.warning("加载文件失败, path=%s, 错误=%s", file_path, str(e))
                    continue

            return None
        except Exception as e:
            self.logger.error("查找已加载文档失败, 错误=%s", str(e))
            raise

    def _load_chunked_document(self, chunk_file_id: str) -> Optional[Dict[str, Any]]:
        """加载已切块文档"""
        try:
            from utils.runtime_paths_util import CHUNK_DIR
            from utils.datahub.file_util import read_jsonl_file, read_jsonl_metadata

            if not CHUNK_DIR.exists():
                return None

            json_files = [f for f in CHUNK_DIR.iterdir() if f.is_file() and f.suffix == ".jsonl"]

            for file_path in json_files:
                try:
                    file_metadata = read_jsonl_metadata(file_path)
                    if file_metadata and file_metadata.get("id") == chunk_file_id:
                        data = read_jsonl_file(file_path)
                        if data:
                            return {"metadata": data["metadata"], "chunks": data["items"]}
                except Exception as e:
                    self.logger.warning("加载文件失败, path=%s, 错误=%s", file_path, str(e))
                    continue

            return None
        except Exception as e:
            self.logger.error("查找已切块文档失败, 错误=%s", str(e))
            raise
