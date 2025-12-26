# DashVector Collection 概念说明

## 1. DashVector Collection 是什么？

**Collection（集合）** 是 DashVector 中的一个逻辑容器，类似于关系型数据库中的**表（Table）**，用于组织和存储向量数据。

### 1.1 基本概念

- **Collection**：一个逻辑容器，包含多个向量文档（Document）
- **Document**：一个向量数据单元，包含：
  - **向量（Vector）**：高维向量数组，用于相似度搜索
  - **ID**：文档的唯一标识符
  - **字段（Fields）**：结构化元数据（如字符串、数字等）

### 1.2 Collection 的特点

1. **需要预定义 Schema**：
   - 创建 Collection 时必须定义字段 Schema（字段名和数据类型）
   - 支持的数据类型：`str`、`int`、`float`、`bool`、`long`
   - 也可以插入时动态添加未预定义的字段（但性能较低）

2. **固定向量维度**：
   - 每个 Collection 有固定的向量维度（如 768、1536）
   - 所有插入的向量必须具有相同的维度

3. **逻辑隔离**：
   - 不同的 Collection 之间数据完全隔离
   - 可以按业务需求创建多个 Collection

## 2. Collection 在我们系统中的位置

### 2.1 当前系统流程

```
原始文件
    ↓
[1] 加载文档 (Loading)
    ↓ 生成 loaded_document.jsonl
[2] 切块文档 (Chunking)
    ↓ 生成 chunked_document.jsonl
[3] 嵌入文档 (Embedding)
    ↓ 生成 embedded_document.jsonl
[4] 存储到向量数据库 (Vector Database) ← Collection 在这里使用
    ↓
向量检索服务
```

### 2.2 各环节的对应关系

| 系统环节 | 数据存储 | 对应 DashVector 概念 | 说明 |
|---------|---------|---------------------|------|
| **加载文档** | `loaded_document.jsonl` | - | 原始文档内容，尚未向量化 |
| **切块文档** | `chunked_document.jsonl` | - | 文档切块，包含 Schema 元数据 |
| **嵌入文档** | `embedded_document.jsonl` | **Document** | 向量化的文档，包含向量和 Schema |
| **向量数据库** | DashVector 服务 | **Collection** | 存储和管理所有向量文档 |

### 2.3 Collection 的作用

Collection 是**向量数据库层面的逻辑容器**，用于：

1. **组织数据**：
   - 将具有相似特征（如文档类型、向量维度、Schema 结构）的文档组织在一起
   - 例如：所有 CSV 类型的文档可以放在一个 Collection 中

2. **定义 Schema**：
   - 预定义字段类型，提高检索性能
   - 例如：`product_name: str`, `price: float`, `category: str`

3. **支持检索**：
   - 基于向量进行相似度搜索
   - 基于 Schema 字段进行条件过滤

## 3. Collection 与系统各环节的详细关系

### 3.1 加载文档阶段

**输入**：原始文件（CSV、PDF、Word 等）  
**输出**：`loaded_document.jsonl`

**与 Collection 的关系**：
- 此阶段**不涉及** Collection
- 但加载器提取的结构化信息（如 CSV 的列名）会影响后续的 Schema 生成

### 3.2 切块文档阶段

**输入**：`loaded_document.jsonl`  
**输出**：`chunked_document.jsonl`

**关键数据**：
- 每个切块包含 `metadata.schema`（JSON 对象）
- Schema 包含从文档中提取的结构化信息

**与 Collection 的关系**：
- Schema 信息会**传递**到嵌入文档阶段
- 最终用于构建 Collection 的字段 Schema

**示例 Schema**：
```json
{
  "product_name": "笔记本电脑",
  "price": 5999.99,
  "category": "电子产品",
  "brand": "联想"
}
```

### 3.3 嵌入文档阶段

**输入**：`chunked_document.jsonl`  
**输出**：`embedded_document.jsonl`

**关键数据**：
- 每个嵌入文档包含：
  - `content`：原始文本内容
  - `embedding`：向量数组（如 1536 维）
  - `metadata.schema`：从切块文档复制的 Schema

**与 Collection 的关系**：
- 此阶段**准备**数据，但尚未存储到向量数据库
- 向量维度决定了应该使用哪个 Collection（或创建新 Collection）

**示例嵌入文档**：
```json
{
  "content": "这是一款高性能笔记本电脑...",
  "embedding": [0.123, -0.456, 0.789, ...],  // 1536 维向量
  "metadata": {
    "embedding_id": "embed_001",
    "schema": {
      "product_name": "笔记本电脑",
      "price": 5999.99,
      "category": "电子产品"
    }
  }
}
```

### 3.4 存储到向量数据库阶段（Collection 使用）

