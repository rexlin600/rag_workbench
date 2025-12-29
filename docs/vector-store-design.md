# 向量存储实现方案设计

## 文档信息
- **版本**: v1.0
- **创建日期**: 2025-12-29
- **作者**: RAG Workbench Team
- **状态**: 设计阶段

---

## 1. 概述

### 1.1 设计目标

本方案旨在为 RAG Workbench 设计一个灵活、可扩展的向量存储系统，支持：

1. **自定义 Collection 和 Schema**：允许用户定义向量集合的结构和元数据字段
2. **数据映射机制**：实现切分块数据到向量数据库 Schema 的自动映射
3. **多数据库支持**：通过策略+工厂模式支持 Milvus、DashVector、Chroma、Elasticsearch 等
4. **统一接口**：提供一致的 API 用于向量的存储、检索、更新和删除
5. **配置管理**：与现有配置系统集成，支持动态配置和热切换

### 1.2 核心概念

#### Collection（集合）
- 向量数据的逻辑容器，类似数据库中的表
- 每个 Collection 有独立的 Schema 定义
- 支持自定义名称、描述、索引配置等

#### Schema（模式）
- 定义 Collection 中数据的结构
- 包含向量字段、元数据字段、主键字段等
- 支持多种数据类型（string, int, float, bool, json, array）

#### Field Mapping（字段映射）
- 将切分块的数据（content, metadata）映射到 Schema 的字段
- 支持自定义映射规则和数据转换
- 自动处理默认值和类型转换

---

## 2. 架构设计

### 2.1 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                      API Layer (FastAPI)                    │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  /api/v1/vector-store/*                               │  │
│  │  - create_collection                                  │  │
│  │  - store_vectors                                      │  │
│  │  - search_vectors                                     │  │
│  │  - delete_vectors                                     │  │
│  └───────────────────────────────────────────────────────┘  │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                   Service Layer                             │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  VectorStoreService                                   │  │
│  │  - Collection 管理                                     │  │
│  │  - Schema 验证                                         │  │
│  │  - Field Mapping                                       │  │
│  │  - 批量操作                                             │  │
│  └───────────────────────────────────────────────────────┘  │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                   Strategy Layer (策略模式)                  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  BaseVectorStore (抽象基类)                            │  │
│  │  - create_collection()                                │  │
│  │  - insert_vectors()                                   │  │
│  │  - search_vectors()                                   │  │
│  │  - delete_vectors()                                   │  │
│  └───────────────────────────────────────────────────────┘  │
│                           │                                 │
│  ┌────────────┬───────────┴────────────┬─────────────────┐ │
│  │            │                        │                 │ │
│  ▼            ▼                        ▼                 ▼ │
│ Milvus     DashVector              Chroma         Elasticsearch│
│ Store        Store                   Store            Store   │
└─────────────────────────────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                   Factory Layer (工厂模式)                   │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  VectorStoreFactory                                   │  │
│  │  - 策略注册表                                           │  │
│  │  - 实例创建                                             │  │
│  │  - 配置验证                                             │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                   Database Layer                            │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  MySQL (配置存储)                                       │  │
│  │  - vector_database 表                                  │  │
│  │  - vector_collection 表                                │  │
│  │  - vector_schema 表                                    │  │
│  └───────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  Vector Databases (向量存储)                           │  │
│  │  - Milvus / DashVector / Chroma / Elasticsearch       │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 目录结构

```
api/src/
├── models/
│   ├── vector_database.py          # 已存在
│   ├── vector_collection.py        # 新增：Collection 模型
│   └── vector_schema.py            # 新增：Schema 模型
│
├── schemas/
│   ├── vector_store_schema.py      # 新增：请求/响应 Schema
│   └── field_mapping_schema.py     # 新增：字段映射 Schema
│
├── services/
│   ├── config/
│   │   └── vector_database_service.py  # 已存在
│   │
│   └── function/
│       └── vector_store/
│           ├── __init__.py
│           ├── factory/
│           │   ├── __init__.py
│           │   ├── base.py         # BaseVectorStore 抽象基类
│           │   └── factory.py      # VectorStoreFactory 工厂类
│           │
│           ├── strategies/
│           │   ├── __init__.py
│           │   ├── milvus_store.py
│           │   ├── dashvector_store.py
│           │   ├── chroma_store.py
│           │   └── elasticsearch_store.py
│           │
│           ├── vector_store_service.py     # 向量存储服务
│           ├── collection_manager.py       # Collection 管理器
│           ├── schema_manager.py           # Schema 管理器
│           └── field_mapper.py             # 字段映射器
│
└── api/
    └── function/
        └── vector_store_api.py     # 新增：向量存储 API 路由
```

---

## 3. 数据模型设计

### 3.1 VectorCollection 模型

```python
# api/src/models/vector_collection.py

from sqlmodel import SQLModel, Field, Column, JSON, Text, UniqueConstraint
from typing import Optional, Dict, Any, List
from datetime import datetime

class VectorCollectionBase(SQLModel):
    """向量集合基础模型"""
    collection_name: str = Field(max_length=128, description="集合名称")
    collection_display_name: str = Field(max_length=256, description="集合显示名称")
    description: Optional[str] = Field(default=None, description="集合描述")

    # 关联的向量数据库
    provider: str = Field(max_length=64, description="向量数据库供应商")
    vector_db_name: str = Field(max_length=50, description="向量数据库名称")

    # Schema 定义
    schema_fields: List[Dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
        description="Schema 字段定义"
    )

    # 索引配置
    index_config: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="索引配置（metric_type, index_type, params）"
    )

    # 字段映射配置
    field_mapping: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="切分块数据到 Schema 字段的映射规则"
    )

    # 状态
    is_active: bool = Field(default=True, description="是否激活")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class VectorCollection(VectorCollectionBase, table=True):
    """向量集合表模型"""
    __tablename__ = "vector_collection"

    id: Optional[int] = Field(default=None, primary_key=True, index=True)

    # 唯一约束：同一数据库下集合名称唯一
    __table_args__ = (
        UniqueConstraint("provider", "vector_db_name", "collection_name",
                        name="uk_provider_db_collection"),
    )

class VectorCollectionCreate(VectorCollectionBase):
    """创建向量集合请求模型"""
    pass

class VectorCollectionUpdate(SQLModel):
    """更新向量集合请求模型"""
    collection_display_name: Optional[str] = None
    description: Optional[str] = None
    schema_fields: Optional[List[Dict[str, Any]]] = None
    index_config: Optional[Dict[str, Any]] = None
    field_mapping: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
```

### 3.2 Schema 字段定义格式

```json
{
  "schema_fields": [
    {
      "name": "id",
      "type": "string",
      "primary_key": true,
      "auto_id": false,
      "description": "主键ID"
    },
    {
      "name": "vector",
      "type": "float_vector",
      "dimension": 768,
      "description": "向量字段"
    },
    {
      "name": "content",
      "type": "string",
      "max_length": 65535,
      "description": "文本内容"
    },
    {
      "name": "metadata",
      "type": "json",
      "description": "元数据（JSON）"
    },
    {
      "name": "doc_id",
      "type": "string",
      "max_length": 255,
      "indexed": true,
      "description": "文档ID"
    },
    {
      "name": "chunk_index",
      "type": "int32",
      "indexed": true,
      "description": "分块索引"
    },
    {
      "name": "timestamp",
      "type": "int64",
      "description": "时间戳"
    }
  ]
}
```

