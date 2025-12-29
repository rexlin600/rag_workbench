# 向量存储快速参考

## 🎯 核心设计理念

```
策略模式 + 工厂模式 = 灵活可扩展的向量存储系统
```

---

## 📦 关键组件

### 1. BaseVectorStore（抽象基类）

```python
class BaseVectorStore(ABC):
    # 核心方法
    create_collection()      # 创建集合
    insert_vectors()         # 插入向量
    search_vectors()         # 搜索向量
    delete_vectors()         # 删除向量
    update_vectors()         # 更新向量

    # 辅助方法
    _map_chunk_to_schema()   # 字段映射
    _validate_schema()       # Schema 验证
```

### 2. VectorStoreFactory（工厂类）

```python
class VectorStoreFactory:
    # 注册表
    _strategy_registry = {
        "milvus": MilvusVectorStore,
        "dashvector": DashVectorStore,
        "chroma": ChromaVectorStore,
        "elasticsearch": ElasticsearchVectorStore
    }

    # 创建实例
    @classmethod
    def create(cls, provider, vector_db_name, connection_params, collection_config):
        return strategy_class(config)
```

### 3. VectorStoreService（服务层）

```python
class VectorStoreService:
    create_and_store_vectors()    # 创建集合并存储
    search_similar_vectors()      # 搜索相似向量
    delete_vectors_by_filters()   # 删除向量
```

---

## 🗂️ 数据模型

### VectorCollection（集合配置）

```python
{
    "collection_name": "rag_documents",
    "provider": "milvus",
    "vector_db_name": "milvus",

    # Schema 定义
    "schema_fields": [
        {"name": "id", "type": "string", "primary_key": true},
        {"name": "vector", "type": "float_vector", "dimension": 768},
        {"name": "content", "type": "string"},
        {"name": "metadata", "type": "json"}
    ],

    # 索引配置
    "index_config": {
        "metric_type": "L2",
        "index_type": "IVF_FLAT",
        "params": {"nlist": 1024}
    },

    # 字段映射
    "field_mapping": {
        "mappings": {
            "id": {"source": "chunk_id"},
            "vector": {"source": "embedding"},
            "content": {"source": "page_content"},
            "metadata": {"source": "metadata"}
        }
    }
}
```

---

## 🔄 字段映射机制

### 基本映射

```json
{
  "mappings": {
    "schema_field": {
      "source": "chunk_field",        // 来源字段
      "transformer": "int",            // 可选：转换器
      "default": "unknown"             // 可选：默认值
    }
  }
}
```

### 支持的转换器

| 转换器 | 功能 | 示例 |
|--------|------|------|
| `int` | 转整数 | `"10"` → `10` |
| `float` | 转浮点数 | `"3.14"` → `3.14` |
| `str` | 转字符串 | `123` → `"123"` |
| `bool` | 转布尔值 | `"true"` → `True` |
| `uuid` | 生成UUID | `任意值` → `"uuid-string"` |
| `timestamp` | 当前时间戳 | `任意值` → `1703856000000` |

### 嵌套字段访问

```json
{
  "doc_id": {
    "source": "metadata.doc_id",     // 访问嵌套字段
    "default": "unknown"
  },
  "page": {
    "source": "metadata.page_info.page_number",  // 多层嵌套
    "transformer": "int"
  }
}
```

---

## 📝 Schema 字段类型

### 支持的类型

| 类型 | 说明 | 示例用途 |
|------|------|----------|
| `string` | 字符串 | 文本内容、ID |
| `int8/16/32/64` | 整数 | 索引、计数 |
| `float/double` | 浮点数 | 分数、权重 |
| `bool` | 布尔值 | 标记、状态 |
| `json` | JSON对象 | 复杂元数据 |
| `array` | 数组 | 标签列表 |
| `float_vector` | 向量 | 嵌入向量 |

### Schema 示例

```json
[
  {
    "name": "id",
    "type": "string",
    "primary_key": true,
    "auto_id": false,
    "max_length": 128
  },
  {
    "name": "vector",
    "type": "float_vector",
    "dimension": 768              // 必须指定维度
  },
  {
    "name": "content",
    "type": "string",
    "max_length": 65535,
    "indexed": false              // 是否建索引
  },
  {
    "name": "tags",
    "type": "array",
    "element_type": "string"      // 数组元素类型
  }
]
```

---

## 🎨 索引配置

### 常用索引类型

