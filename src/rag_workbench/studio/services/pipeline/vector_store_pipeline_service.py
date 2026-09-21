"""
向量存储服务 - 将嵌入文档批量插入向量数据库
"""
import logging
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, Optional

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from rag_workbench.engine.structured.record_util import apply_field_map
from rag_workbench.engine.vector.store.factory import VectorStoreStrategyFactory
from rag_workbench.models.vector_database import VectorDatabase
from rag_workbench.studio.services.pipeline.collection_resource_service import (
    SyncCollectionMetadataService,
)
from rag_workbench.utils.datahub.file_util import write_jsonl_file

logger = logging.getLogger(__name__)


class VectorStoreService:
    """向量存储服务"""

    def __init__(self, embed_dir: Optional[Path] = None, log_dir: Optional[Path] = None):
        """
        初始化向量存储服务

        Args:
            embed_dir: 嵌入文件目录
            log_dir: 日志输出目录
        """
        if embed_dir is None:
            from rag_workbench.utils.runtime_paths_util import EMBED_DIR
            embed_dir = EMBED_DIR
        if log_dir is None:
            from rag_workbench.utils.runtime_paths_util import STORE_LOG_DIR
            log_dir = STORE_LOG_DIR
        self.embed_dir = Path(embed_dir)
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger

    def store_vectors(
        self,
        file_path: str,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        dimension: int,
        batch_size: int = 10,
        db: Optional[Session] = None,
        field_map: Optional[Dict[str, str]] = None,
        schema_types: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        将嵌入文档批量存储到向量数据库（流式读取，节省内存）

        Args:
            file_path: 嵌入文档文件路径（JSONL 格式）
            provider: 向量数据库提供商
            vector_db_name: 向量数据库名称
            collection_name: Collection 名称
            dimension: 向量维度
            batch_size: 批量大小（默认 10）
            db: 数据库会话

        Returns:
            Dict[str, Any]: 存储结果
        """
        start_time = time.time()

        vector_db = self._get_vector_database(db, provider, vector_db_name)
        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        embedded_file = Path(file_path)
        if not embedded_file.exists():
            raise ValueError(f"嵌入文档文件不存在: {file_path}")
        if embedded_file.suffix != ".jsonl":
            raise ValueError(f"文件格式不正确，期望 .jsonl，实际: {embedded_file.suffix}")

        metadata = self._read_metadata_from_file(embedded_file)
        if not metadata:
            raise ValueError(f"无法读取嵌入文档 metadata: {file_path}")

        embedded_dimension = metadata.get("embedding", {}).get("embedding_params", {}).get("dimension")
        if embedded_dimension and embedded_dimension != dimension:
            self.logger.warning(
                "请求的维度 %d 与嵌入文档的维度 %d 不匹配，将使用嵌入文档的维度",
                dimension, embedded_dimension,
            )
            dimension = embedded_dimension

        total_count = metadata.get("embedding", {}).get("total", 0)
        config = self._parse_vector_db_parameters(vector_db.parameters)
        strategy = VectorStoreStrategyFactory.get_strategy(vector_db_name, config)

        is_parent_child = self._detect_parent_child(embedded_file)
        if is_parent_child:
            self._precheck_parent_child(strategy, collection_name)

        # 在入库前读取 collection_metadata 中的混合检索开关；建表时已写入
        metadata_service = SyncCollectionMetadataService(db) if db is not None else None
        enable_hybrid_search = False
        if metadata_service is not None:
            try:
                enable_hybrid_search = metadata_service.is_hybrid_enabled(
                    provider, vector_db_name, collection_name
                )
            except Exception as e:
                self.logger.warning("读取 enable_hybrid_search 失败，按 False 处理, 错误=%s", e)

        stored_count = 0
        failed_count = 0
        batch_results = []
        processed_count = 0

        for batch_index, batch_items in enumerate(
            self._read_embedded_document_in_batches(embedded_file, batch_size), start=1
        ):
            if not batch_items:
                continue

            try:
                prepared_items = self._prepare_store_items(batch_items, field_map, schema_types)
                success_count = strategy.batch_insert_vectors(
                    collection_name, prepared_items, dimension,
                    enable_hybrid_search=enable_hybrid_search,
                )
                stored_count += success_count
                processed_count += len(batch_items)
                batch_results.append({
                    "batch_index": batch_index,
                    "success_count": success_count,
                    "failed_count": 0,
                    "batch_size": len(batch_items)
                })
            except Exception as e:
                self.logger.error("批次 %d 存储失败, 错误=%s", batch_index, str(e), exc_info=True)
                failed_count += len(batch_items)
                processed_count += len(batch_items)
                batch_results.append({
                    "batch_index": batch_index,
                    "success_count": 0,
                    "failed_count": len(batch_items),
                    "error": str(e),
                    "batch_size": len(batch_items)
                })

        if total_count == 0 or processed_count != total_count:
            total_count = processed_count

        if stored_count > 0:
            try:
                strategy.flush(collection_name)
            except Exception as flush_error:
                self.logger.warning("刷新数据失败（不影响已插入的数据）, 错误=%s", str(flush_error))

            try:
                embedding_info = metadata.get("embedding", {})
                provider_code = embedding_info.get("provider_code")
                embedding_model = embedding_info.get("embedding_model")
                embedding_model_name = embedding_info.get("embedding_model_name")

                if provider_code and embedding_model and metadata_service is not None:
                    metadata_service.upsert_collection_metadata(
                        provider=provider,
                        vector_db_name=vector_db_name,
                        collection_name=collection_name,
                        embedding_provider=provider_code,
                        embedding_model=embedding_model,
                        embedding_model_name=embedding_model_name,
                        dimension=dimension,
                        enable_parent_child=True if is_parent_child else None,
                    )
            except Exception as meta_error:
                self.logger.warning(
                    "更新 Collection metadata 失败（不影响已存储的数据）, 错误=%s", str(meta_error)
                )

        end_time = time.time()
        duration = round(end_time - start_time, 2)
        success_rate = round((stored_count / total_count * 100), 2) if total_count > 0 else 0
        batch_count = len(batch_results)
        store_id = str(uuid.uuid4()).replace("-", "")
        source_id = metadata.get("id", "unknown")

        log_file_path = self._write_store_log(
            store_id=store_id,
            source_id=source_id,
            collection_name=collection_name,
            provider=provider,
            vector_db_name=vector_db_name,
            dimension=dimension,
            total_count=total_count,
            stored_count=stored_count,
            failed_count=failed_count,
            duration=duration,
            success_rate=success_rate,
            batch_size=batch_size,
            batch_count=batch_count,
            batch_results=batch_results,
        )

        return {
            "success": True,
            "store_id": store_id,
            "source_id": source_id,
            "collection_name": collection_name,
            "provider": provider,
            "vector_db_name": vector_db_name,
            "dimension": dimension,
            "total_vectors": total_count,
            "stored_count": stored_count,
            "failed_count": failed_count,
            "duration": duration,
            "success_rate": success_rate,
            "batch_size": batch_size,
            "batch_count": batch_count,
            "log_file": str(log_file_path),
        }

    @staticmethod
    def _progress_metrics(start_time: float, stored_count: int, total_count: int) -> Dict[str, float]:
        """批次事件的速率指标，字段名与嵌入批次事件保持一致，publish 会透传给前端。"""
        elapsed_ms = max((time.time() - start_time) * 1000, 1.0)
        throughput = stored_count / (elapsed_ms / 1000)
        remaining = max(total_count - stored_count, 0)
        return {
            "elapsed_ms": round(elapsed_ms, 1),
            "throughput_per_second": round(throughput, 2),
            "eta_seconds": round(remaining / throughput, 1) if throughput else 0,
        }

    def store_vectors_stream(
        self,
        file_path: str,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        dimension: int,
        batch_size: int = 10,
        db: Optional[Session] = None,
        field_map: Optional[Dict[str, str]] = None,
        schema_types: Optional[Dict[str, str]] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """
        将嵌入文档批量存储到向量数据库（SSE 流式版本）

        Args:
            file_path: 嵌入文档文件路径
            provider: 向量数据库提供商
            vector_db_name: 向量数据库名称
            collection_name: Collection 名称
            dimension: 向量维度
            batch_size: 批量大小
            db: 数据库会话

        Yields:
            Dict[str, Any]: 每批次的进度事件
        """
        start_time = time.time()

        vector_db = self._get_vector_database(db, provider, vector_db_name)
        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        embedded_file = Path(file_path)
        if not embedded_file.exists():
            raise ValueError(f"嵌入文档文件不存在: {file_path}")

        metadata = self._read_metadata_from_file(embedded_file)
        if not metadata:
            raise ValueError(f"无法读取嵌入文档 metadata: {file_path}")

        embedded_dimension = metadata.get("embedding", {}).get("embedding_params", {}).get("dimension")
        if embedded_dimension and embedded_dimension != dimension:
            dimension = embedded_dimension

        total_count = metadata.get("embedding", {}).get("total", 0)
        config = self._parse_vector_db_parameters(vector_db.parameters)
        strategy = VectorStoreStrategyFactory.get_strategy(vector_db_name, config)

        is_parent_child = self._detect_parent_child(embedded_file)
        if is_parent_child:
            self._precheck_parent_child(strategy, collection_name)

        metadata_service = SyncCollectionMetadataService(db) if db is not None else None
        enable_hybrid_search = False
        if metadata_service is not None:
            try:
                enable_hybrid_search = metadata_service.is_hybrid_enabled(
                    provider, vector_db_name, collection_name
                )
            except Exception as e:
                self.logger.warning("读取 enable_hybrid_search 失败，按 False 处理, 错误=%s", e)

        stored_count = 0
        failed_count = 0
        batch_count = 0
        processed_count = 0

        # 任务启动即下发 started 事件，前端点击后立刻能看到 0/N 的初始进度
        yield {
            "type": "started",
            "current": 0,
            "total_count": total_count,
        }

        for batch_index, batch_items in enumerate(
            self._read_embedded_document_in_batches(embedded_file, batch_size), start=1
        ):
            if not batch_items:
                continue

            try:
                prepared_items = self._prepare_store_items(batch_items, field_map, schema_types)
                success_count = strategy.batch_insert_vectors(
                    collection_name, prepared_items, dimension,
                    enable_hybrid_search=enable_hybrid_search,
                )
                stored_count += success_count
                processed_count += len(batch_items)
                batch_count += 1
                yield {
                    "type": "batch",
                    "batch_index": batch_index,
                    "stored_count": stored_count,
                    "total_count": max(total_count, processed_count),
                    "batch_size": len(batch_items),
                    **self._progress_metrics(start_time, stored_count, max(total_count, processed_count)),
                }
            except Exception as e:
                self.logger.error("批次 %d 存储失败, 错误=%s", batch_index, str(e), exc_info=True)
                failed_count += len(batch_items)
                processed_count += len(batch_items)
                batch_count += 1
                # 失败原因随事件下发，前端可见，不再静默吞掉
                yield {
                    "type": "batch",
                    "batch_index": batch_index,
                    "stored_count": stored_count,
                    "total_count": max(total_count, processed_count),
                    "batch_size": len(batch_items),
                    "failed_in_batch": len(batch_items),
                    "error": str(e),
                    **self._progress_metrics(start_time, stored_count, max(total_count, processed_count)),
                }

            # 定期输出进度日志，便于服务端观测长任务
            if batch_index % 50 == 0:
                elapsed = time.time() - start_time
                rate = processed_count / elapsed if elapsed > 0 else 0.0
                self.logger.info(
                    "向量写入进度 collection=%s 批次=%d 进度=%d/%d 失败=%d 速率=%.0f条/秒",
                    collection_name, batch_index, processed_count,
                    max(total_count, processed_count), failed_count, rate,
                )

        if total_count == 0 or processed_count != total_count:
            total_count = processed_count

        if stored_count > 0:
            try:
                strategy.flush(collection_name)
            except Exception as flush_error:
                self.logger.warning("刷新数据失败, 错误=%s", str(flush_error))

            try:
                embedding_info = metadata.get("embedding", {})
                provider_code = embedding_info.get("provider_code")
                embedding_model = embedding_info.get("embedding_model")
                embedding_model_name = embedding_info.get("embedding_model_name")

                if provider_code and embedding_model and metadata_service is not None:
                    metadata_service.upsert_collection_metadata(
                        provider=provider,
                        vector_db_name=vector_db_name,
                        collection_name=collection_name,
                        embedding_provider=provider_code,
                        embedding_model=embedding_model,
                        embedding_model_name=embedding_model_name,
                        dimension=dimension,
                        enable_parent_child=True if is_parent_child else None,
                    )
            except Exception as meta_error:
                self.logger.warning("更新 Collection metadata 失败, 错误=%s", str(meta_error))

        yield {
            "type": "done",
            "stored_count": stored_count,
            "total_count": total_count,
            "failed_count": failed_count,
            "duration": round(time.time() - start_time, 2),
        }

    def _get_vector_database(
        self,
        db: Session,
        provider: str,
        vector_db_name: str
    ) -> Optional[VectorDatabase]:
        """从数据库获取向量数据库配置"""
        stmt = select(VectorDatabase).where(
            and_(
                VectorDatabase.provider == provider,
                VectorDatabase.vector_db_name == vector_db_name
            )
        )
        result = db.execute(stmt)
        return result.scalar_one_or_none()

    def _detect_parent_child(self, file_path: Path, sample_size: int = 50) -> bool:
        """
        探测嵌入文件是否来自父子切块（采样前 N 条 item 的 metadata.chunk_level）

        父子切块产物中父块在文件最前部，采样足以判定。
        """
        import json

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                f.readline()  # 跳过 metadata 行
                for _ in range(sample_size):
                    line = f.readline()
                    if not line:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        line_data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if line_data.get("type") != "document":
                        continue
                    if line_data.get("chunk_level"):
                        return True
            return False
        except Exception as e:
            self.logger.warning("父子切块探测失败，按普通入库处理, path=%s, 错误=%s", file_path, str(e))
            return False

    def _precheck_parent_child(self, strategy, collection_name: str) -> None:
        """父子切块入库预检：在写入任何数据前确认集合可承载关联字段，避免半量入库"""
        if not strategy.supports_parent_child_fields(collection_name):
            raise ValueError(
                f"集合 '{collection_name}' 不支持父子切块字段（chunk_level/parent_id）："
                "集合未声明这两个字段且未开启 dynamic field。"
                "请重建集合（建表时勾选『父子切块』或开启 enable_dynamic_field）后再入库"
            )

    def _read_metadata_from_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """只读取 JSONL 文件的第一行 metadata"""
        try:
            import json

            with open(file_path, 'r', encoding='utf-8') as f:
                first_line = f.readline()
                if not first_line:
                    return None

                line_data = json.loads(first_line.strip())
                if line_data.get("type") == "metadata":
                    return {k: v for k, v in line_data.items() if k != "type"}

            return None
        except Exception as e:
            self.logger.error("读取 metadata 失败, path=%s, 错误=%s", file_path, str(e))
            return None

    @staticmethod
    def _prepare_store_items(
        batch_items: list,
        field_map: Optional[Dict[str, str]] = None,
        schema_types: Optional[Dict[str, str]] = None,
    ) -> list:
        """列投射后去掉 record，避免把嵌套对象写入向量库。"""
        return [apply_field_map(item, field_map, schema_types) for item in batch_items]

    def _read_embedded_document_in_batches(self, file_path: Path, batch_size: int):
        """流式读取嵌入文档，按批次返回数据"""
        import json

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                f.readline()

                batch = []
                line_num = 1

                for line in f:
                    line_num += 1
                    line = line.strip()

                    if not line:
                        continue

                    try:
                        line_data = json.loads(line)
                        if line_data.get("type") == "document":
                            batch.append({k: v for k, v in line_data.items() if k != "type"})

                            if len(batch) >= batch_size:
                                yield batch
                                batch = []

                    except json.JSONDecodeError as e:
                        self.logger.warning("跳过无效行 %d, 错误=%s", line_num, str(e))
                        continue

                if batch:
                    yield batch

        except Exception as e:
            self.logger.error("读取嵌入文档失败, path=%s, 错误=%s", file_path, str(e))
            raise

    def _parse_vector_db_parameters(self, parameters: list) -> Dict[str, Any]:
        """将参数列表转换为字典"""
        if isinstance(parameters, dict):
            return parameters

        config = {}
        if isinstance(parameters, list):
            for param in parameters:
                if isinstance(param, dict) and "name" in param and "value" in param:
                    config[param["name"]] = param["value"]

        return config

    def _write_store_log(
        self,
        store_id: str,
        source_id: str,
        collection_name: str,
        provider: str,
        vector_db_name: str,
        dimension: int,
        total_count: int,
        stored_count: int,
        failed_count: int,
        duration: float,
        success_rate: float,
        batch_size: int,
        batch_count: int,
        batch_results: list,
    ) -> Path:
        """写入向量存储操作日志"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        log_file = self.log_dir / f"{timestamp}_{collection_name}.jsonl"

        log_metadata = {
            "store_id": store_id,
            "source_id": source_id,
            "collection_name": collection_name,
            "provider": provider,
            "vector_db_name": vector_db_name,
            "dimension": dimension,
            "total_vectors": total_count,
            "stored_count": stored_count,
            "failed_count": failed_count,
            "duration": duration,
            "success_rate": success_rate,
            "batch_size": batch_size,
            "batch_count": batch_count,
            "timestamp": datetime.now().isoformat(),
        }

        log_items = [{"type": "batch", "data": result} for result in batch_results]

        try:
            write_jsonl_file(
                file_path=log_file,
                metadata=log_metadata,
                items=log_items,
                item_type="batch"
            )
            return log_file
        except Exception as e:
            self.logger.error("写入操作日志失败, 错误=%s", str(e))
            return log_file