**支持的字段类型：**

| 类型 | 说明 | 示例 |
|------|------|------|
| `string` | 字符串 | 文本内容、ID |
| `int8/int16/int32/int64` | 整数 | 索引、计数 |
| `float/double` | 浮点数 | 分数、权重 |
| `bool` | 布尔值 | 标记 |
| `json` | JSON对象 | 复杂元数据 |
| `array` | 数组 | 标签列表 |
| `float_vector` | 向量 | 嵌入向量 |

### 3.3 索引配置格式

```json
{
  "index_config": {
    "metric_type": "L2",          // 距离度量：L2, IP, COSINE
    "index_type": "IVF_FLAT",     // 索引类型：IVF_FLAT, HNSW, FLAT
    "params": {
      "nlist": 1024,              // 聚类中心数（IVF）
      "m": 16,                    // 边数（HNSW）
      "ef_construction": 200      // 构建参数（HNSW）
    }
  }
}
```

### 3.4 字段映射配置格式

```json
{
  "field_mapping": {
    // 基础映射：切分块字段 -> Schema 字段
    "mappings": {
      "id": {
        "source": "chunk_id",           // 来源字段
        "transformer": "uuid"            // 转换器（可选）
      },
      "vector": {
        "source": "embedding",
        "required": true
      },
      "content": {
        "source": "page_content"
      },
      "doc_id": {
        "source": "metadata.doc_id",    // 嵌套字段
        "default": "unknown"
      },
      "chunk_index": {
        "source": "metadata.chunk_index",
        "transformer": "int",
        "default": 0
      }
    },

    // 元数据映射：将整个 metadata 对象存储到 JSON 字段
    "metadata_field": "metadata",

    // 自定义转换器
    "transformers": {
      "uuid": "lambda x: str(uuid.uuid4())",
      "timestamp": "lambda x: int(time.time() * 1000)"
    }
  }
}
```

---

## 4. 策略模式实现

### 4.1 抽象基类设计

```python
# api/src/services/function/vector_store/factory/base.py

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel

class VectorStoreConfig(BaseModel):
    """向量存储配置模型"""
    provider: str
    vector_db_name: str
    connection_params: Dict[str, Any]
    collection_name: str
    schema_fields: List[Dict[str, Any]]
    index_config: Dict[str, Any]
    field_mapping: Dict[str, Any]

class SearchResult(BaseModel):
    """搜索结果模型"""
    id: str
    score: float
    vector: Optional<List[float]]
    metadata: Dict[str, Any]

class BaseVectorStore(ABC):
    """向量存储抽象基类"""

    def __init__(self, config: VectorStoreConfig):
        """
        初始化向量存储

        Args:
            config: 向量存储配置
        """
        self.config = config
        self.provider = config.provider
        self.collection_name = config.collection_name
        self.schema_fields = config.schema_fields
        self.index_config = config.index_config
        self.field_mapping = config.field_mapping
        self.logger = self._setup_logger()

        # 初始化连接
        self.client = self._init_client()

    @abstractmethod
    def _init_client(self) -> Any:
        """
        初始化数据库客户端（子类必须实现）

        Returns:
            数据库客户端实例
        """
        pass

    @abstractmethod
    def create_collection(self) -> bool:
        """
        创建向量集合

        Returns:
            是否创建成功
        """
        pass

    @abstractmethod
    def collection_exists(self) -> bool:
        """
        检查集合是否存在

        Returns:
            是否存在
        """
        pass

    @abstractmethod
    def drop_collection(self) -> bool:
        """
        删除向量集合

        Returns:
            是否删除成功
        """
        pass

    @abstractmethod
    def insert_vectors(
        self,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ) -> List[str]:
        """
        插入向量数据

        Args:
            vectors: 向量列表
            metadata: 元数据列表（每个向量对应一个元数据字典）
            ids: 可选的ID列表（如果不提供则自动生成）

        Returns:
            插入的向量ID列表
        """
        pass

    @abstractmethod
    def search_vectors(
        self,
        query_vector: List[float],
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        output_fields: Optional[List[str]] = None
    ) -> List[SearchResult]:
        """
        向量相似度搜索

        Args:
            query_vector: 查询向量
            top_k: 返回结果数量
            filters: 过滤条件（元数据过滤）
            output_fields: 需要返回的字段列表

        Returns:
            搜索结果列表
        """
        pass

    @abstractmethod
    def delete_vectors(
        self,
        ids: Optional[List[str]] = None,
        filters: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        删除向量

        Args:
            ids: 要删除的向量ID列表
            filters: 删除条件（元数据过滤）

        Returns:
            删除的向量数量
        """
        pass

    @abstractmethod
    def update_vectors(
        self,
        ids: List[str],
        vectors: Optional[List[List[float]]] = None,
        metadata: Optional[List[Dict[str, Any]]] = None
    ) -> int:
        """
        更新向量数据

        Args:
            ids: 要更新的向量ID列表
            vectors: 新的向量数据（可选）
            metadata: 新的元数据（可选）

        Returns:
            更新的向量数量
        """
        pass

    @abstractmethod
    def get_collection_stats(self) -> Dict[str, Any]:
        """
        获取集合统计信息

        Returns:
            统计信息字典（向量数量、索引状态等）
        """
        pass

    # ============ 辅助方法 ============

    def _map_chunk_to_schema(self, chunk_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        将切分块数据映射到 Schema 字段

        Args:
            chunk_data: 切分块数据（包含 page_content, metadata, embedding 等）

        Returns:
            映射后的数据字典
        """
        mapped_data = {}
        mappings = self.field_mapping.get("mappings", {})

        for schema_field, mapping_rule in mappings.items():
            source = mapping_rule.get("source")
            transformer = mapping_rule.get("transformer")
            default = mapping_rule.get("default")

            # 提取源数据（支持嵌套字段，如 metadata.doc_id）
            value = self._extract_value(chunk_data, source)

            # 应用转换器
            if transformer and value is not None:
                value = self._apply_transformer(value, transformer)

            # 使用默认值
            if value is None and default is not None:
                value = default

            mapped_data[schema_field] = value

        return mapped_data

    def _extract_value(self, data: Dict[str, Any], path: str) -> Any:
        """
        从数据中提取值（支持嵌套路径）

        Args:
            data: 数据字典
            path: 字段路径（如 "metadata.doc_id"）

        Returns:
            提取的值
        """
        keys = path.split(".")
        value = data

        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None

        return value

    def _apply_transformer(self, value: Any, transformer: str) -> Any:
        """
        应用数据转换器

        Args:
            value: 原始值
            transformer: 转换器名称或 lambda 表达式

        Returns:
            转换后的值
        """
        # 内置转换器
        transformers = {
            "int": int,
            "float": float,
            "str": str,
            "bool": bool,
            "uuid": lambda x: str(__import__('uuid').uuid4()),
            "timestamp": lambda x: int(__import__('time').time() * 1000),
        }

        # 自定义转换器
        custom_transformers = self.field_mapping.get("transformers", {})
        transformers.update(custom_transformers)

        if transformer in transformers:
            return transformers[transformer](value)

        return value

    def _validate_schema(self) -> bool:
        """
        验证 Schema 定义的合法性

        Returns:
            是否合法
        """
        # 检查是否有主键字段
        has_primary_key = any(
            field.get("primary_key", False)
            for field in self.schema_fields
        )

        # 检查是否有向量字段
        has_vector_field = any(
            field.get("type") == "float_vector"
            for field in self.schema_fields
        )

        if not has_primary_key:
            self.logger.error("Schema must have a primary key field")
            return False

        if not has_vector_field:
            self.logger.error("Schema must have at least one vector field")
            return False

        return True

    def _setup_logger(self):
        """设置日志记录器"""
        import logging
        logger = logging.getLogger(f"{self.__class__.__name__}")
        return logger

    def close(self):
        """关闭连接（子类可选实现）"""
        pass
```

