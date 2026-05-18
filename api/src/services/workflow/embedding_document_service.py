"""
文档嵌入服务 - 对已加载或已切块的文档进行向量嵌入
"""

import math
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import EMBED_DIR, LOAD_DIR
from src.core.logging import setup_logger
from src.models.embedding_model import EmbeddingModel
from src.schemas.common.document_structure import (
    EmbeddingDocumentItem,
    EmbeddingDocumentMetadata,
    EmbeddingInfo,
    EmbeddingMetadata,
)
from src.services.workflow.embedding.factory import EmbeddingStrategyFactory
from src.utils.tokenizer_utils import count_tokens, truncate_by_tokens

class EmbeddingDocumentService:
    """文档嵌入服务"""

    def __init__(self):
        self.embed_dir = EMBED_DIR
        self.embed_dir.mkdir(parents=True, exist_ok=True)
        self.logger = setup_logger(__name__)

    def embed_document(
        self,
        source_type: str,  # "loaded" or "chunked"
        source_id: str,  # file_id for loaded, chunk_file_id for chunked
        provider: str,
        model_name: str,
        dimension: Optional[int] = None,
        max_input_length: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        对已加载或已切块的文档进行向量嵌入

        Args:
            source_type: 源类型，"loaded" 表示已加载文档，"chunked" 表示已切块文档
            source_id: 源ID，对于 loaded 类型是 file_id，对于 chunked 类型是 chunk_file_id
            provider: 嵌入模型提供商
            model_name: 嵌入模型名称
            dimension: 向量维度（可选，默认使用模型第一个维度）
            max_input_length: 最大输入长度（可选，整数，默认使用数据库中维护的对应模型的 max_input_length，提供的值不得超过数据库中的值）
            db: 数据库会话（必须提供）

        Returns:
            Dict[str, Any]: 嵌入结果，包含保存的文件路径和嵌入信息
        """
        start_time = time.time()

        # 1. 获取嵌入模型配置
        embedding_model = self._get_embedding_model(db, provider, model_name)
        if not embedding_model:
            raise ValueError(f"未找到嵌入模型: {provider}/{model_name}")

        if not embedding_model.is_enabled:
            raise ValueError(f"嵌入模型 {provider}/{model_name} 未启用")

        # 确定使用的维度
        if dimension is None:
            # 使用模型默认维度（第一个值）
            if not embedding_model.dimensions:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
            dimension = embedding_model.dimensions[0]
        elif dimension not in embedding_model.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {embedding_model.dimensions} 中"
            )

        # 确定使用的最大输入长度
        db_max_input_length = embedding_model.max_input_length
        if max_input_length is None:
            # 使用数据库中的 max_input_length
            max_input_length = db_max_input_length
        else:
            # 验证提供的值不能超过数据库中的值
            if db_max_input_length is not None and max_input_length > db_max_input_length:
                raise ValueError(
                    f"提供的最大输入长度 {max_input_length} 超过了数据库中维护的值 {db_max_input_length}"
                )

        self.logger.info(
            "[向量嵌入] 状态=开始 提供方=%s 模型=%s 维度=%s 源类型=%s 源ID=%s",
            provider, model_name, dimension, source_type, source_id,
        )

        # 2. 加载源文档数据
        chunks_info_map = {}  # 用于存储 chunk_id 到完整信息的映射（仅用于 chunked 源）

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

            # 将新的 document 结构转换为处理格式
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

            # 将 chunks 转换为 documents 格式，并提取完整信息
            documents = []
            for chunk in chunks:
                if isinstance(chunk, dict):
                    content = chunk.get("content", "")
                    chunk_metadata = chunk.get("metadata", {})
                    chunk_id = chunk_metadata.get("chunk_id", "") if isinstance(chunk_metadata, dict) else ""
                    token_count = chunk_metadata.get("token_count") if isinstance(chunk_metadata, dict) else None
                    # 建立 chunk_id 到完整信息的映射（用于后续复制）
                    if chunk_id:
                        chunks_info_map[chunk_id] = {
                            "token_count": token_count,
                        }
                    documents.append({"content": content, "chunk_id": chunk_id})
                else:
                    documents.append({"content": str(chunk), "chunk_id": ""})
        else:
            raise ValueError(f"不支持的源类型: {source_type}，必须是 'loaded' 或 'chunked'")

        # 3. 创建嵌入策略实例
        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": max_input_length,  # 使用处理后的 max_input_length（可能是数据库值或用户指定值）
            "tokenizer_path": embedding_model.tokenizer_path,  # 添加 tokenizer_path
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )

        # 4. 批量预处理文档（截断文本）
        preprocessed_docs = []
        for i, doc in enumerate(documents):
            content = doc.get("content", "") if isinstance(doc, dict) else str(doc)
            chunk_id = doc.get("chunk_id", "") if isinstance(doc, dict) else ""

            # 根据 max_input_length 截断文本（如果设置了）
            # 只有当 tokenizer_path 不为空时才进行预截断
            # 对于 HuggingFace 模型，如果没有设置 tokenizer_path，让策略使用自己的 tokenizer 处理
            if max_input_length and embedding_model.tokenizer_path:
                original_token_count = count_tokens(content, embedding_model.tokenizer_path)
                if original_token_count > max_input_length:
                    content = truncate_by_tokens(content, max_input_length, embedding_model.tokenizer_path)

            preprocessed_docs.append({
                "content": content,  # 保存截断后的文本，与实际用于生成 embedding 的文本一致
                "chunk_id": chunk_id,  # 保存 chunk_id，用于后续复制 schema
                "index": i,  # 保存原始索引，用于后续组装结果
            })

        # 5. 批量生成向量嵌入
        texts = [doc["content"] for doc in preprocessed_docs]

        try:
            # 使用策略层的批量嵌入方法（内部会使用多线程并发）
            embeddings = embedding_strategy.embed_batch(texts, dimension)

            if len(embeddings) != len(preprocessed_docs):
                raise ValueError(
                    f"嵌入结果数量 {len(embeddings)} 与文档数量 {len(preprocessed_docs)} 不匹配"
                )
        except Exception as e:
            self.logger.error(f"批量生成向量嵌入失败: {str(e)}")
            raise ValueError(f"生成向量嵌入失败: {str(e)}")

        # 6. 生成 metadata 的 id
        metadata_id = str(uuid.uuid4()).replace("-", "")  # metadata的唯一主键ID

        # 7. 组装结果 - 使用 Pydantic 模型构建 embedding 项
        # embedding_id 格式：{id}_{从1自增}
        embedded_items = []
        total_items = len(preprocessed_docs)

        for i, (doc, embedding) in enumerate(zip(preprocessed_docs, embeddings), start=1):
            content = doc["content"]
            word_count = len(content) if content else 0

            # 从 chunk 复制信息（如果是 chunked 源）
            chunk_id = doc.get("chunk_id", "")
            chunk_info = chunks_info_map.get(chunk_id, {}) if chunk_id else {}
            token_count = chunk_info.get("token_count")

            # 如果 token_count 为空，则重新计算
            if token_count is None:
                token_count = count_tokens(content, embedding_model.tokenizer_path)

            # 构建 metadata 子对象
            embedding_metadata = EmbeddingDocumentMetadata(
                embedding_id=f"{metadata_id}_{i}",
                ref_chunk_id=chunk_id if chunk_id else None,
                word_count=word_count,
                token_count=token_count,
                dimension=dimension,
                total=total_items,
            )

            # 构建 EmbeddingDocumentItem
            item = EmbeddingDocumentItem(
                content=content,
                vector=embedding,
                metadata=embedding_metadata.model_dump(),
            )
            embedded_items.append(item.model_dump())

        # 创建生成器函数，用于流式写入
        def generate_embedded_items():
            """生成器函数，用于流式写入"""
            for item in embedded_items:
                yield item

        # 8. 生成文件名
        safe_file_name = re.sub(r"[^\w\-]", "_", Path(doc_name).stem) if doc_name else "unknown"
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_filename = f"{safe_file_name}_{timestamp}.jsonl"
        output_path = self.embed_dir / output_filename

        # 9. 计算耗时
        end_time = time.time()
        embed_duration = round(end_time - start_time, 2)
        self.logger.info(
            "[向量嵌入] 状态=完成 提供方=%s 模型=%s 文本数=%d 向量维度=%d 耗时秒=%.3f",
            provider, model_name, total_items, dimension, embed_duration,
        )

        # 10. 构建 embedding_params（从模型配置中提取）
        embedding_params = {
            "dimension": dimension,
            "max_input_length": max_input_length,
        }

        # 11. 构建 metadata - 使用 Pydantic 模型
        embedding_info = EmbeddingInfo(
            provider_code=provider,
            provider_name=provider,  # 提供商名称（可以从配置中获取，这里先用 provider）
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

        # 12. 流式写入 JSONL 格式文件（将 Pydantic 模型转换为字典）
        from src.utils.file_utils import write_jsonl_file_streaming

        write_jsonl_file_streaming(
            file_path=output_path,
            metadata=result_metadata.model_dump(),
            items_generator=generate_embedded_items(),
            item_type="document"  # 注意：JSONL 格式中 type=document
        )

        # 13. 返回结果（embedded_items 已在流式写入时构建）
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
        流式执行文档嵌入，按批次输出进度事件。
        """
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
                    chunk_metadata = chunk.get("metadata", {})
                    chunk_id = chunk_metadata.get("chunk_id", "") if isinstance(chunk_metadata, dict) else ""
                    token_count = chunk_metadata.get("token_count") if isinstance(chunk_metadata, dict) else None
                    if chunk_id:
                        chunks_info_map[chunk_id] = {
                            "token_count": token_count,
                        }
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
        total_items = len(texts)
        if total_items == 0:
            raise ValueError("没有可嵌入的文档内容")

        batch_size = getattr(embedding_strategy, "api_batch_size", 10) or 10
        self.logger.info(
            "[向量嵌入] 状态=开始(流式) 提供方=%s 模型=%s 维度=%d 总文本数=%d batch_size=%d",
            provider, model_name, dimension, total_items, batch_size,
        )
        embeddings: list[list[float]] = []

        for batch_index, start in enumerate(range(0, total_items, batch_size), start=1):
            batch_texts = texts[start:start + batch_size]
            batch_start = time.time()
            batch_embeddings = embedding_strategy.embed_batch(batch_texts, dimension)
            embeddings.extend(batch_embeddings)
            batch_elapsed = time.time() - batch_start
            yield {
                "type": "batch",
                "batch_index": batch_index,
                "batch_total": math.ceil(total_items / batch_size),
                "current": min(len(embeddings), total_items),
                "total": total_items,
                "batch_size": len(batch_texts),
                "latency_ms": round(batch_elapsed * 1000, 1),
            }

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

        embedding_params = {
            "dimension": dimension,
            "max_input_length": max_input_length,
        }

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

        from src.utils.file_utils import write_jsonl_file_streaming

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

    def _get_embedding_model(
        self, db: Session, provider: str, model_name: str
    ) -> Optional[EmbeddingModel]:
        """
        从数据库获取嵌入模型配置

        Args:
            db: 数据库会话
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            EmbeddingModel: 嵌入模型对象，如果不存在则返回 None
        """
        try:
            stmt = select(EmbeddingModel).where(
                EmbeddingModel.provider == provider,
                EmbeddingModel.model_name == model_name,
            )
            result = db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            self.logger.error(f"查询嵌入模型失败: {str(e)}")
            raise

    def _load_loaded_document(self, file_id: str) -> Optional[Dict[str, Any]]:
        """
        加载已加载文档（兼容 JSON 和 JSONL 格式）

        Args:
            file_id: 文件ID（UUID，无横线）

        Returns:
            包含文档数据的字典，如果不存在则返回 None
        """
        try:
            from src.utils.file_utils import read_jsonl_file

            if not LOAD_DIR.exists():
                return None

            json_files = [
                f for f in LOAD_DIR.iterdir() 
                if f.is_file() and f.suffix == ".jsonl"
            ]

            for file_path in json_files:
                try:
                    # 使用 read_jsonl_file 读取 JSONL 格式
                    data = read_jsonl_file(file_path)
                    if data and "metadata" in data:
                        metadata = data["metadata"]
                        if metadata.get("doc_id") == file_id:
                            # 统一返回格式：将 items 转换为 documents（如果是 loaded 文档）
                            if "items" in data and "documents" not in data:
                                return {
                                    "metadata": data["metadata"],
                                    "documents": data["items"]
                                }
                            return data
                except Exception as e:
                    self.logger.warning(f"加载文件失败: {file_path}, 错误: {str(e)}")
                    continue

            return None
        except Exception as e:
            self.logger.error(f"查找已加载文档失败: {str(e)}")
            raise

    def _load_chunked_document(self, chunk_file_id: str) -> Optional[Dict[str, Any]]:
        """
        加载已切块文档

        Args:
            chunk_file_id: 切块文件ID（UUID，无横线）

        Returns:
            包含切块数据的字典，如果不存在则返回 None
        """
        try:
            from src.services.workflow.chunk_document_service import CHUNK_DIR

            if not CHUNK_DIR.exists():
                return None

            json_files = [
                f for f in CHUNK_DIR.iterdir() 
                if f.is_file() and f.suffix == ".jsonl"
            ]

            for file_path in json_files:
                try:
                    from src.utils.file_utils import read_jsonl_file, read_jsonl_metadata

                    # 先快速检查 metadata
                    metadata = read_jsonl_metadata(file_path)
                    # 使用 id 字段匹配（新的metadata设计中，id 是唯一主键）
                    if metadata and metadata.get("id") == chunk_file_id:
                        # 读取完整数据
                        data = read_jsonl_file(file_path)
                        if data:
                            return {
                                "metadata": data["metadata"],
                                "chunks": data["items"]
                            }

                except Exception as e:
                    self.logger.warning(f"加载文件失败: {file_path}, 错误: {str(e)}")
                    continue

            return None
        except Exception as e:
            self.logger.error(f"查找已切块文档失败: {str(e)}")
            raise