| 索引类型 | 适用场景 | 特点 |
|---------|---------|------|
| `FLAT` | 小数据集（<10K） | 精确搜索，最慢 |
| `IVF_FLAT` | 中等数据集（10K-1M） | 平衡性能和精度 |
| `IVF_SQ8` | 大数据集（>1M） | 量化压缩，省内存 |
| `HNSW` | 大数据集，高性能 | 最快搜索，占内存 |

### 距离度量

| 度量类型 | 说明 | 适用场景 |
|---------|------|----------|
| `L2` | 欧几里得距离 | 通用向量搜索 |
| `IP` | 内积 | 归一化向量 |
| `COSINE` | 余弦相似度 | 文本相似度 |

### 配置示例

```json
{
  "metric_type": "L2",
  "index_type": "IVF_FLAT",
  "params": {
    "nlist": 1024          // IVF 聚类中心数
  }
}

// HNSW 配置
{
  "metric_type": "COSINE",
  "index_type": "HNSW",
  "params": {
    "M": 16,               // 每层最大边数
    "efConstruction": 200  // 构建时搜索范围
  }
}
```

---

## 🚀 API 快速参考

### 1. 创建 Collection

```http
POST /api/v1/vector-store/collections

{
  "provider": "milvus",
  "vector_db_name": "milvus",
  "collection_name": "my_collection",
  "schema_fields": [...],
  "index_config": {...},
  "field_mapping": {...}
}
```

### 2. 存储向量

```http
POST /api/v1/vector-store/store

{
  "provider": "milvus",
  "vector_db_name": "milvus",
  "collection_name": "my_collection",
  "vectors": [[0.1, 0.2, ...], ...],
  "metadata": [
    {
      "chunk_id": "doc1_chunk_0",
      "page_content": "文本内容",
      "metadata": {"doc_id": "doc1", ...}
    }
  ]
}
```

### 3. 搜索向量

```http
POST /api/v1/vector-store/search

{
  "provider": "milvus",
  "vector_db_name": "milvus",
  "collection_name": "my_collection",
  "query_vector": [0.1, 0.2, ...],
  "top_k": 5,
  "filters": {
    "doc_id": "doc1",
    "chunk_index": {"$gte": 0, "$lt": 10}
  },
  "output_fields": ["content", "metadata"]
}
```

### 4. 删除向量

```http
DELETE /api/v1/vector-store/vectors?provider=milvus&vector_db_name=milvus&collection_name=my_collection

{
  "filters": {
    "doc_id": "doc1"
  }
}
```

---

## 🔍 搜索过滤条件

### 支持的操作符

```python
# 等值查询
{"doc_id": "doc1"}

# 范围查询
{"chunk_index": {"$gt": 0, "$lt": 10}}
{"score": {"$gte": 0.8, "$lte": 1.0}}

# IN 查询
{"status": ["active", "pending"]}

# 组合查询（AND）
{
  "doc_id": "doc1",
  "chunk_index": {"$gte": 0},
  "tags": ["important"]
}
```

---

## 📊 使用流程

### 完整工作流

```
1. 文档加载
   └─> 使用 LoaderFactory 加载文档

2. 文档切块
   └─> 使用 ChunkStrategyFactory 切分文档

3. 文档嵌入
   └─> 使用 EmbeddingStrategyFactory 生成向量

4. 向量存储
   ├─> 创建 Collection（首次）
   ├─> 映射字段（自动）
   └─> 插入向量

5. 向量检索
   ├─> 查询向量嵌入
   ├─> 相似度搜索
   └─> 返回结果
```

### Python 代码示例

```python
# 1. 加载文档
from services.function.loaders.factory.factory import LoaderFactory
loader = LoaderFactory.create("pymupdf_loader", config)
documents = loader.load("example.pdf")

# 2. 切块
from services.function.chunks.factory.factory import ChunkStrategyFactory
chunker = ChunkStrategyFactory.create("simple", config)
chunks = chunker.chunk(documents)

# 3. 嵌入
from services.function.embedding.factory.factory import EmbeddingStrategyFactory
embedder = EmbeddingStrategyFactory.create("huggingface", "bge-base-zh", config)
embeddings = [embedder.embed(chunk.page_content, 768) for chunk in chunks]

# 4. 存储
from services.function.vector_store.factory.factory import VectorStoreFactory
store = VectorStoreFactory.create("milvus", "milvus", conn_params, collection_config)
store.create_collection()
ids = store.insert_vectors(embeddings, [chunk.metadata for chunk in chunks])

# 5. 检索
query_vector = embedder.embed("查询文本", 768)
results = store.search_vectors(query_vector, top_k=5)
```