### 4.2 Milvus 策略实现示例

```python
# api/src/services/function/vector_store/strategies/milvus_store.py

from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
from typing import List, Dict, Any, Optional
from ..factory.base import BaseVectorStore, VectorStoreConfig, SearchResult

class MilvusVectorStore(BaseVectorStore):
    """Milvus 向量存储实现"""

    def _init_client(self) -> Any:
        """初始化 Milvus 客户端"""
        conn_params = self.config.connection_params

        connections.connect(
            alias="default",
            host=conn_params.get("host", "localhost"),
            port=conn_params.get("port", 19530),
            user=conn_params.get("user", ""),
            password=conn_params.get("password", ""),
            db_name=conn_params.get("db_name", "default")
        )

        return connections

    def create_collection(self) -> bool:
        """创建 Milvus 集合"""
        try:
            if self.collection_exists():
                self.logger.info(f"Collection {self.collection_name} already exists")
                return True

            # 构建 Milvus Schema
            fields = []
            for field_def in self.schema_fields:
                field = self._build_field_schema(field_def)
                fields.append(field)

            schema = CollectionSchema(
                fields=fields,
                description=self.config.collection_name
            )

            # 创建集合
            collection = Collection(
                name=self.collection_name,
                schema=schema
            )

            # 创建索引
            vector_field = next(
                f for f in self.schema_fields
                if f.get("type") == "float_vector"
            )

            index_params = {
                "metric_type": self.index_config.get("metric_type", "L2"),
                "index_type": self.index_config.get("index_type", "IVF_FLAT"),
                "params": self.index_config.get("params", {"nlist": 1024})
            }

            collection.create_index(
                field_name=vector_field["name"],
                index_params=index_params
            )

            self.logger.info(f"Collection {self.collection_name} created successfully")
            return True

        except Exception as e:
            self.logger.error(f"Failed to create collection: {e}")
            return False

    def collection_exists(self) -> bool:
        """检查集合是否存在"""
        return utility.has_collection(self.collection_name)

    def drop_collection(self) -> bool:
        """删除集合"""
        try:
            if self.collection_exists():
                utility.drop_collection(self.collection_name)
                self.logger.info(f"Collection {self.collection_name} dropped")
                return True
            return False
        except Exception as e:
            self.logger.error(f"Failed to drop collection: {e}")
            return False

    def insert_vectors(
        self,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ) -> List[str]:
        """插入向量到 Milvus"""
        try:
            collection = Collection(self.collection_name)

            # 映射数据到 Schema
            data = []
            for i, (vec, meta) in enumerate(zip(vectors, metadata)):
                chunk_data = {
                    "embedding": vec,
                    **meta
                }
                if ids:
                    chunk_data["id"] = ids[i]

                mapped_data = self._map_chunk_to_schema(chunk_data)
                data.append(mapped_data)

            # 转换为列式格式
            entities = self._convert_to_column_format(data)

            # 插入数据
            insert_result = collection.insert(entities)

            # 刷新以确保数据可查询
            collection.flush()

            return insert_result.primary_keys

        except Exception as e:
            self.logger.error(f"Failed to insert vectors: {e}")
            raise

    def search_vectors(
        self,
        query_vector: List[float],
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        output_fields: Optional[List[str]] = None
    ) -> List[SearchResult]:
        """在 Milvus 中搜索相似向量"""
        try:
            collection = Collection(self.collection_name)
            collection.load()

            # 构建搜索参数
            search_params = {
                "metric_type": self.index_config.get("metric_type", "L2"),
                "params": {"nprobe": 10}
            }

            # 构建过滤表达式
            expr = self._build_filter_expr(filters) if filters else None

            # 获取向量字段名
            vector_field = next(
                f["name"] for f in self.schema_fields
                if f.get("type") == "float_vector"
            )

            # 执行搜索
            results = collection.search(
                data=[query_vector],
                anns_field=vector_field,
                param=search_params,
                limit=top_k,
                expr=expr,
                output_fields=output_fields
            )

            # 转换结果
            search_results = []
            for hit in results[0]:
                result = SearchResult(
                    id=str(hit.id),
                    score=float(hit.distance),
                    vector=None,  # Milvus 默认不返回向量
                    metadata={
                        field: getattr(hit.entity, field)
                        for field in (output_fields or [])
                    }
                )
                search_results.append(result)

            return search_results

        except Exception as e:
            self.logger.error(f"Failed to search vectors: {e}")
            raise

    def delete_vectors(
        self,
        ids: Optional[List[str]] = None,
        filters: Optional[Dict[str, Any]] = None
    ) -> int:
        """删除 Milvus 中的向量"""
        try:
            collection = Collection(self.collection_name)

            if ids:
                expr = f"id in {ids}"
            elif filters:
                expr = self._build_filter_expr(filters)
            else:
                raise ValueError("Must provide either ids or filters")

            result = collection.delete(expr)
            collection.flush()

            return result.delete_count

        except Exception as e:
            self.logger.error(f"Failed to delete vectors: {e}")
            raise

    def update_vectors(
        self,
        ids: List[str],
        vectors: Optional[List[List[float]]] = None,
        metadata: Optional[List[Dict[str, Any]]] = None
    ) -> int:
        """更新 Milvus 中的向量（先删除后插入）"""
        try:
            # Milvus 不支持直接更新，需要先删除后插入
            self.delete_vectors(ids=ids)

            if vectors and metadata:
                self.insert_vectors(vectors, metadata, ids)
                return len(ids)

            return 0

        except Exception as e:
            self.logger.error(f"Failed to update vectors: {e}")
            raise

    def get_collection_stats(self) -> Dict[str, Any]:
        """获取 Milvus 集合统计信息"""
        try:
            collection = Collection(self.collection_name)
            stats = collection.num_entities

            return {
                "num_entities": stats,
                "collection_name": self.collection_name,
                "schema": [f.to_dict() for f in collection.schema.fields]
            }

        except Exception as e:
            self.logger.error(f"Failed to get collection stats: {e}")
            return {}

    # ============ Milvus 特定方法 ============

    def _build_field_schema(self, field_def: Dict[str, Any]) -> FieldSchema:
        """构建 Milvus FieldSchema"""
        # 类型映射
        type_mapping = {
            "string": DataType.VARCHAR,
            "int8": DataType.INT8,
            "int16": DataType.INT16,
            "int32": DataType.INT32,
            "int64": DataType.INT64,
            "float": DataType.FLOAT,
            "double": DataType.DOUBLE,
            "bool": DataType.BOOL,
            "json": DataType.JSON,
            "array": DataType.ARRAY,
            "float_vector": DataType.FLOAT_VECTOR,
        }

        dtype = type_mapping.get(field_def["type"])

        # 构建参数
        params = {
            "name": field_def["name"],
            "dtype": dtype,
            "description": field_def.get("description", ""),
        }

        # VARCHAR 需要 max_length
        if dtype == DataType.VARCHAR:
            params["max_length"] = field_def.get("max_length", 65535)

        # 向量字段需要 dim
        if dtype == DataType.FLOAT_VECTOR:
            params["dim"] = field_def.get("dimension")

        # 主键标记
        if field_def.get("primary_key"):
            params["is_primary"] = True
            params["auto_id"] = field_def.get("auto_id", False)

        return FieldSchema(**params)

    def _convert_to_column_format(self, data: List[Dict[str, Any]]) -> List[List[Any]]:
        """将行格式数据转换为列格式（Milvus 要求）"""
        if not data:
            return []

        # 获取所有字段名
        fields = list(data[0].keys())

        # 转换为列格式
        entities = []
        for field in fields:
            column = [row[field] for row in data]
            entities.append(column)

        return entities

    def _build_filter_expr(self, filters: Dict[str, Any]) -> str:
        """构建 Milvus 过滤表达式"""
        # 简单实现，支持基本的等值和范围查询
        conditions = []

        for field, value in filters.items():
            if isinstance(value, dict):
                # 范围查询：{"age": {"$gt": 18, "$lt": 60}}
                for op, val in value.items():
                    if op == "$gt":
                        conditions.append(f"{field} > {val}")
                    elif op == "$gte":
                        conditions.append(f"{field} >= {val}")
                    elif op == "$lt":
                        conditions.append(f"{field} < {val}")
                    elif op == "$lte":
                        conditions.append(f"{field} <= {val}")
            elif isinstance(value, (list, tuple)):
                # IN 查询：{"status": ["active", "pending"]}
                conditions.append(f"{field} in {list(value)}")
            else:
                # 等值查询：{"doc_id": "123"}
                if isinstance(value, str):
                    conditions.append(f'{field} == "{value}"')
                else:
                    conditions.append(f"{field} == {value}")

        return " && ".join(conditions) if conditions else ""

    def close(self):
        """关闭 Milvus 连接"""
        connections.disconnect("default")
```

