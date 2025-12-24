"""
文档嵌入服务 - 对已加载或已切块的文档进行向量嵌入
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
from src.models.embedding_model import EmbeddingModel
from src.services.function.embedding.factory import EmbeddingStrategyFactory
from src.core.logger import setup_logger

# 嵌入结果保存目录
EMBED_DIR = LOAD_DIR.parent / "embedded_document"
EMBED_DIR.mkdir(parents=True, exist_ok=True)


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
        self.logger.info(
            f"开始嵌入文档: source_type={source_type}, source_id={source_id}, "
            f"provider={provider}, model_name={model_name}, dimension={dimension}, "
            f"max_input_length={max_input_length}"
        )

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
            self.logger.info(f"未指定维度，使用模型默认维度: {dimension}")
        elif dimension not in embedding_model.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {embedding_model.dimensions} 中"
            )

        # 确定使用的最大输入长度
        db_max_input_length = embedding_model.max_input_length
        if max_input_length is None:
            # 使用数据库中的 max_input_length
            max_input_length = db_max_input_length
            self.logger.info(f"未指定最大输入长度，使用数据库中的值: {max_input_length}")
        else:
            # 验证提供的值不能超过数据库中的值
            if db_max_input_length is not None and max_input_length > db_max_input_length:
                raise ValueError(
                    f"提供的最大输入长度 {max_input_length} 超过了数据库中维护的值 {db_max_input_length}"
                )
            self.logger.info(f"使用指定的最大输入长度: {max_input_length}")

        # 2. 加载源文档数据
        if source_type == "loaded":
            source_data = self._load_loaded_document(source_id)
            if not source_data:
                raise ValueError(f"未找到文件ID为 '{source_id}' 的已加载文档")
            documents = source_data.get("documents", [])
            metadata = source_data.get("metadata", {})
            source_metadata = {
                "source_type": "loaded",
                "file_id": metadata.get("file_id"),
                "file_name": metadata.get("file_name"),
                "loader_id": metadata.get("loader_id"),
                "loader_name": metadata.get("loader_name"),
            }
        elif source_type == "chunked":
            source_data = self._load_chunked_document(source_id)
            if not source_data:
                raise ValueError(f"未找到切块文件ID为 '{source_id}' 的已切块文档")
            chunks = source_data.get("chunks", [])
            metadata = source_data.get("metadata", {})
            # 将 chunks 转换为 documents 格式
            documents = []
            for chunk in chunks:
                content = chunk.get("content", "")
                chunk_metadata = chunk.get("metadata", {})
                documents.append({"content": content, "metadata": chunk_metadata})
            source_metadata = {
                "source_type": "chunked",
                "chunk_file_id": metadata.get("chunk_file_id"),
                "file_id": metadata.get("file_id"),
                "file_name": metadata.get("file_name"),
                "chunk_strategy_code": metadata.get("chunk_strategy_code"),
                "chunk_strategy_name": metadata.get("chunk_strategy_name"),
            }
        else:
            raise ValueError(f"不支持的源类型: {source_type}，必须是 'loaded' 或 'chunked'")

        self.logger.info(f"读取源文档: 文档数量={len(documents)}")

        # 3. 创建嵌入策略实例
        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": max_input_length,  # 使用处理后的 max_input_length（可能是数据库值或用户指定值）
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )
        self.logger.info(
            f"创建嵌入策略实例: provider={provider}, model_name={model_name}, dimension={dimension}"
        )

        # 4. 对文档进行向量嵌入
        embedded_items = []
        for i, doc in enumerate(documents):
            content = doc.get("content", "") if isinstance(doc, dict) else str(doc)
            doc_metadata = doc.get("metadata", {}) if isinstance(doc, dict) else {}

            # 根据 max_input_length 截断文本（如果设置了）
            # 注意：这里先截断，确保保存到 JSON 的 content 与实际用于生成 embedding 的文本一致
            original_length = len(content)
            if max_input_length and original_length > max_input_length:
                self.logger.warning(
                    f"文档 {i+1} 文本长度 {original_length} 超过最大输入长度 {max_input_length}，将进行截断"
                )
                content = content[:max_input_length]

            # 使用嵌入策略生成向量
            try:
                embedding = embedding_strategy.embed(content, dimension)
            except Exception as e:
                self.logger.error(f"生成向量嵌入失败 (文档 {i+1}): {str(e)}")
                raise ValueError(f"生成向量嵌入失败: {str(e)}")

            embedded_items.append({
                "content": content,  # 保存截断后的文本，与实际用于生成 embedding 的文本一致
                "metadata": doc_metadata,
                "embedding": embedding,
                "dimension": dimension,
            })

            # 显示进度
            if (i + 1) % 100 == 0:
                self.logger.info(f"嵌入进度: {i + 1}/{len(documents)}")

        self.logger.info(f"向量嵌入完成: 嵌入数量={len(embedded_items)}")

        # 5. 生成嵌入文件ID和文件名
        embed_file_id = str(uuid.uuid4()).replace("-", "")
        file_name = source_metadata.get("file_name", "unknown")
        safe_file_name = re.sub(r"[^\w\-]", "_", Path(file_name).stem)
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        output_filename = f"{safe_file_name}_{embed_file_id[:8]}_{timestamp}.jsonl"
        output_path = self.embed_dir / output_filename

        # 6. 计算耗时
        end_time = time.time()
        embed_duration = round(end_time - start_time, 2)

        # 7. 构建保存的数据结构
        result_data = {
            "metadata": {
                "embed_file_id": embed_file_id,
                **source_metadata,
                "embedding_provider": provider,
                "embedding_model_name": model_name,
                "embedding_model_display_name": embedding_model.model_display_name,
                "dimension": dimension,
                "max_input_length": max_input_length,
                "timestamp": datetime.now().isoformat(),
                "total_items": len(embedded_items),
                "embed_duration": embed_duration,
            },
            "embeddings": embedded_items,
        }

        # 8. 保存为 JSONL 格式文件
        from src.utils.file_utils import write_jsonl_file
        
        # 使用 JSONL 格式写入
        write_jsonl_file(
            file_path=output_path,
            metadata=result_data["metadata"],
            items=embedded_items,
            item_type="embedding"
        )
        
        self.logger.info(
            f"文档嵌入完成: embed_file_id={embed_file_id}, output_path={output_path}, "
            f"耗时={embed_duration}秒"
        )

        return {
            "success": True,
            "file_path": str(output_path),
            "filename": output_filename,
            "metadata": result_data["metadata"],
            "embeddings": embedded_items,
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
        加载已加载文档

        Args:
            file_id: 文件ID（UUID，无横线）

        Returns:
            包含文档数据的字典，如果不存在则返回 None
        """
        try:
            if not LOAD_DIR.exists():
                return None

            json_files = [
                f for f in LOAD_DIR.iterdir() 
                if f.is_file() and (f.suffix == ".json" or f.suffix == ".jsonl")
            ]

            for file_path in json_files:
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if data and "metadata" in data:
                        metadata = data["metadata"]
                        if metadata.get("file_id") == file_id:
                            return data
                except Exception as e:
                    self.logger.warning(f"加载JSON文件失败: {file_path}, 错误: {str(e)}")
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
            from src.services.function.chunk_document_service import CHUNK_DIR

            if not CHUNK_DIR.exists():
                return None

            json_files = [
                f for f in CHUNK_DIR.iterdir() 
                if f.is_file() and (f.suffix == ".json" or f.suffix == ".jsonl")
            ]

            for file_path in json_files:
                try:
                    from src.utils.file_utils import read_jsonl_file, read_jsonl_metadata
                    
                    # 先快速检查 metadata
                    metadata = read_jsonl_metadata(file_path)
                    if metadata and metadata.get("chunk_file_id") == chunk_file_id:
                        # 读取完整数据
                        data = read_jsonl_file(file_path)
                        if data:
                            # 转换为旧格式兼容
                            return {
                                "metadata": data["metadata"],
                                "chunks": data["items"]
                            }
                    
                    # 回退到旧 JSON 格式
                    if file_path.suffix == ".json":
                        with open(file_path, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        if data and "metadata" in data:
                            metadata = data["metadata"]
                            if metadata.get("chunk_file_id") == chunk_file_id:
                                return data
                except Exception as e:
                    self.logger.warning(f"加载文件失败: {file_path}, 错误: {str(e)}")
                    continue

            return None
        except Exception as e:
            self.logger.error(f"查找已切块文档失败: {str(e)}")
            raise

