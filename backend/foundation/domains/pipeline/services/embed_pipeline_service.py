"""
文档嵌入服务 - 对已加载或已切块的文档进行向量嵌入
"""

import logging
import math
import re
import time
import uuid
from collections.abc import Generator
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from foundation.domains.pipeline.schemas.dto.load_structure_dto import (
    EmbeddingInfo,
    EmbeddingMetadata,
)
from foundation.utils.tokenizer_util import count_tokens, truncate_by_tokens

logger = logging.getLogger(__name__)


def _l2_normalized_mean(vectors: list) -> list:
    """子块向量逐维均值后 L2 归一化，作为父块向量（mean 模式）"""
    dim = len(vectors[0])
    mean = [sum(vec[d] for vec in vectors) / len(vectors) for d in range(dim)]
    norm = math.sqrt(sum(v * v for v in mean))
    if norm == 0:
        # 理论上子块均为合法向量时不会发生；兜底返回均值本身避免全零向量
        return mean
    return [v / norm for v in mean]


class EmbeddingDocumentService:
    """文档嵌入服务"""

    def __init__(self, embed_dir: Path | None = None):
        """
        初始化嵌入服务

        Args:
            embed_dir: 嵌入文件输出目录，默认从 app.core.config 读取 EMBED_DIR
        """
        if embed_dir is None:
            from foundation.utils.runtime_paths_util import EMBED_DIR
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
        dimension: int | None = None,
        max_input_length: int | None = None,
        db: Session | None = None,
    ) -> dict[str, Any]:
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
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        start_time = time.time()

        embedding_model = self._get_embedding_model(db, provider, model_name)
        if not embedding_model:
            raise ValueError(f"未找到嵌入模型: {provider}/{model_name}")

        if not embedding_model.is_enabled:
            raise ValueError(f"嵌入模型 {provider}/{model_name} 未启用")

        if dimension is None:
            # 缺省取模型默认维度（新增模型表单的「默认参数」model_config_extra.dimensions
            # 优先，回落最大档位），与知识库直配/懒建 Collection 口径一致
            from foundation.domains.pipeline.services.kb_direct_config_service import (
                embedding_default_dimension,
            )

            dimension = embedding_default_dimension(embedding_model)
            if dimension is None:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
        elif dimension not in (embedding_model.dimensions or []):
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
                    processed_docs.append({
                        "content": doc.get("content", ""),
                        "record": doc.get("record") if isinstance(doc.get("record"), dict) else None,
                    })
                else:
                    processed_docs.append({"content": str(doc), "record": None})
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
                    chunk_id = chunk.get("id", "")
                    token_count = chunk.get("token_count")
                    record = chunk.get("record") if isinstance(chunk.get("record"), dict) else None
                    if chunk_id:
                        chunks_info_map[chunk_id] = {
                            "token_count": token_count,
                            "chunk_level": chunk.get("chunk_level"),
                            "parent_id": chunk.get("parent_id"),
                            "child_start": chunk.get("child_start"),
                            "child_end": chunk.get("child_end"),
                            "record": record,
                        }
                    documents.append({"content": content, "chunk_id": chunk_id, "record": record})
                else:
                    documents.append({"content": str(chunk), "chunk_id": "", "record": None})
        else:
            raise ValueError(f"不支持的源类型: {source_type}，必须是 'loaded' 或 'chunked'")

        # 上游产物ID：嵌入产物的来源（切块产物或加载产物）
        upstream_artifact_id = metadata.get("id")

        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,
            "credential_id": getattr(embedding_model, "credential_id", None),
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )

        pc_plan = self._build_parent_child_plan(documents, chunks_info_map, metadata)

        preprocessed_docs = []
        for i, doc in enumerate(documents):
            content = doc.get("content", "") if isinstance(doc, dict) else str(doc)
            chunk_id = doc.get("chunk_id", "") if isinstance(doc, dict) else ""

            if i in pc_plan["mean_parent_indices"]:
                # mean 模式父块不送 embed API，保留全文（父块作为生成上下文须完整）
                pass
            elif max_input_length and embedding_model.tokenizer_path:
                original_token_count = count_tokens(content, embedding_model.tokenizer_path)
                if original_token_count > max_input_length:
                    content = truncate_by_tokens(content, max_input_length, embedding_model.tokenizer_path)

            preprocessed_docs.append({
                "content": content,
                "chunk_id": chunk_id,
                "index": i,
                "record": doc.get("record") if isinstance(doc, dict) else None,
            })

        api_indices = [
            i for i in range(len(preprocessed_docs))
            if i not in pc_plan["mean_parent_indices"]
        ]
        texts = [preprocessed_docs[i]["content"] for i in api_indices]

        embeddings: list = [None] * len(preprocessed_docs)
        try:
            if texts:
                api_embeddings = embedding_strategy.embed_batch(texts, dimension)
                if len(api_embeddings) != len(texts):
                    raise ValueError(
                        f"嵌入结果数量 {len(api_embeddings)} 与文档数量 {len(texts)} 不匹配"
                    )
                for idx, vec in zip(api_indices, api_embeddings, strict=False):
                    embeddings[idx] = vec
        except Exception as e:
            self.logger.error("[加工管道] 批量生成向量嵌入失败, 错误=%s", str(e))
            raise ValueError(f"生成向量嵌入失败: {e!s}") from None

        self._aggregate_parent_vectors(embeddings, pc_plan)
        if pc_plan["mean_parent_indices"]:
            self.logger.info(
                "[向量嵌入] 父子切块: 子块经 API 嵌入=%d 父块均值聚合=%d",
                len(texts), len(pc_plan["mean_parent_indices"]),
            )

        metadata_id = str(uuid.uuid4()).replace("-", "")
        total_items = len(preprocessed_docs)

        embedded_items = self._build_embedded_items(
            preprocessed_docs,
            embeddings,
            chunks_info_map,
            metadata_id,
            dimension,
            embedding_model.tokenizer_path,
            doc_id=doc_id,
        )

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

        from foundation.utils.datahub.file_util import write_jsonl_file_streaming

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
        dimension: int | None = None,
        max_input_length: int | None = None,
        db: Session | None = None,
    ) -> Generator[dict[str, Any], None, None]:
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
        from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

        start_time = time.time()

        embedding_model = self._get_embedding_model(db, provider, model_name)
        if not embedding_model:
            raise ValueError(f"未找到嵌入模型: {provider}/{model_name}")
        if not embedding_model.is_enabled:
            raise ValueError(f"嵌入模型 {provider}/{model_name} 未启用")

        if dimension is None:
            # 缺省取模型默认维度（新增模型表单的「默认参数」model_config_extra.dimensions
            # 优先，回落最大档位），与知识库直配/懒建 Collection 口径一致
            from foundation.domains.pipeline.services.kb_direct_config_service import (
                embedding_default_dimension,
            )

            dimension = embedding_default_dimension(embedding_model)
            if dimension is None:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
        elif dimension not in (embedding_model.dimensions or []):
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
                    processed_docs.append({
                        "content": doc.get("content", ""),
                        "record": doc.get("record") if isinstance(doc.get("record"), dict) else None,
                    })
                else:
                    processed_docs.append({"content": str(doc), "record": None})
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
                    chunk_id = chunk.get("id", "")
                    token_count = chunk.get("token_count")
                    record = chunk.get("record") if isinstance(chunk.get("record"), dict) else None
                    if chunk_id:
                        chunks_info_map[chunk_id] = {
                            "token_count": token_count,
                            "chunk_level": chunk.get("chunk_level"),
                            "parent_id": chunk.get("parent_id"),
                            "child_start": chunk.get("child_start"),
                            "child_end": chunk.get("child_end"),
                            "record": record,
                        }
                    documents.append({"content": content, "chunk_id": chunk_id, "record": record})
                else:
                    documents.append({"content": str(chunk), "chunk_id": "", "record": None})
        else:
            raise ValueError(f"不支持的源类型: {source_type}")

        # 上游产物ID：嵌入产物的来源（切块产物或加载产物）
        upstream_artifact_id = metadata.get("id")

        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,
            "credential_id": getattr(embedding_model, "credential_id", None),
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )

        total_items = len(documents)
        if total_items == 0:
            raise ValueError("没有可嵌入的文档内容")

        pc_plan = self._build_parent_child_plan(documents, chunks_info_map, metadata)
        # mean 模式父块不经 API，进度口径以实际送 API 的文本数为准
        api_total = total_items - len(pc_plan["mean_parent_indices"])

        # 进入耗时阶段前先推 started 事件，让前端立即从 0/0 转为 0/total
        yield {
            "type": "started",
            "total": api_total,
            "total_items": total_items,
            "parent_aggregated": len(pc_plan["mean_parent_indices"]),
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
            if i in pc_plan["mean_parent_indices"]:
                # mean 模式父块不送 embed API，保留全文（父块作为生成上下文须完整）
                pass
            elif max_input_length and embedding_model.tokenizer_path:
                if count_tokens(content, embedding_model.tokenizer_path) > max_input_length:
                    content = truncate_by_tokens(content, max_input_length, embedding_model.tokenizer_path)
            preprocessed_docs.append({
                "content": content,
                "chunk_id": chunk_id,
                "index": i,
                "record": doc.get("record") if isinstance(doc, dict) else None,
            })

            if (i + 1) % _PREPROCESS_PROGRESS_STEP == 0 or (i + 1) == total_items:
                yield {
                    "type": "preprocessing",
                    "current": i + 1,
                    "total": total_items,
                }

        api_indices = [
            i for i in range(len(preprocessed_docs))
            if i not in pc_plan["mean_parent_indices"]
        ]
        texts = [preprocessed_docs[i]["content"] for i in api_indices]

        # 一次性把全部 texts 交给策略的流式接口，由策略内部按 api_batch_size + 并发
        # 子批粒度乱序到达 yield 进度；如果策略未重写则回退为单次 yield 整批。
        api_batch = getattr(embedding_strategy, "api_batch_size", 10) or 10
        concurrency = getattr(embedding_strategy, "concurrent_threads", 1) or 1
        self.logger.info(
            "[向量嵌入] 状态=开始(流式) 提供方=%s 模型=%s 维度=%d 总文本数=%d API文本数=%d api_batch=%d 并发=%d",
            provider, model_name, dimension, total_items, api_total, api_batch, concurrency,
        )

        # 按原始位置组装最终向量列表（子批乱序到达；sub_range 是 texts 的下标，
        # 经 api_indices 映射回原始文档位置）
        embeddings: list = [None] * total_items
        completed = 0
        batch_index = 0
        embed_loop_start = time.time()
        for sub_start, sub_end, sub_payload in embedding_strategy.embed_batch_stream(
            texts, dimension
        ):
            # 策略限流暂停哨兵（dict 载荷）：透传为 rate_limited 事件，不计入进度
            if isinstance(sub_payload, dict):
                yield {"type": "rate_limited", **sub_payload}
                continue
            sub_embeddings = sub_payload
            for offset, vec in enumerate(sub_embeddings):
                embeddings[api_indices[sub_start + offset]] = vec
            completed += (sub_end - sub_start)
            batch_index += 1
            event = {
                "type": "batch",
                "batch_index": batch_index,
                "current": completed,
                "total": api_total,
                "batch_size": sub_end - sub_start,
                "sub_range": [sub_start, sub_end],
                "latency_ms": round((time.time() - embed_loop_start) * 1000, 1),
            }
            metrics = getattr(embedding_strategy, "last_batch_metrics", None)
            if isinstance(metrics, dict):
                event.update(metrics)
            yield event

        if completed != api_total:
            raise ValueError(
                f"嵌入结果不完整: 完成 {completed}/{api_total}"
            )

        self._aggregate_parent_vectors(embeddings, pc_plan)
        if pc_plan["mean_parent_indices"]:
            self.logger.info(
                "[向量嵌入] 父子切块: 子块经 API 嵌入=%d 父块均值聚合=%d",
                api_total, len(pc_plan["mean_parent_indices"]),
            )

        if any(v is None for v in embeddings):
            raise ValueError(
                f"嵌入结果不完整: 完成 {completed}/{api_total}"
            )

        metadata_id = str(uuid.uuid4()).replace("-", "")
        embedded_items = self._build_embedded_items(
            preprocessed_docs,
            embeddings,
            chunks_info_map,
            metadata_id,
            dimension,
            embedding_model.tokenizer_path,
            doc_id=doc_id,
        )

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

        from foundation.utils.datahub.file_util import write_jsonl_file_streaming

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

    def _build_parent_child_plan(
        self,
        documents: list,
        chunks_info_map: dict[str, Any],
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        """
        识别父子切块来源并制定父块向量生成计划

        parent_vector_mode 来自切块阶段透传的 chunk_params：
        - mean（默认）：父块向量 = 其子块向量均值归一化，父块文本不送 embed API
        - embed：父块照常送 embed API（供未来父级召回场景）

        无子块的父块（异常边界）回退为 API 嵌入，保证向量合法。
        """
        chunk_params = (metadata.get("chunk") or {}).get("chunk_params") or {}
        parent_vector_mode = str(chunk_params.get("parent_vector_mode", "mean")).lower()

        children_of: dict[str, list] = {}
        parent_indices: dict[str, int] = {}
        enabled = False
        for i, doc in enumerate(documents):
            chunk_id = doc.get("chunk_id", "") if isinstance(doc, dict) else ""
            info = chunks_info_map.get(chunk_id, {}) if chunk_id else {}
            level = info.get("chunk_level")
            if level == "parent":
                enabled = True
                parent_indices[chunk_id] = i
            elif level == "child":
                enabled = True
                parent_chunk_id = info.get("parent_id")
                if parent_chunk_id:
                    children_of.setdefault(parent_chunk_id, []).append(i)

        mean_parent_indices = set()
        if enabled and parent_vector_mode != "embed":
            for parent_chunk_id, idx in parent_indices.items():
                if children_of.get(parent_chunk_id):
                    mean_parent_indices.add(idx)

        return {
            "enabled": enabled,
            "parent_vector_mode": parent_vector_mode if enabled else None,
            "children_of": children_of,
            "parent_indices": parent_indices,
            "mean_parent_indices": mean_parent_indices,
        }

    def _aggregate_parent_vectors(self, embeddings: list, pc_plan: dict[str, Any]) -> None:
        """mean 模式：用子块向量聚合生成父块向量（原地填充）"""
        for parent_chunk_id, parent_idx in pc_plan["parent_indices"].items():
            if parent_idx not in pc_plan["mean_parent_indices"]:
                continue
            child_vectors = [
                embeddings[ci]
                for ci in pc_plan["children_of"].get(parent_chunk_id, [])
                if embeddings[ci] is not None
            ]
            if not child_vectors:
                raise ValueError(f"父块 {parent_chunk_id} 没有可用的子块向量，无法聚合父块向量")
            embeddings[parent_idx] = _l2_normalized_mean(child_vectors)

    def _build_embedded_items(
        self,
        preprocessed_docs: list,
        embeddings: list,
        chunks_info_map: dict[str, Any],
        metadata_id: str,
        dimension: int,
        tokenizer_path: str | None,
        doc_id: str,
    ) -> list:
        """按原始顺序构建嵌入产物条目，并将子块 parent_id 重写为父块 embedding_id"""
        len(preprocessed_docs)

        # embedding_id 按序号确定，先建父 chunk_id → 父 embedding_id 映射
        parent_embedding_ids: dict[str, str] = {}
        for i, doc in enumerate(preprocessed_docs, start=1):
            chunk_id = doc.get("chunk_id", "")
            info = chunks_info_map.get(chunk_id, {}) if chunk_id else {}
            if info.get("chunk_level") == "parent":
                parent_embedding_ids[chunk_id] = f"{metadata_id}_{i}"

        embedded_items = []
        for i, (doc, embedding) in enumerate(zip(preprocessed_docs, embeddings, strict=False), start=1):
            content = doc["content"]
            word_count = len(content) if content else 0
            chunk_id = doc.get("chunk_id", "")
            chunk_info = chunks_info_map.get(chunk_id, {}) if chunk_id else {}
            token_count = chunk_info.get("token_count")
            if token_count is None:
                token_count = count_tokens(content, tokenizer_path)

            chunk_level = chunk_info.get("chunk_level")
            parent_id = None
            if chunk_level == "child":
                parent_chunk_id = chunk_info.get("parent_id")
                parent_id = parent_embedding_ids.get(parent_chunk_id)
                if parent_id is None:
                    raise ValueError(
                        f"子块 {chunk_id} 的父块 {parent_chunk_id} 不在本次嵌入文件中，父子关系断裂"
                    )

            item = {
                "id": f"{metadata_id}_{i}",
                "content": content,
                "vector": embedding,
                "doc_id": doc_id,
                "ref_chunk_id": chunk_id if chunk_id else None,
                "word_count": word_count,
                "token_count": token_count,
                "dimension": dimension,
                "chunk_level": chunk_level,
                "parent_id": parent_id,
            }
            # 子块在父块全文中的精确字符区间，随嵌入产物透传入库，
            # 供检索阶段父块窗口截取直接定位，无需再靠字符串查找猜测位置
            if chunk_level == "child":
                child_start = chunk_info.get("child_start")
                child_end = chunk_info.get("child_end")
                if child_start is not None and child_end is not None:
                    item["child_start"] = child_start
                    item["child_end"] = child_end
            record = doc.get("record") or chunk_info.get("record")
            if isinstance(record, dict) and record:
                item["record"] = record
            embedded_items.append(item)

        return embedded_items

    def _get_embedding_model(self, db: Session, provider: str, model_name: str):
        """从数据库获取嵌入模型配置"""
        from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig

        try:
            stmt = select(EmbeddingConfig).where(
                EmbeddingConfig.provider == provider,
                EmbeddingConfig.model_name == model_name,
            )
            result = db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            self.logger.error("[加工管道] 查询嵌入模型失败, 错误=%s", str(e))
            raise

    def _load_loaded_document(self, file_id: str) -> dict[str, Any] | None:
        """加载已加载文档"""
        try:
            from foundation.utils.datahub.file_util import read_jsonl_file
            from foundation.utils.runtime_paths_util import LOAD_DIR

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
                    self.logger.warning("[加工管道] 加载文件失败, path=%s, 错误=%s", file_path, str(e))
                    continue

            return None
        except Exception as e:
            self.logger.error("[加工管道] 查找已加载文档失败, 错误=%s", str(e))
            raise

    def _load_chunked_document(self, chunk_file_id: str) -> dict[str, Any] | None:
        """加载已切块文档"""
        try:
            from foundation.utils.datahub.file_util import (
                read_jsonl_file,
                read_jsonl_metadata,
            )
            from foundation.utils.runtime_paths_util import CHUNK_DIR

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
                    self.logger.warning("[加工管道] 加载文件失败, path=%s, 错误=%s", file_path, str(e))
                    continue

            return None
        except Exception as e:
            self.logger.error("[加工管道] 查找已切块文档失败, 错误=%s", str(e))
            raise