### 4.3 其他策略实现概要

#### DashVector 策略

```python
# api/src/services/function/vector_store/strategies/dashvector_store.py

from dashvector import Client, Doc
from ..factory.base import BaseVectorStore

class DashVectorStore(BaseVectorStore):
    """DashVector（阿里云）向量存储实现"""

    def _init_client(self):
        """初始化 DashVector 客户端"""
        conn_params = self.config.connection_params
        return Client(
            api_key=conn_params.get("api_key"),
            endpoint=conn_params.get("endpoint")
        )

    def create_collection(self) -> bool:
        """创建 DashVector 集合"""
        # DashVector 使用 Collection 概念
        # 支持自动创建索引
        ...

    # 实现其他抽象方法...
```

#### Chroma 策略

```python
# api/src/services/function/vector_store/strategies/chroma_store.py

import chromadb
from chromadb.config import Settings
from ..factory.base import BaseVectorStore

class ChromaVectorStore(BaseVectorStore):
    """Chroma 向量存储实现"""

    def _init_client(self):
        """初始化 Chroma 客户端"""
        conn_params = self.config.connection_params

        if conn_params.get("persist_directory"):
            # 持久化模式
            return chromadb.Client(Settings(
                persist_directory=conn_params["persist_directory"]
            ))
        else:
            # 内存模式
            return chromadb.Client()

    def create_collection(self) -> bool:
        """创建 Chroma 集合"""
        # Chroma 在首次使用时自动创建集合
        # 支持自定义距离函数和元数据
        ...

    # 实现其他抽象方法...
```

#### Elasticsearch 策略

```python
# api/src/services/function/vector_store/strategies/elasticsearch_store.py

from elasticsearch import Elasticsearch
from ..factory.base import BaseVectorStore

class ElasticsearchVectorStore(BaseVectorStore):
    """Elasticsearch 向量存储实现"""

    def _init_client(self):
        """初始化 Elasticsearch 客户端"""
        conn_params = self.config.connection_params
        return Elasticsearch(
            hosts=[conn_params.get("host", "localhost:9200")],
            basic_auth=(
                conn_params.get("username"),
                conn_params.get("password")
            )
        )

    def create_collection(self) -> bool:
        """创建 Elasticsearch 索引"""
        # Elasticsearch 使用 Index + Mapping
        # 支持 dense_vector 字段类型
        ...

    def search_vectors(self, query_vector, top_k=10, filters=None, output_fields=None):
        """使用 KNN 搜索"""
        # Elasticsearch 7.3+ 支持 KNN 搜索
        # 使用 script_score 查询
        ...

    # 实现其他抽象方法...
```

---

## 5. 工厂模式实现

### 5.1 工厂类设计

```python
# api/src/services/function/vector_store/factory/factory.py

from typing import Dict, Type, Union
from .base import BaseVectorStore, VectorStoreConfig
from ..strategies.milvus_store import MilvusVectorStore
from ..strategies.dashvector_store import DashVectorStore
from ..strategies.chroma_store import ChromaVectorStore
from ..strategies.elasticsearch_store import ElasticsearchVectorStore

class VectorStoreFactory:
    """向量存储工厂类"""

    # 策略注册表
    _strategy_registry: Dict[str, Type[BaseVectorStore]] = {}

    @classmethod
    def register_strategy(cls, provider: str, strategy_class: Type[BaseVectorStore]):
        """
        注册新的向量存储策略

        Args:
            provider: 供应商标识（如 "milvus", "dashvector"）
            strategy_class: 策略类
        """
        cls._strategy_registry[provider.lower()] = strategy_class

    @classmethod
    def create(
        cls,
        provider: str,
        vector_db_name: str,
        connection_params: Dict[str, Any],
        collection_config: Dict[str, Any]
    ) -> BaseVectorStore:
        """
        创建向量存储实例

        Args:
            provider: 供应商标识
            vector_db_name: 数据库名称
            connection_params: 连接参数
            collection_config: 集合配置（包含 schema, index, mapping）

        Returns:
            向量存储实例

        Raises:
            ValueError: 如果供应商不支持
        """
        # 初始化注册表（延迟加载）
        if not cls._strategy_registry:
            cls._init_registry()

        provider_key = provider.lower()

        if provider_key not in cls._strategy_registry:
            raise ValueError(
                f"Unsupported vector store provider: {provider}. "
                f"Supported providers: {list(cls._strategy_registry.keys())}"
            )

        # 构建配置
        config = VectorStoreConfig(
            provider=provider,
            vector_db_name=vector_db_name,
            connection_params=connection_params,
            collection_name=collection_config.get("collection_name"),
            schema_fields=collection_config.get("schema_fields"),
            index_config=collection_config.get("index_config"),
            field_mapping=collection_config.get("field_mapping")
        )

        # 创建实例
        strategy_class = cls._strategy_registry[provider_key]
        instance = strategy_class(config)

        return instance

    @classmethod
    def _init_registry(cls):
        """初始化策略注册表"""
        cls.register_strategy("milvus", MilvusVectorStore)
        cls.register_strategy("dashvector", DashVectorStore)
        cls.register_strategy("chroma", ChromaVectorStore)
        cls.register_strategy("elasticsearch", ElasticsearchVectorStore)

    @classmethod
    def get_supported_providers(cls) -> List[str]:
        """获取支持的供应商列表"""
        if not cls._strategy_registry:
            cls._init_registry()
        return list(cls._strategy_registry.keys())

# 便捷函数
def create_vector_store(
    provider: str,
    vector_db_name: str,
    connection_params: Dict[str, Any],
    collection_config: Dict[str, Any]
) -> BaseVectorStore:
    """创建向量存储实例的便捷函数"""
    return VectorStoreFactory.create(
        provider, vector_db_name, connection_params, collection_config
    )
```

