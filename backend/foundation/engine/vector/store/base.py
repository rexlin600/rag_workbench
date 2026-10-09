"""
向量存储策略基类
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# 扁平化架构的保留字段名（Milvus Collection 预定义字段，与 embed JSONL flat 格式对齐）
RESERVED_FIELD_NAMES = {
    "id",            # 主键字段
    "content",       # 文本内容
    "vector",        # 向量数据
    "embedding_id",  # 嵌入 ID（flat 格式中为 id，写入 Milvus 时映射为 embedding_id）
    "word_count",    # 字符数
    "token_count",   # Token 数
    "dimension",     # 向量维度
    "doc_id",        # 来源文档 ID（GraphRAG 溯源）
    "ref_chunk_id",  # 来源切块 ID
    "chunk_level",   # 块层级（parent/child，父子切块）
    "parent_id",     # 父块 embedding_id（父子切块）
    "child_start",   # 子块正文在父块全文中的起始字符偏移（父子切块，窗口截取用）
    "child_end",     # 子块正文在父块全文中的结束字符偏移（父子切块，窗口截取用）
}

# 父子切块在向量库中的关联字段（由 embed 流水线生成，flatten 时透传）
PARENT_CHILD_FIELD_NAMES = ("chunk_level", "parent_id")

# 子块偏移字段：仅当来源确为父子切块且集合支持该字段时才写入，不强制要求，
# 缺失时检索侧会降级为原先的字符串查找兜底，兼容未升级 schema 的旧集合
PARENT_CHILD_OFFSET_FIELD_NAMES = ("child_start", "child_end")


def flatten_metadata(metadata: Dict[str, Any], dimension: int) -> Dict[str, Any]:
    """
    将 metadata 扁平化为字段字典

    将嵌套的 metadata 结构转换为扁平化的字段字典，
    所有自定义字段（来自 metadata.schema.fields）都会被提取到顶层。

    Args:
        metadata: 原始 metadata，包含基础字段和 schema.fields
        dimension: 向量维度（用于填充默认值）

    Returns:
        扁平化的字段字典，包含：
        - embedding_id: str
        - word_count: int
        - dimension: int
        - 以及所有自定义字段

    Example:
        输入:
        {
            "embedding_id": "xxx",
            "word_count": 100,
            "dimension": 1536,
            "schema": {
                "fields": [
                    {"name": "title", "value": "文档标题"},
                    {"name": "tags", "value": ["tag1", "tag2"]}
                ]
            }
        }

        输出:
        {
            "embedding_id": "xxx",
            "word_count": 100,
            "dimension": 1536,
            "title": "文档标题",
            "tags": ["tag1", "tag2"]
        }
    """
    # 基础字段
    flattened = {
        "embedding_id": metadata.get("embedding_id", ""),
        "word_count": metadata.get("word_count", 0),
        "dimension": metadata.get("dimension", dimension),
    }

    # 父子切块关联字段（非父子切块来源时不存在，保持记录结构不变）。
    # 父块的 parent_id 统一写空串而非缺省，保证显式 schema 集合中字段齐全可插入
    if metadata.get("chunk_level") is not None:
        flattened["chunk_level"] = metadata["chunk_level"]
        flattened["parent_id"] = metadata.get("parent_id") or ""
        # 子块偏移量为可选增强字段，缺失时不写入（由检索侧字符串查找兜底）
        if metadata.get("child_start") is not None and metadata.get("child_end") is not None:
            flattened["child_start"] = metadata["child_start"]
            flattened["child_end"] = metadata["child_end"]

    # 提取自定义字段（从 schema.fields 中）
    schema = metadata.get("schema", {})
    schema_fields = schema.get("fields", [])

    for field in schema_fields:
        if isinstance(field, dict) and "name" in field and "value" in field:
            field_name = field["name"]
            field_value = field["value"]

            # 验证字段名不与保留字段冲突
            if field_name in RESERVED_FIELD_NAMES:
                raise ValueError(
                    f"自定义字段名 '{field_name}' 与保留字段冲突。"
                    f"保留字段: {RESERVED_FIELD_NAMES}"
                )

            flattened[field_name] = field_value

    return flattened


def build_base_metadata_from_fields(fields: Dict[str, Any], vector: List[float]) -> Dict[str, Any]:
    """
    从扁平化字段构建基础 metadata

    只提取基础字段（embedding_id, word_count, dimension），
    自定义字段直接在 custom_fields 中返回。

    Args:
        fields: 扁平化字段字典
        vector: 向量数据（用于获取维度）

    Returns:
        基础 metadata，只包含基础字段
    """
    return {
        "embedding_id": fields.get("embedding_id", ""),
        "word_count": fields.get("word_count", 0),
        "dimension": fields.get("dimension", len(vector)),
    }


@dataclass
class VectorDataQueryResult:
    """向量数据查询结果"""
    id: str  # 改为字符串类型，避免 JavaScript 精度丢失问题（Milvus ID 可能超过 2^53）
    content: str
    vector: List[float]
    metadata: Dict[str, Any]
    # 自定义字段
    custom_fields: Dict[str, Any]


@dataclass
class VectorDataListResponse:
    """向量数据列表响应"""
    items: List[VectorDataQueryResult]
    total: int
    page: int
    page_size: int
    total_pages: int


@dataclass
class VectorSearchResult:
    """向量相似度检索结果"""
    id: str  # 向量数据 ID
    content: str  # 文本内容
    vector: List[float]  # 向量数组
    metadata: Dict[str, Any]  # 元数据
    custom_fields: Dict[str, Any]  # 自定义字段
    score: float  # 标准化相似度分数 (0-1)
    rank: int  # 排名（从1开始）
    raw_score: Optional[float] = None  # 原始分数（向量数据库返回的原始值）


@dataclass
class VectorSearchResponse:
    """向量相似度检索响应"""
    results: List[VectorSearchResult]  # 检索结果列表
    total: int  # 结果总数
    query_vector: Optional[List[float]]  # 查询向量（可选返回）
    metric_type: Optional[str] = None  # 度量类型
    vector_db_name: Optional[str] = None  # 向量数据库名称


class BaseVectorStoreStrategy(ABC):
    """向量存储策略基类"""

    def __init__(self, provider_config: Dict[str, Any]):
        """
        初始化策略

        Args:
            provider_config: 供应商配置参数 (来自 vector_database.parameters)
        """
        self.config = provider_config

    @abstractmethod
    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int,
        enable_hybrid_search: bool = False,
    ) -> int:
        """
        批量插入向量到指定 Collection

        Args:
            collection_name: Collection 名称
            vectors: 向量数据列表，格式:
                [
                    {
                        "content": "文本内容",
                        "vector": [0.1, 0.2, ...],  # 向量数组
                        "metadata": {
                            "embedding_id": "xxx",
                            "word_count": 100,
                            "dimension": 1536,
                            "schema": {
                                "fields": [
                                    {"name": "title", "type": "string", "value": "xxx"},
                                    {"name": "author", "type": "string", "value": "yyy"}
                                ]
                            }
                        }
                    },
                    ...
                ]
            dimension: 向量维度

        Returns:
            成功插入的向量数量

        Raises:
            RuntimeError: 插入失败时抛出
            ValueError: 参数验证失败时抛出
        """
        pass

    @abstractmethod
    def query_vectors(
        self,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None
    ) -> VectorDataListResponse:
        """
        查询向量数据

        Args:
            collection_name: Collection 名称
            page: 页码，从 1 开始
            page_size: 每页数量
            expr: 过滤表达式（可选），如 "age > 18"
            output_fields: 输出字段列表（可选），默认 ["*"]

        Returns:
            VectorDataListResponse: 查询结果

        Raises:
            RuntimeError: 查询失败时抛出
        """
        pass

    @abstractmethod
    def get_vector_by_id(
        self,
        collection_name: str,
        vector_id: str
    ) -> Optional[VectorDataQueryResult]:
        """
        根据 ID 获取向量数据

        Args:
            collection_name: Collection 名称
            vector_id: 向量数据 ID（字符串类型）

        Returns:
            VectorDataQueryResult: 向量数据详情，不存在时返回 None

        Raises:
            RuntimeError: 查询失败时抛出
        """
        pass

    @abstractmethod
    def delete_vectors(
        self,
        collection_name: str,
        ids: List[str]
    ) -> int:
        """
        删除向量数据

        Args:
            collection_name: Collection 名称
            ids: 要删除的向量 ID 列表（字符串类型）

        Returns:
            成功删除的数量

        Raises:
            RuntimeError: 删除失败时抛出
        """
        pass

    def supports_parent_child_fields(self, collection_name: str) -> bool:
        """
        入库预检：目标 Collection 能否接受父子切块字段（chunk_level / parent_id）

        Chroma / DashVector 的 metadata 为 schema-free，默认放行；
        Milvus 需显式字段或开启 dynamic field，由子类覆盖检查。

        Args:
            collection_name: Collection 名称

        Returns:
            bool: 是否支持
        """
        return True

    def flush(self, collection_name: str) -> None:  # noqa: B027
        """
        刷新数据到持久化存储（可选方法）

        某些向量数据库需要显式调用 flush 来确保数据持久化。
        子类可以根据需要实现此方法。

        Args:
            collection_name: Collection 名称
        """
        # 默认实现：不做任何操作
        # 子类可以根据需要覆盖此方法
        pass

    @abstractmethod
    def similarity_search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 10,
        expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None,
        **search_params: Any
    ) -> VectorSearchResponse:
        """
        向量相似度检索

        Args:
            collection_name: Collection 名称
            query_vector: 查询向量
            top_k: 返回最相似的结果数量（默认10）
            expr: 过滤表达式（可选），如 "year > 2020"
            output_fields: 输出字段列表（可选），默认 ["*"]
            **search_params: 搜索参数，不同数据库可能支持不同参数：
                - Milvus: metric_type ("L2", "IP", "COSINE"), params ({"nprobe": 10})
                - DashVector: top_k, filter

        Returns:
            VectorSearchResponse: 检索结果

        Raises:
            RuntimeError: 检索失败时抛出
        """
        pass
