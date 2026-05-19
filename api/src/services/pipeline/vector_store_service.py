"""
向量存储服务 - 将嵌入文档批量插入向量数据库
"""
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, Optional

from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from src.core.config import EMBED_DIR, STORE_LOG_DIR
from src.core.logging import setup_logger
from src.models.vector_database import VectorDatabase
from src.services.resource.collection_metadata_service import SyncCollectionMetadataService
from src.services.pipeline.engine.vector_store.factory import VectorStoreStrategyFactory
from src.utils.file_utils import read_jsonl_file, write_jsonl_file

class VectorStoreService:
    """向量存储服务"""

    def __init__(self):
        self.embed_dir = EMBED_DIR
        self.log_dir = STORE_LOG_DIR
        self.logger = setup_logger(__name__)

    def store_vectors(
        self,
        file_path: str,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        dimension: int,
        batch_size: int = 10,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        将嵌入文档批量存储到向量数据库（流式读取，节省内存）

        充分利用 JSONL 文件的流式特性：
        1. 只读取第一行获取 metadata（避免加载全部数据）
        2. 按批次流式读取文档内容（从第2行开始）
        3. 读取一批，处理一批，释放内存
        4. 适合处理大规模向量数据（数万甚至数十万向量）

        Args:
            file_path: 嵌入文档文件路径（JSONL 格式）
            provider: 向量数据库提供商
            vector_db_name: 向量数据库名称
            collection_name: Collection 名称
            dimension: 向量维度
            batch_size: 批量大小（默认 10，每次读取并插入的向量数）
            db: 数据库会话

        Returns:
            Dict[str, Any]: 存储结果，包含存储统计信息和日志文件路径
        """
        start_time = time.time()

        # 1. 获取向量数据库配置
        vector_db = self._get_vector_database(db, provider, vector_db_name)
        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        # 2. 验证文件有效性
        embedded_file = Path(file_path)
        if not embedded_file.exists():
            raise ValueError(f"嵌入文档文件不存在: {file_path}")
        if embedded_file.suffix != ".jsonl":
            raise ValueError(f"文件格式不正确，期望 .jsonl，实际: {embedded_file.suffix}")

        # 3. 读取并验证 metadata（只读第一行，避免加载全部数据）
        metadata = self._read_metadata_from_file(embedded_file)
        if not metadata:
            raise ValueError(f"无法读取嵌入文档 metadata: {file_path}")

        # 4. 验证维度匹配
        embedded_dimension = metadata.get("embedding", {}).get("embedding_params", {}).get("dimension")
        if embedded_dimension:
            if embedded_dimension != dimension:
                self.logger.warning(
                    f"请求的维度 {dimension} 与嵌入文档的维度 {embedded_dimension} 不匹配，将使用嵌入文档的维度"
                )
                dimension = embedded_dimension
        else:
            self.logger.warning("metadata 中未找到维度信息，使用请求的维度")

        # 5. 获取总向量数（从 metadata 中获取，避免扫描整个文件）
        total_count = metadata.get("embedding", {}).get("total", 0)
        if total_count == 0:
            self.logger.warning("metadata 中未找到总向量数，将在处理过程中计数")

        # 6. 解析向量数据库配置参数
        config = self._parse_vector_db_parameters(vector_db.parameters)

        # 7. 创建策略实例
        strategy = VectorStoreStrategyFactory.get_strategy(vector_db_name, config)

        # 8. 流式读取并批量处理向量（充分利用 JSONL 流式特性，节省内存）
        stored_count = 0
        failed_count = 0
        batch_results = []
        processed_count = 0  # 实际处理的向量数

        for batch_index, batch_items in enumerate(
            self._read_embedded_document_in_batches(embedded_file, batch_size), start=1
        ):
            if not batch_items:
                continue

            try:
                # 调用策略批量插入
                success_count = strategy.batch_insert_vectors(
                    collection_name,
                    batch_items,
                    dimension
                )

                stored_count += success_count
                processed_count += len(batch_items)

                batch_results.append({
                    "batch_index": batch_index,
                    "success_count": success_count,
                    "failed_count": 0,
                    "batch_size": len(batch_items)
                })

                # 记录进度
                if total_count > 0:
                    progress = (processed_count / total_count * 100)

            except Exception as e:
                self.logger.error(f"批次 {batch_index} 存储失败: {str(e)}", exc_info=True)
                failed_count += len(batch_items)
                processed_count += len(batch_items)

                batch_results.append({
                    "batch_index": batch_index,
                    "success_count": 0,
                    "failed_count": len(batch_items),
                    "error": str(e),
                    "batch_size": len(batch_items)
                })

        # 更新总数（使用实际处理的数量）
        if total_count == 0 or processed_count != total_count:
            self.logger.warning(
                f"实际处理向量数 ({processed_count}) 与 metadata 中的总数 ({total_count}) 不一致，"
                f"使用实际处理数"
            )
            total_count = processed_count

        # 8.5 所有批次完成后，刷新数据到持久化存储
        if stored_count > 0:
            try:
                strategy.flush(collection_name)
            except Exception as flush_error:
                self.logger.warning(f"刷新数据失败（不影响已插入的数据）: {str(flush_error)}")

            # 8.6 更新 Collection metadata（记录嵌入模型信息）
            try:
                embedding_info = metadata.get("embedding", {})
                provider_code = embedding_info.get("provider_code")
                embedding_model = embedding_info.get("embedding_model")
                embedding_model_name = embedding_info.get("embedding_model_name")

                if provider_code and embedding_model:
                    metadata_service = SyncCollectionMetadataService(db)
                    metadata_service.upsert_collection_metadata(
                        provider=provider,
                        vector_db_name=vector_db_name,
                        collection_name=collection_name,
                        embedding_provider=provider_code,
                        embedding_model=embedding_model,
                        embedding_model_name=embedding_model_name,
                        dimension=dimension
                    )
            except Exception as meta_error:
                self.logger.warning(f"更新 Collection metadata 失败（不影响已存储的数据）: {str(meta_error)}")

        # 9. 计算统计信息
        end_time = time.time()
        duration = round(end_time - start_time, 2)
        success_rate = round((stored_count / total_count * 100), 2) if total_count > 0 else 0
        batch_count = len(batch_results)  # 使用实际批次数

        # 10. 生成存储 ID
        store_id = str(uuid.uuid4()).replace("-", "")

        # 11. 写入操作日志
        source_id = metadata.get("id", "unknown")  # 从 metadata 中获取文档 ID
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

        # 12. 返回结果
        result = {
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

        return result

    def store_vectors_stream(
        self,
        file_path: str,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        dimension: int,
        batch_size: int = 10,
        db: Optional[Session] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """
        将嵌入文档批量存储到向量数据库（SSE 流式版本）

        逐批次 yield 进度事件，前端可通过 SSE 实时获取存储进度。
        与 store_vectors 逻辑一致，但不会收集 batch_results，而是逐批 yield 事件。

        Args:
            file_path: 嵌入文档文件路径（JSONL 格式）
            provider: 向量数据库提供商
            vector_db_name: 向量数据库名称
            collection_name: Collection 名称
            dimension: 向量维度
            batch_size: 批量大小（默认 10）
            db: 数据库会话

        Yields:
            Dict[str, Any]: 每个批次完成时 yield batch 事件，全部完成后 yield done 事件
        """
        start_time = time.time()

        # 1. 获取向量数据库配置
        vector_db = self._get_vector_database(db, provider, vector_db_name)
        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        # 2. 验证文件有效性
        embedded_file = Path(file_path)
        if not embedded_file.exists():
            raise ValueError(f"嵌入文档文件不存在: {file_path}")
        if embedded_file.suffix != ".jsonl":
            raise ValueError(f"文件格式不正确，期望 .jsonl，实际: {embedded_file.suffix}")

        # 3. 读取并验证 metadata
        metadata = self._read_metadata_from_file(embedded_file)
        if not metadata:
            raise ValueError(f"无法读取嵌入文档 metadata: {file_path}")

        # 4. 验证维度匹配
        embedded_dimension = metadata.get("embedding", {}).get("embedding_params", {}).get("dimension")
        if embedded_dimension:
            if embedded_dimension != dimension:
                self.logger.warning(
                    f"请求的维度 {dimension} 与嵌入文档的维度 {embedded_dimension} 不匹配，将使用嵌入文档的维度"
                )
                dimension = embedded_dimension
        else:
            self.logger.warning("metadata 中未找到维度信息，使用请求的维度")

        # 5. 获取总向量数
        total_count = metadata.get("embedding", {}).get("total", 0)
        if total_count == 0:
            self.logger.warning("metadata 中未找到总向量数，将在处理过程中计数")

        # 6. 解析向量数据库配置参数
        config = self._parse_vector_db_parameters(vector_db.parameters)

        # 7. 创建策略实例
        strategy = VectorStoreStrategyFactory.get_strategy(vector_db_name, config)

        # 8. 流式读取并批量处理向量
        stored_count = 0
        failed_count = 0
        batch_count = 0
        processed_count = 0

        for batch_index, batch_items in enumerate(
            self._read_embedded_document_in_batches(embedded_file, batch_size), start=1
        ):
            if not batch_items:
                continue

            try:
                success_count = strategy.batch_insert_vectors(
                    collection_name,
                    batch_items,
                    dimension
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
                }

            except Exception as e:
                self.logger.error(f"批次 {batch_index} 存储失败: {str(e)}", exc_info=True)
                failed_count += len(batch_items)
                processed_count += len(batch_items)
                batch_count += 1

                yield {
                    "type": "batch",
                    "batch_index": batch_index,
                    "stored_count": stored_count,
                    "total_count": max(total_count, processed_count),
                    "batch_size": len(batch_items),
                }

        # 更新总数（使用实际处理的数量）
        if total_count == 0 or processed_count != total_count:
            total_count = processed_count

        # 8.5 所有批次完成后，刷新数据到持久化存储
        if stored_count > 0:
            try:
                strategy.flush(collection_name)
            except Exception as flush_error:
                self.logger.warning(f"刷新数据失败（不影响已插入的数据）: {str(flush_error)}")

            # 8.6 更新 Collection metadata
            try:
                embedding_info = metadata.get("embedding", {})
                provider_code = embedding_info.get("provider_code")
                embedding_model = embedding_info.get("embedding_model")
                embedding_model_name = embedding_info.get("embedding_model_name")

                if provider_code and embedding_model:
                    metadata_service = SyncCollectionMetadataService(db)
                    metadata_service.upsert_collection_metadata(
                        provider=provider,
                        vector_db_name=vector_db_name,
                        collection_name=collection_name,
                        embedding_provider=provider_code,
                        embedding_model=embedding_model,
                        embedding_model_name=embedding_model_name,
                        dimension=dimension
                    )
            except Exception as meta_error:
                self.logger.warning(f"更新 Collection metadata 失败（不影响已存储的数据）: {str(meta_error)}")

        # done 事件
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

    def _read_metadata_from_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """
        只读取 JSONL 文件的第一行 metadata（优化：避免加载全部数据）

        Args:
            file_path: 文件路径

        Returns:
            metadata 字典，如果读取失败则返回 None
        """
        try:
            import json

            with open(file_path, 'r', encoding='utf-8') as f:
                first_line = f.readline()
                if not first_line:
                    return None

                line_data = json.loads(first_line.strip())
                if line_data.get("type") == "metadata":
                    return line_data.get("data")

            return None
        except Exception as e:
            self.logger.error(f"读取 metadata 失败: {file_path}, 错误: {str(e)}")
            return None

    def _read_embedded_document_in_batches(
        self,
        file_path: Path,
        batch_size: int
    ):
        """
        流式读取嵌入文档，按批次返回数据（利用 JSONL 流式特性，节省内存）

        Args:
            file_path: 文件路径
            batch_size: 每批数量

        Yields:
            List[Dict]: 每批的数据项列表
        """
        import json

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                # 跳过第一行（metadata）
                f.readline()

                batch = []
                line_num = 1  # 从第2行开始计数

                for line in f:
                    line_num += 1
                    line = line.strip()

                    if not line:
                        continue

                    try:
                        line_data = json.loads(line)
                        if line_data.get("type") == "document":
                            batch.append(line_data.get("data"))

                            # 批次满了，返回并清空
                            if len(batch) >= batch_size:
                                yield batch
                                batch = []

                    except json.JSONDecodeError as e:
                        self.logger.warning(f"跳过无效行 {line_num}: {str(e)}")
                        continue

                # 返回最后一批（可能不满 batch_size）
                if batch:
                    yield batch

        except Exception as e:
            self.logger.error(f"读取嵌入文档失败: {file_path}, 错误: {str(e)}")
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

        # 元数据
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

        # 批次结果
        log_items = [
            {"type": "batch", "data": result}
            for result in batch_results
        ]

        try:
            write_jsonl_file(
                file_path=log_file,
                metadata=log_metadata,
                items=log_items,
                item_type="batch"
            )
            return log_file
        except Exception as e:
            self.logger.error(f"写入操作日志失败: {str(e)}")
            # 即使写入日志失败也不影响主流程
            return log_file