---

## 6. 服务层设计

### 6.1 向量存储服务

```python
# api/src/services/function/vector_store/vector_store_service.py

from typing import List, Dict, Any, Optional
from sqlmodel import Session, select
from ...models.vector_database import VectorDatabase
from ...models.vector_collection import VectorCollection
from .factory.factory import VectorStoreFactory
from .factory.base import BaseVectorStore

class VectorStoreService:
    """向量存储服务类"""

    def __init__(self, session: Session):
        self.session = session

    async def create_and_store_vectors(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        创建集合并存储向量

        Args:
            provider: 供应商
            vector_db_name: 数据库名称
            collection_name: 集合名称
            vectors: 向量列表
            metadata: 元数据列表
            ids: 可选的ID列表

        Returns:
            存储结果
        """
        # 1. 获取数据库配置
        vector_db = await self._get_vector_database(provider, vector_db_name)
        if not vector_db or not vector_db.enable:
            raise ValueError(f"Vector database {provider}/{vector_db_name} not found or disabled")

        # 2. 获取或创建集合配置
        collection = await self._get_or_create_collection(
            provider, vector_db_name, collection_name
        )

        # 3. 创建向量存储实例
        store = self._create_store_instance(vector_db, collection)

        # 4. 确保集合存在
        if not store.collection_exists():
            store.create_collection()

        # 5. 插入向量
        inserted_ids = store.insert_vectors(vectors, metadata, ids)

        # 6. 关闭连接
        store.close()

        return {
            "success": True,
            "collection_name": collection_name,
            "inserted_count": len(inserted_ids),
            "ids": inserted_ids
        }

    async def search_similar_vectors(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
        output_fields: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        搜索相似向量

        Args:
            provider: 供应商
            vector_db_name: 数据库名称
            collection_name: 集合名称
            query_vector: 查询向量
            top_k: 返回结果数量
            filters: 过滤条件
            output_fields: 输出字段

        Returns:
            搜索结果列表
        """
        # 1. 获取配置
        vector_db = await self._get_vector_database(provider, vector_db_name)
        collection = await self._get_collection(provider, vector_db_name, collection_name)

        # 2. 创建存储实例
        store = self._create_store_instance(vector_db, collection)

        # 3. 执行搜索
        results = store.search_vectors(query_vector, top_k, filters, output_fields)

        # 4. 关闭连接
        store.close()

        return [result.dict() for result in results]

    async def delete_vectors_by_filters(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        filters: Dict[str, Any]
    ) -> int:
        """
        根据过滤条件删除向量

        Args:
            provider: 供应商
            vector_db_name: 数据库名称
            collection_name: 集合名称
            filters: 过滤条件

        Returns:
            删除的向量数量
        """
        vector_db = await self._get_vector_database(provider, vector_db_name)
        collection = await self._get_collection(provider, vector_db_name, collection_name)

        store = self._create_store_instance(vector_db, collection)
        deleted_count = store.delete_vectors(filters=filters)
        store.close()

        return deleted_count

    # ============ 私有方法 ============

    async def _get_vector_database(
        self, provider: str, vector_db_name: str
    ) -> Optional[VectorDatabase]:
        """获取向量数据库配置"""
        statement = select(VectorDatabase).where(
            VectorDatabase.provider == provider,
            VectorDatabase.vector_db_name == vector_db_name
        )
        result = await self.session.exec(statement)
        return result.first()

    async def _get_collection(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> Optional[VectorCollection]:
        """获取集合配置"""
        statement = select(VectorCollection).where(
            VectorCollection.provider == provider,
            VectorCollection.vector_db_name == vector_db_name,
            VectorCollection.collection_name == collection_name
        )
        result = await self.session.exec(statement)
        return result.first()

    async def _get_or_create_collection(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> VectorCollection:
        """获取或创建集合配置"""
        collection = await self._get_collection(provider, vector_db_name, collection_name)

        if not collection:
            # 使用默认配置创建集合
            collection = VectorCollection(
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=collection_name,
                collection_display_name=collection_name,
                schema_fields=self._get_default_schema(),
                index_config=self._get_default_index_config(),
                field_mapping=self._get_default_field_mapping()
            )
            self.session.add(collection)
            await self.session.commit()
            await self.session.refresh(collection)

        return collection

    def _create_store_instance(
        self, vector_db: VectorDatabase, collection: VectorCollection
    ) -> BaseVectorStore:
        """创建向量存储实例"""
        # 解析连接参数
        connection_params = self._parse_connection_params(vector_db.parameters)

        # 集合配置
        collection_config = {
            "collection_name": collection.collection_name,
            "schema_fields": collection.schema_fields,
            "index_config": collection.index_config,
            "field_mapping": collection.field_mapping
        }

        # 使用工厂创建实例
        return VectorStoreFactory.create(
            vector_db.provider,
            vector_db.vector_db_name,
            connection_params,
            collection_config
        )

    def _parse_connection_params(self, parameters: List[Dict[str, Any]]) -> Dict[str, Any]:
        """从参数定义中提取连接参数"""
        conn_params = {}
        for param in parameters:
            name = param.get("name")
            default = param.get("default")
            if default is not None:
                conn_params[name] = default
        return conn_params

    def _get_default_schema(self) -> List[Dict[str, Any]]:
        """获取默认 Schema"""
        return [
            {
                "name": "id",
                "type": "string",
                "primary_key": True,
                "auto_id": False,
                "max_length": 128
            },
            {
                "name": "vector",
                "type": "float_vector",
                "dimension": 768
            },
            {
                "name": "content",
                "type": "string",
                "max_length": 65535
            },
            {
                "name": "metadata",
                "type": "json"
            }
        ]

    def _get_default_index_config(self) -> Dict[str, Any]:
        """获取默认索引配置"""
        return {
            "metric_type": "L2",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 1024}
        }

    def _get_default_field_mapping(self) -> Dict[str, Any]:
        """获取默认字段映射"""
        return {
            "mappings": {
                "id": {"source": "chunk_id"},
                "vector": {"source": "embedding"},
                "content": {"source": "page_content"},
                "metadata": {"source": "metadata"}
            }
        }
```

