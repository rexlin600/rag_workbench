"""
向量存储策略基类
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# 扁平化架构的保留字段名（Milvus Collection 预定义字段）
RESERVED_FIELD_NAMES = {
    "id",            # 主键字段
    "content",       # 文本内容
    "vector",        # 向量数据
    "embedding_id",  # 嵌入 ID
    "word_count",    # 字数统计
    "dimension",     # 向量维度
    "doc_id",        # 来源文档 ID（GraphRAG 溯源）
}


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


@dataclass
class CollectionInfo:
    """集合信息"""
    name: str
    description: Optional[str] = None
    dimension: Optional[int] = None
    metric_type: Optional[str] = None
    count: Optional[int] = None
    created_at: Optional[str] = None


@dataclass
class VectorDBCapability:
    """向量数据库检索能力声明"""
    hybrid_search: str = "none"  # "native" | "none"
    # 按业务主键（embedding_id，Chroma/DashVector 即记录主键）批量反查能力，
    # 父子切块（Small-to-Big）父块回捞依赖此能力，不支持时降级为子块直出
    fetch_by_doc_id: bool = False
    # metadata 过滤下推能力："native"（检索时可按字段过滤）| "none"（仅客户端后过滤）
    metadata_filter: str = "none"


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
    def list_collections(self, page: int = 1, page_size: int = 20) -> List[CollectionInfo]:
        """
        获取集合列表

        Args:
            page: 页码
            page_size: 每页数量

        Returns:
            List[CollectionInfo]: 集合信息列表
        """
        pass

    @abstractmethod
    def batch_insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict[str, Any]],
        dimension: int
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

    def flush(self, collection_name: str) -> None:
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

    def get_capabilities(self) -> VectorDBCapability:
        """返回当前 DB 实例的检索能力（子类可覆盖以提供更精确的声明）"""
        return VectorDBCapability(
            hybrid_search=self.config.get("hybrid_support", "none")
        )

    def get_vectors_by_doc_ids(
        self,
        collection_name: str,
        doc_ids: List[str],
    ) -> Dict[str, VectorDataQueryResult]:
        """
        按业务主键（embedding_id）批量反查记录，返回 {doc_id: 记录} 映射

        默认实现逐条调用 get_vector_by_id（适用于记录主键即 embedding_id 的后端，
        如 Chroma / DashVector）；Milvus 主键为自增 INT64，需子类按 embedding_id
        字段过滤实现。单条失败不阻断整体，未命中的 id 不出现在结果中。
        """
        results: Dict[str, VectorDataQueryResult] = {}
        for doc_id in doc_ids:
            try:
                item = self.get_vector_by_id(collection_name, doc_id)
            except Exception:
                item = None
            if item is not None:
                results[doc_id] = item
        return results

    def get_vectors_by_ref_chunk_ids(
        self,
        collection_name: str,
        ref_chunk_ids: List[str],
    ) -> Dict[str, VectorDataQueryResult]:
        """
        按来源切块 ID（ref_chunk_id）批量反查记录，返回 {ref_chunk_id: 记录}

        图检索溯源键 = 切块产物行 ID（GraphRAG 抽取消费的 JSONL id），与
        嵌入产物行 ID（embedding_id）分属两个产物——跨产物连接必须走本接口。
        默认实现退回 embedding_id 反查（适用于两 ID 同源的后端/旧集合）。
        """
        return self.get_vectors_by_doc_ids(collection_name, ref_chunk_ids)

    def hybrid_search(
        self,
        collection_name: str,
        query_vector: List[float],
        query_text: str,
        top_k: int = 10,
        sparse_top_k: int = 100,
        expr: Optional[str] = None,
        **kwargs: Any,
    ) -> "VectorSearchResponse":
        """混合检索默认实现：不支持时抛出 NotImplementedError，由调用层按降级策略处理"""
        raise NotImplementedError(
            f"{self.__class__.__name__} 未实现混合检索（hybrid_search），"
            f"请检查向量库 hybrid_support 配置是否与实际能力匹配。"
        )

    def sparse_search(
        self,
        collection_name: str,
        query_text: str,
        top_k: int = 10,
        expr: Optional[str] = None,
        **kwargs: Any,
    ) -> "VectorSearchResponse":
        """全库稀疏/词法召回。不支持时抛出 NotImplementedError，由调用层按降级策略处理。"""
        raise NotImplementedError(
            f"{self.__class__.__name__} 未实现稀疏检索（sparse_search），"
            f"请检查向量库 hybrid_support 配置是否与实际能力匹配。"
        )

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