**输入**：`embedded_document.jsonl`  
**输出**：存储到 DashVector Collection

**关键操作**：

1. **Collection 创建/选择**：
   ```python
   # 根据文档类型和向量维度选择或创建 Collection
   collection_name = f"doc_csv_{dimension}d"  # 如 "doc_csv_1536d"
   
   # 如果 Collection 不存在，创建它
   if not collection_exists(collection_name):
       # 从嵌入文档的 Schema 构建 Collection Schema
       fields_schema = build_collection_schema(embedded_documents)
       
       client.create(
           name=collection_name,
           dimension=1536,  # 向量维度
           fields_schema={
               "product_name": str,
               "price": float,
               "category": str,
               "brand": str
           }
       )
   ```

2. **文档插入**：
   ```python
   # 将嵌入文档插入到 Collection
   for embedded_doc in embedded_documents:
       collection.upsert(
           id=embedded_doc["metadata"]["embedding_id"],
           vector=embedded_doc["embedding"],  # 向量
           fields={
               **embedded_doc["metadata"]["schema"],  # Schema 字段
               "content": embedded_doc["content"],    # 内容（可选）
               "doc_id": embedded_doc["metadata"]["doc_id"],
               "chunk_id": embedded_doc["metadata"]["ref_chunk_id"]
           }
       )
   ```

**与 Collection 的关系**：
- Collection 是**实际存储**向量数据的地方
- 一个 Collection 可以包含多个嵌入文档
- Collection 的 Schema 定义了可以存储哪些字段

## 4. Collection 的设计策略

### 4.1 按文档类型创建 Collection（推荐）

**策略**：为每种文档类型创建独立的 Collection

**示例**：
- `doc_csv_1536d`：存储所有 CSV 文档的向量（1536 维）
- `doc_pdf_1536d`：存储所有 PDF 文档的向量（1536 维）
- `doc_json_768d`：存储所有 JSON 文档的向量（768 维）

**优势**：
- Schema 更统一（同类型文档的 Schema 结构相似）
- 检索时更容易过滤（按文档类型）
- 管理更清晰

### 4.2 按向量维度创建 Collection

**策略**：为每种向量维度创建独立的 Collection

**示例**：
- `common_768d`：存储所有 768 维向量
- `common_1536d`：存储所有 1536 维向量

**适用场景**：
- 文档类型多样，但向量维度统一
- 需要跨文档类型检索

### 4.3 按业务场景创建 Collection

**策略**：按业务需求创建 Collection

**示例**：
- `product_catalog_1536d`：产品目录
- `user_queries_1536d`：用户查询
- `knowledge_base_1536d`：知识库

**适用场景**：
- 有明确的业务分类
- 不同业务场景的检索需求不同

## 5. Collection 与 Schema 的映射关系

### 5.1 Schema 流转过程

```
切块文档 (chunked_document.jsonl)
    ↓ metadata.schema
嵌入文档 (embedded_document.jsonl)
    ↓ metadata.schema (复制)
Collection Schema 构建
    ↓ 扁平化 + 类型映射
DashVector Collection
    ↓ fields_schema
文档插入时的字段
```

### 5.2 Schema 转换示例

**切块文档的 Schema**（嵌套结构）：
```json
{
  "product": {
    "id": 1,
    "name": "笔记本电脑",
    "price": 5999.99
  },
  "category": "电子产品"
}
```

**Collection Schema**（扁平化）：
```python
{
    "product_id": int,
    "product_name": str,
    "product_price": float,
    "category": str
}
```

**插入文档时的字段**：
```python
{
    "product_id": 1,
    "product_name": "笔记本电脑",
    "product_price": 5999.99,
    "category": "电子产品"
}
```

## 6. 总结

### 6.1 Collection 的本质

- **Collection** 是 DashVector 中的**逻辑容器**，类似于数据库表
- 用于**组织和存储**向量化的文档数据
- 需要**预定义 Schema**，支持高效检索和过滤

### 6.2 在我们系统中的位置

- Collection 位于**嵌入文档之后**，是向量数据的**最终存储位置**
- 当前系统流程：加载 → 切块 → 嵌入 → **存储到 Collection**（待实现）

### 6.3 与各环节的关系

1. **加载文档**：提取结构化信息，为 Schema 生成做准备
2. **切块文档**：生成 Schema，包含文档的结构化元数据
3. **嵌入文档**：生成向量，Schema 从切块文档复制
4. **Collection**：存储向量和 Schema，支持检索和过滤

### 6.4 设计建议

- **按文档类型创建 Collection**（推荐）
- **预定义高频字段**，提高检索性能
- **动态字段**用于低频或不可预知的字段
- **维护 Collection 与文档类型的映射关系**