### 6.2 Collection 管理器

```python
# api/src/services/function/vector_store/collection_manager.py

from typing import List, Dict, Any, Optional
from sqlmodel import Session, select
from ...models.vector_collection import VectorCollection, VectorCollectionCreate

class CollectionManager:
    """Collection 管理器"""

    def __init__(self, session: Session):
        self.session = session

    async def create_collection(
        self, collection_data: VectorCollectionCreate
    ) -> VectorCollection:
        """创建新的 Collection"""
        # 验证 Schema
        self._validate_schema(collection_data.schema_fields)

        # 验证唯一性
        existing = await self.get_collection(
            collection_data.provider,
            collection_data.vector_db_name,
            collection_data.collection_name
        )
        if existing:
            raise ValueError(f"Collection {collection_data.collection_name} already exists")

        # 创建记录
        collection = VectorCollection.from_orm(collection_data)
        self.session.add(collection)
        await self.session.commit()
        await self.session.refresh(collection)

        return collection

    async def get_collection(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> Optional[VectorCollection]:
        """获取 Collection"""
        statement = select(VectorCollection).where(
            VectorCollection.provider == provider,
            VectorCollection.vector_db_name == vector_db_name,
            VectorCollection.collection_name == collection_name
        )
        result = await self.session.exec(statement)
        return result.first()

    async def list_collections(
        self, provider: Optional[str] = None, vector_db_name: Optional[str] = None
    ) -> List[VectorCollection]:
        """列出所有 Collection"""
        statement = select(VectorCollection)

        if provider:
            statement = statement.where(VectorCollection.provider == provider)
        if vector_db_name:
            statement = statement.where(VectorCollection.vector_db_name == vector_db_name)

        result = await self.session.exec(statement)
        return result.all()

    async def update_collection(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        update_data: Dict[str, Any]
    ) -> VectorCollection:
        """更新 Collection"""
        collection = await self.get_collection(provider, vector_db_name, collection_name)
        if not collection:
            raise ValueError(f"Collection {collection_name} not found")

        # 更新字段
        for key, value in update_data.items():
            if hasattr(collection, key) and value is not None:
                setattr(collection, key, value)

        self.session.add(collection)
        await self.session.commit()
        await self.session.refresh(collection)

        return collection

    async def delete_collection(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> bool:
        """删除 Collection"""
        collection = await self.get_collection(provider, vector_db_name, collection_name)
        if not collection:
            return False

        await self.session.delete(collection)
        await self.session.commit()

        return True

    def _validate_schema(self, schema_fields: List[Dict[str, Any]]) -> bool:
        """验证 Schema 定义"""
        # 检查是否有主键
        has_primary_key = any(field.get("primary_key") for field in schema_fields)
        if not has_primary_key:
            raise ValueError("Schema must have a primary key field")

        # 检查是否有向量字段
        has_vector = any(field.get("type") == "float_vector" for field in schema_fields)
        if not has_vector:
            raise ValueError("Schema must have at least one vector field")

        # 检查向量字段是否有 dimension
        for field in schema_fields:
            if field.get("type") == "float_vector":
                if "dimension" not in field:
                    raise ValueError(f"Vector field {field['name']} must have dimension")

        return True
```

---

## 7. API 路由设计

```python
# api/src/api/function/vector_store_api.py

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session
from typing import List, Dict, Any, Optional
from ...core.database import get_session
from ...services.function.vector_store.vector_store_service import VectorStoreService
from ...services.function.vector_store.collection_manager import CollectionManager
from ...schemas.vector_store_schema import (
    CollectionCreateRequest,
    CollectionResponse,
    VectorStoreRequest,
    VectorStoreResponse,
    VectorSearchRequest,
    VectorSearchResponse
)

router = APIRouter(prefix="/vector-store", tags=["Vector Store"])

# ============ Collection 管理 ============

@router.post("/collections", response_model=CollectionResponse)
async def create_collection(
    request: CollectionCreateRequest,
    session: Session = Depends(get_session)
):
    """创建向量集合"""
    try:
        manager = CollectionManager(session)
        collection = await manager.create_collection(request)
        return {"success": True, "data": collection}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/collections", response_model=List[CollectionResponse])
async def list_collections(
    provider: Optional[str] = None,
    vector_db_name: Optional[str] = None,
    session: Session = Depends(get_session)
):
    """列出所有集合"""
    manager = CollectionManager(session)
    collections = await manager.list_collections(provider, vector_db_name)
    return [{"success": True, "data": c} for c in collections]

@router.get("/collections/{provider}/{vector_db_name}/{collection_name}")
async def get_collection(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    session: Session = Depends(get_session)
):
    """获取集合详情"""
    manager = CollectionManager(session)
    collection = await manager.get_collection(provider, vector_db_name, collection_name)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")
    return {"success": True, "data": collection}

@router.delete("/collections/{provider}/{vector_db_name}/{collection_name}")
async def delete_collection(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    session: Session = Depends(get_session)
):
    """删除集合"""
    manager = CollectionManager(session)
    success = await manager.delete_collection(provider, vector_db_name, collection_name)
    if not success:
        raise HTTPException(status_code=404, detail="Collection not found")
    return {"success": True, "message": "Collection deleted successfully"}

# ============ 向量操作 ============

@router.post("/store", response_model=VectorStoreResponse)
async def store_vectors(
    request: VectorStoreRequest,
    session: Session = Depends(get_session)
):
    """存储向量到集合"""
    try:
        service = VectorStoreService(session)
        result = await service.create_and_store_vectors(
            provider=request.provider,
            vector_db_name=request.vector_db_name,
            collection_name=request.collection_name,
            vectors=request.vectors,
            metadata=request.metadata,
            ids=request.ids
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/search", response_model=VectorSearchResponse)
async def search_vectors(
    request: VectorSearchRequest,
    session: Session = Depends(get_session)
):
    """搜索相似向量"""
    try:
        service = VectorStoreService(session)
        results = await service.search_similar_vectors(
            provider=request.provider,
            vector_db_name=request.vector_db_name,
            collection_name=request.collection_name,
            query_vector=request.query_vector,
            top_k=request.top_k,
            filters=request.filters,
            output_fields=request.output_fields
        )
        return {
            "success": True,
            "data": {
                "results": results,
                "total": len(results)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.delete("/vectors")
async def delete_vectors(
    provider: str,
    vector_db_name: str,
    collection_name: str,
    filters: Dict[str, Any],
    session: Session = Depends(get_session)
):
    """删除向量"""
    try:
        service = VectorStoreService(session)
        deleted_count = await service.delete_vectors_by_filters(
            provider, vector_db_name, collection_name, filters
        )
        return {
            "success": True,
            "message": f"Deleted {deleted_count} vectors"
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
```