---

## 🛠️ 添加新数据库

### 步骤

1. **创建策略类**

```python
# strategies/new_db_store.py
from ..factory.base import BaseVectorStore

class NewDBVectorStore(BaseVectorStore):
    def _init_client(self):
        # 初始化客户端
        ...

    def create_collection(self):
        # 实现创建集合
        ...

    # 实现其他抽象方法
    ...
```

2. **注册策略**

```python
# factory/factory.py
from ..strategies.new_db_store import NewDBVectorStore

class VectorStoreFactory:
    @classmethod
    def _init_registry(cls):
        cls.register_strategy("new_db", NewDBVectorStore)
```

3. **添加配置**

```sql
-- 在 vector_database 表中添加配置
INSERT INTO vector_database (provider, vector_db_name, ...)
VALUES ('new_db', 'new_db_instance', ...);
```

---

## 🎓 最佳实践

### 1. Schema 设计

✅ **推荐**
- 主键使用有意义的 ID（如 `doc_id + chunk_index`）
- 向量维度与嵌入模型匹配
- 常用过滤字段建索引
- 使用 JSON 字段存储复杂元数据

❌ **避免**
- 过多的标量字段（影响性能）
- VARCHAR 字段过长
- 不必要的索引

### 2. 索引选择

| 数据量 | 推荐索引 | 说明 |
|--------|---------|------|
| < 10K | FLAT | 精确搜索 |
| 10K - 100K | IVF_FLAT | 平衡性能 |
| 100K - 1M | IVF_SQ8 | 压缩存储 |
| > 1M | HNSW | 高性能 |

### 3. 批量操作

```python
# ✅ 推荐：批量插入
batch_size = 100
for i in range(0, len(vectors), batch_size):
    batch = vectors[i:i+batch_size]
    store.insert_vectors(batch, metadata[i:i+batch_size])

# ❌ 避免：逐条插入
for vec, meta in zip(vectors, metadata):
    store.insert_vectors([vec], [meta])  # 太慢！
```

### 4. 字段映射

```python
# ✅ 推荐：明确映射
{
  "mappings": {
    "doc_id": {"source": "metadata.doc_id", "default": "unknown"},
    "content": {"source": "page_content"},
    "timestamp": {"transformer": "timestamp"}
  }
}

# ❌ 避免：直接使用嵌套结构
# 应该将嵌套字段展开到独立字段，便于过滤和索引
```

---

## 📈 性能调优

### 1. 搜索优化

```python
# 调整搜索参数
search_params = {
    "metric_type": "L2",
    "params": {
        "nprobe": 10,      # 增加 nprobe 提高召回率
        "ef": 64           # HNSW 的 ef 参数
    }
}
```

### 2. 内存优化

- 使用量化索引（IVF_SQ8, IVF_PQ）
- 限制返回字段（output_fields）
- 分批查询大规模结果

### 3. 连接池

```python
# 复用连接，避免频繁创建
store = VectorStoreFactory.get_or_create_connection(
    provider, vector_db_name, conn_params
)
```

---

## 🐛 常见问题

### Q1: 向量维度不匹配

```
错误: Vector dimension mismatch. Expected 768, got 1024.

解决: 确保嵌入模型维度与 Schema 中 dimension 一致
```

### Q2: 集合已存在

```
错误: Collection already exists.

解决: 先检查集合是否存在
if not store.collection_exists():
    store.create_collection()
```

### Q3: 搜索结果为空

```
问题: 搜索返回 0 结果

排查:
1. 检查集合是否已加载（Milvus 需要 load）
2. 验证过滤条件是否过严
3. 确认向量数据已插入
4. 检查距离度量类型
```

### Q4: 字段映射失败

```
错误: KeyError: 'chunk_id'

解决: 检查字段映射配置中的 source 字段是否存在
{
  "id": {"source": "chunk_id"}  // 确保 chunk_id 在数据中存在
}
```

---

## 📚 参考资料

- **详细设计文档**: [vector-store-design.md](./vector-store-design.md)
- **Milvus 文档**: https://milvus.io/docs
- **DashVector 文档**: https://help.aliyun.com/document_detail/2510225.html
- **Chroma 文档**: https://docs.trychroma.com/
- **Elasticsearch Vector Search**: https://www.elastic.co/guide/en/elasticsearch/reference/current/knn-search.html

---

**最后更新**: 2025-12-29