---

## 8. 使用示例

### 8.1 创建 Collection

```python
# 1. 定义 Schema
schema_fields = [
    {
        "name": "id",
        "type": "string",
        "primary_key": True,
        "auto_id": False,
        "max_length": 128,
        "description": "唯一ID"
    },
    {
        "name": "vector",
        "type": "float_vector",
        "dimension": 768,
        "description": "BGE嵌入向量"
    },
    {
        "name": "content",
        "type": "string",
        "max_length": 65535,
        "description": "文本内容"
    },
    {
        "name": "doc_id",
        "type": "string",
        "max_length": 255,
        "indexed": True,
        "description": "文档ID"
    },
    {
        "name": "chunk_index",
        "type": "int32",
        "indexed": True,
        "description": "分块索引"
    },
    {
        "name": "metadata",
        "type": "json",
        "description": "元数据"
    }
]

# 2. 定义索引配置
index_config = {
    "metric_type": "L2",
    "index_type": "IVF_FLAT",
    "params": {"nlist": 1024}
}

# 3. 定义字段映射
field_mapping = {
    "mappings": {
        "id": {"source": "chunk_id"},
        "vector": {"source": "embedding"},
        "content": {"source": "page_content"},
        "doc_id": {"source": "metadata.doc_id", "default": "unknown"},
        "chunk_index": {"source": "metadata.chunk_index", "transformer": "int", "default": 0},
        "metadata": {"source": "metadata"}
    }
}

# 4. 创建 Collection
POST /api/v1/vector-store/collections
{
    "provider": "milvus",
    "vector_db_name": "milvus",
    "collection_name": "rag_documents",
    "collection_display_name": "RAG文档集合",
    "description": "用于RAG的文档向量存储",
    "schema_fields": schema_fields,
    "index_config": index_config,
    "field_mapping": field_mapping
}
```

### 8.2 存储向量

```python
# 准备数据
vectors = [[0.1, 0.2, ...], [0.3, 0.4, ...]]  # 768维向量
metadata = [
    {
        "chunk_id": "doc1_chunk_0",
        "page_content": "这是第一段文本内容...",
        "metadata": {
            "doc_id": "doc1",
            "chunk_index": 0,
            "source": "example.pdf",
            "page": 1
        }
    },
    {
        "chunk_id": "doc1_chunk_1",
        "page_content": "这是第二段文本内容...",
        "metadata": {
            "doc_id": "doc1",
            "chunk_index": 1,
            "source": "example.pdf",
            "page": 1
        }
    }
]

# 存储向量
POST /api/v1/vector-store/store
{
    "provider": "milvus",
    "vector_db_name": "milvus",
    "collection_name": "rag_documents",
    "vectors": vectors,
    "metadata": metadata
}
```

### 8.3 搜索向量

```python
# 搜索相似向量
POST /api/v1/vector-store/search
{
    "provider": "milvus",
    "vector_db_name": "milvus",
    "collection_name": "rag_documents",
    "query_vector": [0.15, 0.25, ...],  # 查询向量
    "top_k": 5,
    "filters": {
        "doc_id": "doc1",         # 只搜索 doc1 的分块
        "chunk_index": {
            "$gte": 0,
            "$lt": 10
        }
    },
    "output_fields": ["content", "doc_id", "chunk_index", "metadata"]
}

# 返回结果
{
    "success": true,
    "data": {
        "results": [
            {
                "id": "doc1_chunk_0",
                "score": 0.05,
                "metadata": {
                    "content": "这是第一段文本内容...",
                    "doc_id": "doc1",
                    "chunk_index": 0,
                    "metadata": {...}
                }
            },
            ...
        ],
        "total": 5
    }
}
```

---

## 9. 扩展性设计

### 9.1 添加新的向量数据库

要支持新的向量数据库（如 Pinecone, Weaviate），只需：

1. **创建策略类**：继承 `BaseVectorStore`，实现所有抽象方法
2. **注册策略**：在 `VectorStoreFactory._init_registry()` 中注册
3. **更新数据库配置**：在 `vector_database` 表中添加配置记录

```python
# 示例：添加 Pinecone 支持
class PineconeVectorStore(BaseVectorStore):
    def _init_client(self):
        import pinecone
        conn_params = self.config.connection_params
        pinecone.init(
            api_key=conn_params["api_key"],
            environment=conn_params["environment"]
        )
        return pinecone

    # 实现其他方法...

# 注册
VectorStoreFactory.register_strategy("pinecone", PineconeVectorStore)
```

### 9.2 自定义字段映射

支持复杂的字段映射和转换：

```python
# 示例：复杂映射
field_mapping = {
    "mappings": {
        "id": {
            "source": "chunk_id",
            "transformer": "lambda x: f'vec_{x}'"  # 添加前缀
        },
        "timestamp": {
            "source": "created_at",
            "transformer": "timestamp",  # 转换为时间戳
            "default": 0
        },
        "tags": {
            "source": "metadata.tags",
            "transformer": "lambda x: list(set(x))",  # 去重
            "default": []
        }
    }
}
```

### 9.3 批量操作优化

```python
# 在基类中添加批量操作方法
class BaseVectorStore(ABC):

    def insert_vectors_batch(
        self,
        batch_size: int = 100,
        **kwargs
    ):
        """批量插入（分批处理，避免内存溢出）"""
        vectors = kwargs["vectors"]
        metadata = kwargs["metadata"]

        results = []
        for i in range(0, len(vectors), batch_size):
            batch_vectors = vectors[i:i+batch_size]
            batch_metadata = metadata[i:i+batch_size]

            batch_ids = self.insert_vectors(batch_vectors, batch_metadata)
            results.extend(batch_ids)

        return results
```

---

## 10. 数据库 Schema

### 10.1 vector_collection 表

```sql
CREATE TABLE IF NOT EXISTS vector_collection (
    id INT AUTO_INCREMENT PRIMARY KEY,
    collection_name VARCHAR(128) NOT NULL COMMENT '集合名称',
    collection_display_name VARCHAR(256) NOT NULL COMMENT '集合显示名称',
    description TEXT COMMENT '集合描述',

    provider VARCHAR(64) NOT NULL COMMENT '向量数据库供应商',
    vector_db_name VARCHAR(50) NOT NULL COMMENT '向量数据库名称',

    schema_fields JSON NOT NULL COMMENT 'Schema字段定义',
    index_config JSON NOT NULL COMMENT '索引配置',
    field_mapping JSON NOT NULL COMMENT '字段映射规则',

    is_active BOOLEAN DEFAULT TRUE COMMENT '是否激活',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY uk_provider_db_collection (provider, vector_db_name, collection_name),
    INDEX idx_provider (provider),
    INDEX idx_collection_name (collection_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='向量集合配置表';
```

### 10.2 初始化数据示例

```sql
-- Milvus 示例集合
INSERT INTO vector_collection (
    collection_name,
    collection_display_name,
    description,
    provider,
    vector_db_name,
    schema_fields,
    index_config,
    field_mapping
) VALUES (
    'default_collection',
    '默认向量集合',
    '用于存储文档向量的默认集合',
    'milvus',
    'milvus',
    '[
        {"name": "id", "type": "string", "primary_key": true, "auto_id": false, "max_length": 128},
        {"name": "vector", "type": "float_vector", "dimension": 768},
        {"name": "content", "type": "string", "max_length": 65535},
        {"name": "metadata", "type": "json"}
    ]',
    '{
        "metric_type": "L2",
        "index_type": "IVF_FLAT",
        "params": {"nlist": 1024}
    }',
    '{
        "mappings": {
            "id": {"source": "chunk_id"},
            "vector": {"source": "embedding"},
            "content": {"source": "page_content"},
            "metadata": {"source": "metadata"}
        }
    }'
);
```

---

## 11. 测试计划

### 11.1 单元测试

```python
# tests/test_vector_store.py

import pytest
from services.function.vector_store.factory.factory import VectorStoreFactory

def test_milvus_store_creation():
    """测试 Milvus 存储实例创建"""
    config = {
        "provider": "milvus",
        "vector_db_name": "test_milvus",
        "connection_params": {"host": "localhost", "port": 19530},
        "collection_config": {...}
    }

    store = VectorStoreFactory.create(**config)
    assert store is not None
    assert store.provider == "milvus"

def test_vector_insertion():
    """测试向量插入"""
    store = ...  # 创建存储实例
    vectors = [[0.1, 0.2], [0.3, 0.4]]
    metadata = [{"id": "1"}, {"id": "2"}]

    ids = store.insert_vectors(vectors, metadata)
    assert len(ids) == 2

def test_vector_search():
    """测试向量搜索"""
    store = ...
    query_vector = [0.15, 0.25]
    results = store.search_vectors(query_vector, top_k=5)

    assert len(results) <= 5
    assert all(hasattr(r, "score") for r in results)
```

### 11.2 集成测试

```python
# tests/integration/test_vector_store_service.py

@pytest.mark.asyncio
async def test_end_to_end_workflow():
    """测试完整的工作流程"""
    service = VectorStoreService(session)

    # 1. 创建集合并存储向量
    result = await service.create_and_store_vectors(
        provider="milvus",
        vector_db_name="test_db",
        collection_name="test_collection",
        vectors=test_vectors,
        metadata=test_metadata
    )
    assert result["success"]

    # 2. 搜索向量
    search_results = await service.search_similar_vectors(
        provider="milvus",
        vector_db_name="test_db",
        collection_name="test_collection",
        query_vector=test_query_vector,
        top_k=5
    )
    assert len(search_results) > 0

    # 3. 删除向量
    deleted = await service.delete_vectors_by_filters(
        provider="milvus",
        vector_db_name="test_db",
        collection_name="test_collection",
        filters={"doc_id": "test_doc"}
    )
    assert deleted > 0
```

---

## 12. 性能优化建议

### 12.1 批量操作

- 使用批量插入减少网络往返
- 每批建议 100-1000 条向量
- 异步处理大规模数据

### 12.2 索引优化

- **IVF_FLAT**: 平衡性能和精度，适合中等规模
- **HNSW**: 高性能搜索，适合大规模数据
- **FLAT**: 精确搜索，适合小规模数据

### 12.3 连接池

```python
# 在工厂中实现连接池
class VectorStoreFactory:
    _connection_pool: Dict[str, Any] = {}

    @classmethod
    def get_or_create_connection(cls, provider: str, conn_params: Dict):
        """获取或创建连接（连接池）"""
        key = f"{provider}_{hash(frozenset(conn_params.items()))}"

        if key not in cls._connection_pool:
            # 创建新连接
            cls._connection_pool[key] = create_connection(provider, conn_params)

        return cls._connection_pool[key]
```

---

## 13. 安全性考虑

### 13.1 参数验证

- 验证向量维度与 Schema 一致
- 检查字段类型和范围
- 防止 SQL/NoSQL 注入

### 13.2 访问控制

- 支持 API Key 认证
- 基于角色的权限控制（RBAC）
- 敏感数据加密存储

### 13.3 数据隔离

- 多租户支持（通过 Collection 隔离）
- 命名空间管理
- 配额限制

---

## 14. 监控和日志

### 14.1 关键指标

- 向量插入速度（QPS）
- 搜索延迟（P50, P95, P99）
- 集合大小和索引状态
- 连接池使用率

### 14.2 日志记录

```python
# 在基类中添加日志
class BaseVectorStore(ABC):
    def insert_vectors(self, vectors, metadata, ids=None):
        start_time = time.time()
        self.logger.info(f"Inserting {len(vectors)} vectors to {self.collection_name}")

        try:
            result = self._insert_impl(vectors, metadata, ids)
            duration = time.time() - start_time
            self.logger.info(f"Inserted {len(result)} vectors in {duration:.2f}s")
            return result
        except Exception as e:
            self.logger.error(f"Failed to insert vectors: {e}", exc_info=True)
            raise
```

---

## 15. 部署建议

### 15.1 依赖安装

```bash
# Milvus
pip install pymilvus

# DashVector
pip install dashvector

# Chroma
pip install chromadb

# Elasticsearch
pip install elasticsearch
```

### 15.2 配置文件

```yaml
# config/vector_stores.yaml
vector_stores:
  milvus:
    enabled: true
    host: localhost
    port: 19530
    connection_timeout: 30

  dashvector:
    enabled: false
    api_key: ${DASHVECTOR_API_KEY}
    endpoint: https://dashvector.aliyuncs.com
```

---

## 16. 总结

本设计方案提供了一个完整的、可扩展的向量存储系统，核心特性包括：

✅ **灵活的 Schema 定义**：支持自定义字段类型和索引配置
✅ **智能字段映射**：自动将切分块数据映射到向量数据库 Schema
✅ **策略+工厂模式**：易于扩展新的向量数据库
✅ **统一的 API 接口**：一致的存储、检索、删除操作
✅ **高性能优化**：批量操作、连接池、索引优化
✅ **完善的配置管理**：与现有系统无缝集成

下一步可以按照本方案逐步实现各个模块，优先实现 Milvus 策略，然后逐步扩展到其他向量数据库。

---

## 附录

### A. 参考资料

- [Milvus 官方文档](https://milvus.io/docs)
- [DashVector 文档](https://help.aliyun.com/document_detail/2510225.html)
- [Chroma 文档](https://docs.trychroma.com/)
- [Elasticsearch Vector Search](https://www.elastic.co/guide/en/elasticsearch/reference/current/knn-search.html)

### B. 代码示例仓库

完整的代码实现可以参考：
- `/api/src/services/function/loaders/` - 加载器策略实现
- `/api/src/services/function/chunks/` - 切块策略实现
- `/api/src/services/function/embedding/` - 嵌入策略实现

### C. 变更历史

| 版本 | 日期 | 变更内容 | 作者 |
|------|------|----------|------|
| v1.0 | 2025-12-29 | 初始版本 | RAG Workbench Team |

---

**文档结束**
