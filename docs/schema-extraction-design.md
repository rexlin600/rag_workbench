# Schema 自动抽取设计方案

## 文档信息
- **版本**: v1.0
- **创建日期**: 2025-12-29
- **作者**: RAG Workbench Team
- **状态**: 设计阶段

---

## 1. 问题定义

### 1.1 核心挑战

在 RAG 工作流中，不同类型的文档经过**加载 → 切块 → 嵌入**后，需要存储到向量数据库。然而，不同文档类型有不同的特点：

| 文档类型 | 特点 | Schema 来源 | 示例 |
|---------|------|------------|------|
| **结构化** | 有明确的字段定义 | 文档自带 | CSV, Excel, JSON, 数据库表 |
| **半结构化** | 有一定结构但不规范 | 部分可推断 | Markdown, HTML, XML |
| **非结构化** | 无固定结构 | 需人工定义 | PDF, Word, TXT |

**难点**：
1. 如何从不同类型文档中**自动抽取** Schema？
2. 如何**统一**不同来源的 Schema 表示？
3. 如何将文档 Schema **映射**到向量数据库 Schema？
4. 如何处理 Schema **演化**和**兼容性**？

### 1.2 设计目标

✅ **自动化**：尽可能自动识别和抽取文档 Schema
✅ **统一表示**：提供统一的 Schema 描述格式
✅ **灵活映射**：支持文档 Schema 到向量 Schema 的灵活映射
✅ **可扩展**：易于添加新文档类型的 Schema 抽取逻辑
✅ **用户友好**：提供 UI 预览和手动调整能力

---

## 2. Schema 抽取策略

### 2.1 策略分类

根据文档类型，采用不同的抽取策略：

```
文档类型
  │
  ├─ 结构化文档 ──> 直接抽取策略（Direct Extraction）
  │   ├─ CSV/TSV
  │   ├─ Excel (xlsx/xls)
  │   ├─ JSON/JSONL
  │   ├─ XML
  │   └─ Parquet/Arrow
  │
  ├─ 半结构化文档 ──> 规则抽取策略（Rule-based Extraction）
  │   ├─ Markdown
  │   ├─ HTML
  │   ├─ reStructuredText
  │   └─ LaTeX
  │
  └─ 非结构化文档 ──> 元数据抽取策略（Metadata Extraction）
      ├─ PDF
      ├─ Word (docx/doc)
      ├─ PowerPoint (pptx/ppt)
      └─ 纯文本 (txt)
```

### 2.2 抽取时机和传递流程

Schema 抽取发生在文档加载后，并在整个 Pipeline 中传递：

```
┌─────────────┐
│ 文档上传     │
└──────┬──────┘
       │
       ▼
┌──────────────────────────────────────────┐
│ 阶段1: 文档加载 (Loader)                  │  ← ⭐ Schema 抽取
│ - 读取文档                                │
│ - 解析结构                                │
│ - 抽取 Schema（自动）                     │
│ - 保存到 document_schema 表               │
│ Output: Document + DocumentSchema        │
└──────┬───────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│ 阶段2: 用户确认/调整（可选）              │  ← Schema 定制
│ - 预览 Schema                             │
│ - 调整字段类型、索引等                    │
│ - 更新 document_schema 表                 │
└──────┬───────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│ 阶段3: 文档切块 (Chunker)                 │  ← ⭐ Schema 附加到 Chunk
│ - 切分文档                                │
│ - 将 Schema 信息附加到每个 chunk.metadata │
│ - 生成 JSONL 文件（包含 schema）          │
│ Output: chunks.jsonl (每行包含schema)     │
└──────┬───────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│ 阶段4: 向量嵌入 (Embedder)                │  ← ⭐ Schema 传递
│ - 读取 chunks.jsonl                       │
│ - 生成向量嵌入                            │
│ - 保留 Schema 信息                        │
│ - 生成 embedded_chunks.jsonl（包含schema）│
│ Output: embedded_chunks.jsonl            │
└──────┬───────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│ 阶段5: 向量存储                           │  ← ⭐ Schema 应用
│ - 读取 embedded_chunks.jsonl              │
│ - 根据 Schema 的 field_mapping 转换数据   │
│ - 存储到向量数据库                        │
│ Output: Vector Database                  │
└──────────────────────────────────────────┘
```

**关键机制**：
- **抽取点**：在文档加载阶段完成 Schema 抽取，存入数据库
- **附加点**：在切块阶段将 Schema 附加到每个 chunk 的 metadata
- **持久化**：通过 JSONL 格式在各阶段间传递 Schema
- **应用点**：在向量存储阶段根据 Schema 进行字段映射和数据转换

---

## 3. 统一 Schema 表示

### 3.1 DocumentSchema 数据模型

定义统一的文档 Schema 表示格式：

```python
# api/src/models/document_schema.py

from sqlmodel import SQLModel, Field, Column, JSON
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

class DocumentType(str, Enum):
    """文档类型枚举"""
    STRUCTURED = "structured"         # CSV, Excel, JSON
    SEMI_STRUCTURED = "semi_structured"  # Markdown, HTML
    UNSTRUCTURED = "unstructured"     # PDF, Word, TXT

class FieldType(str, Enum):
    """字段类型枚举"""
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    JSON = "json"
    ARRAY = "array"
    VECTOR = "vector"

class FieldDefinition(SQLModel):
    """字段定义"""
    name: str = Field(description="字段名称")
    type: FieldType = Field(description="字段类型")
    description: Optional[str] = Field(default=None, description="字段描述")

    # 约束
    required: bool = Field(default=False, description="是否必填")
    unique: bool = Field(default=False, description="是否唯一")
    indexed: bool = Field(default=False, description="是否建索引")

    # 类型特定属性
    max_length: Optional[int] = Field(default=None, description="字符串最大长度")
    min_value: Optional[float] = Field(default=None, description="数值最小值")
    max_value: Optional[float] = Field(default=None, description="数值最大值")
    enum_values: Optional[List[str]] = Field(default=None, description="枚举值列表")
    dimension: Optional[int] = Field(default=None, description="向量维度")

    # 元信息
    sample_values: Optional[List[Any]] = Field(default=None, description="示例数据")
    nullable_ratio: Optional[float] = Field(default=None, description="空值比例")

    # 来源信息
    source_field: Optional[str] = Field(default=None, description="来源字段名")
    extraction_method: Optional[str] = Field(default=None, description="抽取方法")

class DocumentSchemaBase(SQLModel):
    """文档Schema基础模型"""
    doc_id: str = Field(max_length=255, description="文档ID", index=True)
    doc_name: str = Field(max_length=512, description="文档名称")
    doc_type: DocumentType = Field(description="文档类型")
    file_type: str = Field(max_length=50, description="文件类型（csv, xlsx等）")

    # Schema定义
    fields: List[FieldDefinition] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
        description="字段定义列表"
    )

    # 统计信息
    total_rows: Optional[int] = Field(default=None, description="总行数（结构化文档）")
    total_columns: Optional[int] = Field(default=None, description="总列数（结构化文档）")

    # 抽取信息
    extraction_strategy: str = Field(max_length=100, description="抽取策略")
    extraction_confidence: float = Field(default=0.0, description="抽取置信度 0-1")
    extraction_metadata: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="抽取元数据"
    )

    # 状态
    is_validated: bool = Field(default=False, description="是否已验证")
    validation_errors: Optional[List[str]] = Field(
        default=None,
        sa_column=Column(JSON),
        description="验证错误列表"
    )

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class DocumentSchema(DocumentSchemaBase, table=True):
    """文档Schema表模型"""
    __tablename__ = "document_schema"

    id: Optional[int] = Field(default=None, primary_key=True, index=True)

    # 唯一约束：每个文档只有一个Schema
    __table_args__ = (
        UniqueConstraint("doc_id", name="uk_doc_id"),
    )

class DocumentSchemaCreate(DocumentSchemaBase):
    """创建文档Schema请求"""
    pass

class DocumentSchemaUpdate(SQLModel):
    """更新文档Schema请求"""
    fields: Optional[List[FieldDefinition]] = None
    is_validated: Optional[bool] = None
    validation_errors: Optional[List[str]] = None
```

### 3.2 Schema 示例

#### CSV 文档的 Schema

```json
{
  "doc_id": "sales_data_2024.csv",
  "doc_name": "2024年销售数据",
  "doc_type": "structured",
  "file_type": "csv",
  "fields": [
    {
      "name": "order_id",
      "type": "string",
      "description": "订单ID",
      "required": true,
      "unique": true,
      "indexed": true,
      "sample_values": ["ORD001", "ORD002", "ORD003"],
      "source_field": "订单号",
      "extraction_method": "csv_column"
    },
    {
      "name": "product_name",
      "type": "string",
      "description": "产品名称",
      "max_length": 255,
      "sample_values": ["iPhone 15", "MacBook Pro", "AirPods"],
      "source_field": "产品名称",
      "extraction_method": "csv_column"
    },
    {
      "name": "amount",
      "type": "float",
      "description": "金额",
      "min_value": 0,
      "sample_values": [999.99, 1299.50, 199.00],
      "source_field": "金额",
      "extraction_method": "csv_column"
    },
    {
      "name": "order_date",
      "type": "date",
      "description": "下单日期",
      "sample_values": ["2024-01-15", "2024-01-16", "2024-01-17"],
      "source_field": "下单日期",
      "extraction_method": "csv_column"
    }
  ],
  "total_rows": 1500,
  "total_columns": 4,
  "extraction_strategy": "csv_direct_extraction",
  "extraction_confidence": 0.95
}
```

#### PDF 文档的 Schema

```json
{
  "doc_id": "contract_2024.pdf",
  "doc_name": "2024年合同文档",
  "doc_type": "unstructured",
  "file_type": "pdf",
  "fields": [
    {
      "name": "page_number",
      "type": "integer",
      "description": "页码",
      "indexed": true,
      "extraction_method": "pdf_metadata"
    },
    {
      "name": "section_title",
      "type": "string",
      "description": "章节标题",
      "extraction_method": "pdf_heading_detection"
    },
    {
      "name": "content",
      "type": "string",
      "description": "页面内容",
      "extraction_method": "pdf_text_extraction"
    },
    {
      "name": "has_table",
      "type": "boolean",
      "description": "是否包含表格",
      "extraction_method": "pdf_table_detection"
    },
    {
      "name": "has_image",
      "type": "boolean",
      "description": "是否包含图片",
      "extraction_method": "pdf_image_detection"
    }
  ],
  "total_rows": 50,
  "extraction_strategy": "pdf_metadata_extraction",
  "extraction_confidence": 0.70
}
```

---

## 4. Schema 在 JSONL 中的存储格式

### 4.1 切块阶段的 JSONL 格式

在切块阶段生成的 `chunks.jsonl` 文件中，每行都是一个完整的 chunk 对象，**包含 schema 信息**：

```jsonl
{"chunk_id": "doc1_chunk_0", "doc_id": "sales_2024.csv", "chunk_index": 0, "page_content": "订单号,产品名称,金额,下单日期\nORD001,iPhone 15,999.99,2024-01-15", "metadata": {"doc_id": "sales_2024.csv", "doc_name": "2024年销售数据", "chunk_index": 0, "total_chunks": 10, "schema": {"doc_type": "structured", "file_type": "csv", "fields": [{"name": "order_id", "type": "string", "source_field": "订单号"}, {"name": "product_name", "type": "string", "source_field": "产品名称"}, {"name": "amount", "type": "float", "source_field": "金额"}, {"name": "order_date", "type": "date", "source_field": "下单日期"}]}}}
{"chunk_id": "doc1_chunk_1", "doc_id": "sales_2024.csv", "chunk_index": 1, "page_content": "ORD002,MacBook Pro,1299.50,2024-01-16\nORD003,AirPods,199.00,2024-01-17", "metadata": {"doc_id": "sales_2024.csv", "doc_name": "2024年销售数据", "chunk_index": 1, "total_chunks": 10, "schema": {"doc_type": "structured", "file_type": "csv", "fields": [{"name": "order_id", "type": "string", "source_field": "订单号"}, {"name": "product_name", "type": "string", "source_field": "产品名称"}, {"name": "amount", "type": "float", "source_field": "金额"}, {"name": "order_date", "type": "date", "source_field": "下单日期"}]}}}
```

**格式化展示（单个 chunk）**：

```json
{
  "chunk_id": "doc1_chunk_0",
  "doc_id": "sales_2024.csv",
  "chunk_index": 0,
  "page_content": "订单号,产品名称,金额,下单日期\nORD001,iPhone 15,999.99,2024-01-15",
  "metadata": {
    "doc_id": "sales_2024.csv",
    "doc_name": "2024年销售数据",
    "chunk_index": 0,
    "total_chunks": 10,
    "schema": {
      "doc_type": "structured",
      "file_type": "csv",
      "fields": [
        {
          "name": "order_id",
          "type": "string",
          "source_field": "订单号",
          "indexed": true
        },
        {
          "name": "product_name",
          "type": "string",
          "source_field": "产品名称"
        },
        {
          "name": "amount",
          "type": "float",
          "source_field": "金额"
        },
        {
          "name": "order_date",
          "type": "date",
          "source_field": "下单日期",
          "indexed": true
        }
      ]
    }
  }
}
```

### 4.2 嵌入阶段的 JSONL 格式

在嵌入阶段生成的 `embedded_chunks.jsonl` 文件中，**保留 schema 信息**并添加 embedding 向量：

```jsonl
{"chunk_id": "doc1_chunk_0", "doc_id": "sales_2024.csv", "chunk_index": 0, "page_content": "订单号,产品名称,金额,下单日期\nORD001,iPhone 15,999.99,2024-01-15", "embedding": [0.123, -0.456, 0.789, ...], "metadata": {"doc_id": "sales_2024.csv", "doc_name": "2024年销售数据", "chunk_index": 0, "total_chunks": 10, "schema": {"doc_type": "structured", "file_type": "csv", "fields": [{"name": "order_id", "type": "string", "source_field": "订单号"}, {"name": "product_name", "type": "string", "source_field": "产品名称"}, {"name": "amount", "type": "float", "source_field": "金额"}, {"name": "order_date", "type": "date", "source_field": "下单日期"}]}}}
```

**格式化展示（单个 embedded chunk）**：

```json
{
  "chunk_id": "doc1_chunk_0",
  "doc_id": "sales_2024.csv",
  "chunk_index": 0,
  "page_content": "订单号,产品名称,金额,下单日期\nORD001,iPhone 15,999.99,2024-01-15",
  "embedding": [0.123, -0.456, 0.789, /* ... 768维向量 ... */],
  "metadata": {
    "doc_id": "sales_2024.csv",
    "doc_name": "2024年销售数据",
    "chunk_index": 0,
    "total_chunks": 10,
    "schema": {
      "doc_type": "structured",
      "file_type": "csv",
      "fields": [
        {
          "name": "order_id",
          "type": "string",
          "source_field": "订单号",
          "indexed": true
        },
        {
          "name": "product_name",
          "type": "string",
          "source_field": "产品名称"
        },
        {
          "name": "amount",
          "type": "float",
          "source_field": "金额"
        },
        {
          "name": "order_date",
          "type": "date",
          "source_field": "下单日期",
          "indexed": true
        }
      ]
    }
  }
}
```

### 4.3 不同文档类型的 Schema 示例

#### 4.3.1 CSV 文档的 Chunk Schema

```json
{
  "metadata": {
    "schema": {
      "doc_type": "structured",
      "file_type": "csv",
      "fields": [
        {"name": "order_id", "type": "string", "source_field": "订单号", "indexed": true, "unique": true},
        {"name": "product_name", "type": "string", "source_field": "产品名称"},
        {"name": "amount", "type": "float", "source_field": "金额", "min_value": 0},
        {"name": "order_date", "type": "date", "source_field": "下单日期", "indexed": true}
      ]
    }
  }
}
```

#### 4.3.2 JSON 文档的 Chunk Schema

```json
{
  "metadata": {
    "schema": {
      "doc_type": "structured",
      "file_type": "json",
      "fields": [
        {"name": "user_id", "type": "string", "source_field": "user.id", "indexed": true},
        {"name": "user_name", "type": "string", "source_field": "user.name"},
        {"name": "email", "type": "string", "source_field": "user.email"},
        {"name": "created_at", "type": "datetime", "source_field": "user.created_at", "indexed": true},
        {"name": "tags", "type": "array", "source_field": "user.tags"}
      ]
    }
  }
}
```

#### 4.3.3 PDF 文档的 Chunk Schema

```json
{
  "metadata": {
    "schema": {
      "doc_type": "unstructured",
      "file_type": "pdf",
      "fields": [
        {"name": "page_number", "type": "integer", "source_field": "page", "indexed": true},
        {"name": "section_title", "type": "string", "source_field": "section"},
        {"name": "has_table", "type": "boolean", "source_field": "has_table"},
        {"name": "has_image", "type": "boolean", "source_field": "has_image"}
      ]
    }
  }
}
```

#### 4.3.4 Markdown 文档的 Chunk Schema

```json
{
  "metadata": {
    "schema": {
      "doc_type": "semi_structured",
      "file_type": "markdown",
      "fields": [
        {"name": "heading_level", "type": "integer", "source_field": "heading.level", "indexed": true},
        {"name": "heading_text", "type": "string", "source_field": "heading.text", "indexed": true},
        {"name": "content_type", "type": "string", "source_field": "content_type", "enum_values": ["text", "code", "table", "list"]},
        {"name": "code_language", "type": "string", "source_field": "code_language"}
      ]
    }
  }
}
```

### 4.4 Schema 在 Pipeline 中的传递机制

```python
# 切块阶段：将 Schema 附加到 chunk metadata
class ChunkStrategy:
    def chunk(self, documents: List[Document], schema: DocumentSchema) -> List[Chunk]:
        chunks = []
        for doc in documents:
            # ... 切分逻辑 ...

            for i, chunk_text in enumerate(chunk_texts):
                chunk = Chunk(
                    chunk_id=f"{doc.doc_id}_chunk_{i}",
                    doc_id=doc.doc_id,
                    chunk_index=i,
                    page_content=chunk_text,
                    metadata={
                        "doc_id": doc.doc_id,
                        "doc_name": doc.doc_name,
                        "chunk_index": i,
                        "total_chunks": len(chunk_texts),
                        # ⭐ 附加 Schema 信息
                        "schema": {
                            "doc_type": schema.doc_type,
                            "file_type": schema.file_type,
                            "fields": [
                                {
                                    "name": f.name,
                                    "type": f.type,
                                    "source_field": f.source_field,
                                    "indexed": f.indexed,
                                    # ... 其他字段属性
                                }
                                for f in schema.fields
                            ]
                        }
                    }
                )
                chunks.append(chunk)

        # 保存为 JSONL
        self._save_to_jsonl(chunks, "chunks.jsonl")
        return chunks

# 嵌入阶段：读取 Schema 并传递
class EmbeddingStrategy:
    def embed_chunks(self, chunks_jsonl_path: str) -> List[EmbeddedChunk]:
        embedded_chunks = []

        with open(chunks_jsonl_path, 'r') as f:
            for line in f:
                chunk_data = json.loads(line)

                # 生成向量
                embedding = self.model.encode(chunk_data["page_content"])

                # ⭐ 保留 Schema 信息
                embedded_chunk = {
                    **chunk_data,  # 包含所有原始字段（包括metadata.schema）
                    "embedding": embedding.tolist()
                }
                embedded_chunks.append(embedded_chunk)

        # 保存为 JSONL（包含 schema）
        self._save_to_jsonl(embedded_chunks, "embedded_chunks.jsonl")
        return embedded_chunks

# 向量存储阶段：使用 Schema 进行字段映射
class VectorStore:
    def insert_from_jsonl(self, embedded_chunks_jsonl_path: str):
        with open(embedded_chunks_jsonl_path, 'r') as f:
            for line in f:
                chunk_data = json.loads(line)

                # ⭐ 从 metadata.schema 读取字段定义
                schema = chunk_data["metadata"]["schema"]

                # 根据 schema.fields 进行字段映射
                mapped_data = self._map_fields(chunk_data, schema)

                # 插入向量数据库
                self.collection.insert([mapped_data])

    def _map_fields(self, chunk_data: dict, schema: dict) -> dict:
        """根据 schema 定义映射字段"""
        mapped = {
            "id": chunk_data["chunk_id"],
            "vector": chunk_data["embedding"],
            "content": chunk_data["page_content"],
        }

        # 根据 schema.fields 动态映射字段
        for field in schema["fields"]:
            source_field = field["source_field"]
            field_name = field["name"]
            field_type = field["type"]

            # 从 metadata 中提取源字段值
            value = self._extract_value(chunk_data["metadata"], source_field)

            # 类型转换
            converted_value = self._convert_type(value, field_type)

            mapped[field_name] = converted_value

        # 保留完整 metadata
        mapped["metadata"] = chunk_data["metadata"]

        return mapped
```

### 4.5 优势总结

✅ **无缝传递**：Schema 信息随 chunk 在各阶段自动传递，无需额外查询
✅ **自包含**：每个 JSONL 文件都包含完整的 Schema 信息，便于调试和追溯
✅ **灵活映射**：向量存储阶段可以直接读取 Schema 进行字段映射
✅ **版本控制**：JSONL 文件可以作为数据快照，保留完整的 Schema 信息
✅ **并行处理**：每个 chunk 都包含 Schema，支持分布式并行处理

---

## 5. 结构化文档 Schema 抽取

### 5.1 CSV/TSV 抽取器

```python
# api/src/services/function/schema_extraction/extractors/csv_extractor.py

import csv
import pandas as pd
from typing import List, Dict, Any, Optional
from .base_extractor import BaseSchemaExtractor
from ...models.document_schema import FieldDefinition, FieldType

class CSVSchemaExtractor(BaseSchemaExtractor):
    """CSV Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        从CSV文件中抽取Schema

        Args:
            file_path: CSV文件路径
            **kwargs:
                - sample_rows: 采样行数（默认100）
                - encoding: 文件编码（默认自动检测）
                - delimiter: 分隔符（默认','）

        Returns:
            Schema字典
        """
        sample_rows = kwargs.get("sample_rows", 100)
        encoding = kwargs.get("encoding", None)
        delimiter = kwargs.get("delimiter", ",")

        # 1. 读取CSV文件（采样）
        df = pd.read_csv(
            file_path,
            encoding=encoding,
            delimiter=delimiter,
            nrows=sample_rows
        )

        # 2. 抽取字段定义
        fields = []
        for column in df.columns:
            field_def = self._analyze_column(df, column)
            fields.append(field_def)

        # 3. 统计信息
        total_rows = self._count_total_rows(file_path, delimiter)

        return {
            "fields": fields,
            "total_rows": total_rows,
            "total_columns": len(df.columns),
            "extraction_strategy": "csv_direct_extraction",
            "extraction_confidence": 0.95,
            "extraction_metadata": {
                "encoding": encoding or "auto-detected",
                "delimiter": delimiter,
                "sample_size": len(df)
            }
        }

    def _analyze_column(self, df: pd.DataFrame, column: str) -> FieldDefinition:
        """分析单个列的类型和特征"""
        series = df[column]

        # 1. 推断数据类型
        field_type = self._infer_type(series)

        # 2. 统计信息
        null_count = series.isnull().sum()
        total_count = len(series)
        nullable_ratio = null_count / total_count if total_count > 0 else 0

        # 3. 示例值（去重后取前5个）
        sample_values = series.dropna().unique()[:5].tolist()

        # 4. 类型特定属性
        type_specific = self._extract_type_specific_attrs(series, field_type)

        return FieldDefinition(
            name=self._normalize_field_name(column),
            type=field_type,
            description=f"从列 '{column}' 抽取",
            required=(nullable_ratio < 0.1),  # 空值比例<10%则认为必填
            unique=self._is_unique(series),
            indexed=self._should_index(series, field_type),
            sample_values=sample_values,
            nullable_ratio=nullable_ratio,
            source_field=column,
            extraction_method="csv_column",
            **type_specific
        )

    def _infer_type(self, series: pd.Series) -> FieldType:
        """推断字段类型"""
        # 1. 尝试pandas的dtype
        dtype = series.dtype

        # 整数类型
        if pd.api.types.is_integer_dtype(dtype):
            return FieldType.INTEGER

        # 浮点类型
        if pd.api.types.is_float_dtype(dtype):
            return FieldType.FLOAT

        # 布尔类型
        if pd.api.types.is_bool_dtype(dtype):
            return FieldType.BOOLEAN

        # 日期时间类型
        if pd.api.types.is_datetime64_any_dtype(dtype):
            return FieldType.DATETIME

        # 2. 尝试内容推断（针对object类型）
        if dtype == 'object':
            # 尝试转换为日期
            try:
                pd.to_datetime(series.dropna(), errors='raise')
                return FieldType.DATE
            except:
                pass

            # 尝试转换为数值
            try:
                numeric = pd.to_numeric(series.dropna(), errors='raise')
                if (numeric % 1 == 0).all():
                    return FieldType.INTEGER
                else:
                    return FieldType.FLOAT
            except:
                pass

            # 检查是否为JSON格式
            if self._is_json_column(series):
                return FieldType.JSON

        # 默认为字符串
        return FieldType.STRING

    def _extract_type_specific_attrs(
        self, series: pd.Series, field_type: FieldType
    ) -> Dict[str, Any]:
        """提取类型特定属性"""
        attrs = {}

        if field_type == FieldType.STRING:
            # 字符串最大长度
            max_len = series.dropna().astype(str).str.len().max()
            attrs["max_length"] = int(max_len) if pd.notna(max_len) else 255

        elif field_type in (FieldType.INTEGER, FieldType.FLOAT):
            # 数值范围
            min_val = series.min()
            max_val = series.max()
            if pd.notna(min_val):
                attrs["min_value"] = float(min_val)
            if pd.notna(max_val):
                attrs["max_value"] = float(max_val)

        # 检查是否为枚举类型（唯一值数量<10）
        unique_count = series.nunique()
        if unique_count < 10 and field_type == FieldType.STRING:
            attrs["enum_values"] = series.dropna().unique().tolist()

        return attrs

    def _is_unique(self, series: pd.Series) -> bool:
        """判断列是否唯一"""
        non_null_count = series.count()
        unique_count = series.nunique()
        return non_null_count == unique_count and non_null_count > 0

    def _should_index(self, series: pd.Series, field_type: FieldType) -> bool:
        """判断是否应该建索引"""
        # 唯一列建索引
        if self._is_unique(series):
            return True

        # ID、日期类型建索引
        column_name = series.name.lower()
        if any(keyword in column_name for keyword in ['id', 'date', 'time', 'key']):
            return True

        # 低基数（<100个唯一值）的字符串建索引
        if field_type == FieldType.STRING:
            unique_count = series.nunique()
            if unique_count < 100:
                return True

        return False

    def _is_json_column(self, series: pd.Series) -> bool:
        """判断列是否为JSON格式"""
        import json
        sample = series.dropna().head(10)

        if len(sample) == 0:
            return False

        json_count = 0
        for value in sample:
            try:
                json.loads(str(value))
                json_count += 1
            except:
                pass

        return json_count / len(sample) > 0.8

    def _normalize_field_name(self, name: str) -> str:
        """规范化字段名（转为snake_case）"""
        import re
        # 移除特殊字符
        name = re.sub(r'[^\w\s-]', '', name)
        # 转为小写并替换空格为下划线
        name = re.sub(r'[-\s]+', '_', name.lower())
        return name

    def _count_total_rows(self, file_path: str, delimiter: str) -> int:
        """快速统计总行数（不加载全部数据）"""
        with open(file_path, 'r') as f:
            return sum(1 for _ in f) - 1  # 减去表头
```

### 4.2 Excel 抽取器

```python
# api/src/services/function/schema_extraction/extractors/excel_extractor.py

import openpyxl
import pandas as pd
from typing import List, Dict, Any
from .csv_extractor import CSVSchemaExtractor

class ExcelSchemaExtractor(CSVSchemaExtractor):
    """Excel Schema 抽取器（复用CSV逻辑）"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        从Excel文件中抽取Schema

        Args:
            file_path: Excel文件路径
            **kwargs:
                - sheet_name: 工作表名称（默认第一个）
                - sample_rows: 采样行数（默认100）

        Returns:
            Schema字典
        """
        sheet_name = kwargs.get("sheet_name", 0)  # 默认第一个sheet
        sample_rows = kwargs.get("sample_rows", 100)

        # 1. 读取Excel
        df = pd.read_excel(file_path, sheet_name=sheet_name, nrows=sample_rows)

        # 2. 抽取字段定义（复用CSV逻辑）
        fields = []
        for column in df.columns:
            field_def = self._analyze_column(df, column)
            fields.append(field_def)

        # 3. 获取所有sheet名称
        workbook = openpyxl.load_workbook(file_path, read_only=True)
        sheet_names = workbook.sheetnames

        # 4. 统计信息
        total_rows = len(pd.read_excel(file_path, sheet_name=sheet_name))

        return {
            "fields": fields,
            "total_rows": total_rows,
            "total_columns": len(df.columns),
            "extraction_strategy": "excel_direct_extraction",
            "extraction_confidence": 0.95,
            "extraction_metadata": {
                "sheet_name": sheet_name,
                "total_sheets": len(sheet_names),
                "sheet_names": sheet_names,
                "sample_size": len(df)
            }
        }
```

### 4.3 JSON 抽取器

```python
# api/src/services/function/schema_extraction/extractors/json_extractor.py

import json
from typing import List, Dict, Any, Set
from collections import Counter
from .base_extractor import BaseSchemaExtractor
from ...models.document_schema import FieldDefinition, FieldType

class JSONSchemaExtractor(BaseSchemaExtractor):
    """JSON Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        从JSON文件中抽取Schema

        Args:
            file_path: JSON文件路径
            **kwargs:
                - sample_size: 采样数量（JSONL格式）
                - max_depth: 最大嵌套深度（默认5）

        Returns:
            Schema字典
        """
        max_depth = kwargs.get("max_depth", 5)
        sample_size = kwargs.get("sample_size", 100)

        # 1. 读取JSON文件
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 2. 判断是JSON还是JSONL
        is_jsonl = self._is_jsonl_format(content)

        if is_jsonl:
            # JSONL格式（每行一个JSON对象）
            data_list = self._parse_jsonl(file_path, sample_size)
            total_rows = self._count_jsonl_lines(file_path)
        else:
            # 标准JSON格式
            data = json.loads(content)
            if isinstance(data, list):
                data_list = data[:sample_size]
                total_rows = len(data)
            else:
                data_list = [data]
                total_rows = 1

        # 3. 分析JSON结构
        fields = self._analyze_json_structure(data_list, max_depth)

        return {
            "fields": fields,
            "total_rows": total_rows,
            "total_columns": len(fields),
            "extraction_strategy": "json_structure_analysis",
            "extraction_confidence": 0.90,
            "extraction_metadata": {
                "format": "jsonl" if is_jsonl else "json",
                "sample_size": len(data_list),
                "max_depth": max_depth
            }
        }

    def _analyze_json_structure(
        self, data_list: List[Dict], max_depth: int
    ) -> List[FieldDefinition]:
        """分析JSON结构并提取字段"""
        # 1. 收集所有字段路径和类型
        field_stats = {}

        for obj in data_list:
            self._traverse_object(obj, "", field_stats, 0, max_depth)

        # 2. 生成字段定义
        fields = []
        total_samples = len(data_list)

        for field_path, stats in field_stats.items():
            field_def = self._create_field_from_stats(
                field_path, stats, total_samples
            )
            fields.append(field_def)

        return fields

    def _traverse_object(
        self,
        obj: Any,
        prefix: str,
        field_stats: Dict,
        depth: int,
        max_depth: int
    ):
        """递归遍历JSON对象"""
        if depth > max_depth:
            return

        if isinstance(obj, dict):
            for key, value in obj.items():
                field_path = f"{prefix}.{key}" if prefix else key

                # 记录字段类型
                if field_path not in field_stats:
                    field_stats[field_path] = {
                        "types": Counter(),
                        "samples": [],
                        "null_count": 0
                    }

                if value is None:
                    field_stats[field_path]["null_count"] += 1
                else:
                    value_type = self._get_json_type(value)
                    field_stats[field_path]["types"][value_type] += 1

                    # 保存示例值（最多5个）
                    if len(field_stats[field_path]["samples"]) < 5:
                        field_stats[field_path]["samples"].append(value)

                # 递归处理嵌套对象
                if isinstance(value, (dict, list)):
                    self._traverse_object(value, field_path, field_stats, depth + 1, max_depth)

        elif isinstance(obj, list) and len(obj) > 0:
            # 分析数组元素
            sample = obj[0]
            if isinstance(sample, (dict, list)):
                self._traverse_object(sample, prefix, field_stats, depth, max_depth)

    def _get_json_type(self, value: Any) -> str:
        """获取JSON值的类型"""
        if isinstance(value, bool):
            return "boolean"
        elif isinstance(value, int):
            return "integer"
        elif isinstance(value, float):
            return "float"
        elif isinstance(value, str):
            return "string"
        elif isinstance(value, dict):
            return "object"
        elif isinstance(value, list):
            return "array"
        else:
            return "unknown"

    def _create_field_from_stats(
        self, field_path: str, stats: Dict, total_samples: int
    ) -> FieldDefinition:
        """从统计信息创建字段定义"""
        # 1. 确定主类型（出现次数最多的类型）
        type_counter = stats["types"]
        if not type_counter:
            primary_type = FieldType.STRING
        else:
            primary_type_str = type_counter.most_common(1)[0][0]
            primary_type = self._map_json_type_to_field_type(primary_type_str)

        # 2. 计算空值比例
        null_count = stats["null_count"]
        nullable_ratio = null_count / total_samples

        # 3. 字段名（去掉路径前缀）
        field_name = field_path.split(".")[-1]

        return FieldDefinition(
            name=self._normalize_field_name(field_name),
            type=primary_type,
            description=f"从路径 '{field_path}' 抽取",
            required=(nullable_ratio < 0.1),
            sample_values=stats["samples"][:5],
            nullable_ratio=nullable_ratio,
            source_field=field_path,
            extraction_method="json_structure_analysis"
        )

    def _map_json_type_to_field_type(self, json_type: str) -> FieldType:
        """映射JSON类型到字段类型"""
        mapping = {
            "string": FieldType.STRING,
            "integer": FieldType.INTEGER,
            "float": FieldType.FLOAT,
            "boolean": FieldType.BOOLEAN,
            "object": FieldType.JSON,
            "array": FieldType.ARRAY,
        }
        return mapping.get(json_type, FieldType.STRING)

    def _is_jsonl_format(self, content: str) -> bool:
        """判断是否为JSONL格式"""
        lines = content.strip().split('\n')
        if len(lines) <= 1:
            return False

        # 检查前3行是否都是有效JSON
        for line in lines[:3]:
            try:
                json.loads(line)
            except:
                return False
        return True

    def _parse_jsonl(self, file_path: str, sample_size: int) -> List[Dict]:
        """解析JSONL文件"""
        data_list = []
        with open(file_path, 'r', encoding='utf-8') as f:
            for i, line in enumerate(f):
                if i >= sample_size:
                    break
                try:
                    data_list.append(json.loads(line))
                except:
                    continue
        return data_list

    def _count_jsonl_lines(self, file_path: str) -> int:
        """统计JSONL行数"""
        with open(file_path, 'r') as f:
            return sum(1 for _ in f)
```

---

## 5. 非结构化文档 Schema 抽取

### 5.1 PDF 抽取器

```python
# api/src/services/function/schema_extraction/extractors/pdf_extractor.py

from typing import List, Dict, Any
from .base_extractor import BaseSchemaExtractor
from ...models.document_schema import FieldDefinition, FieldType

class PDFSchemaExtractor(BaseSchemaExtractor):
    """PDF Schema 抽取器（基于元数据）"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        从PDF文件中抽取Schema（元数据模式）

        Returns:
            包含通用元数据字段的Schema
        """
        import fitz  # PyMuPDF

        # 1. 打开PDF
        doc = fitz.open(file_path)

        # 2. 定义通用字段
        fields = [
            FieldDefinition(
                name="page_number",
                type=FieldType.INTEGER,
                description="页码",
                required=True,
                indexed=True,
                min_value=1,
                max_value=len(doc),
                extraction_method="pdf_metadata"
            ),
            FieldDefinition(
                name="page_content",
                type=FieldType.STRING,
                description="页面文本内容",
                required=True,
                extraction_method="pdf_text_extraction"
            ),
            FieldDefinition(
                name="section_title",
                type=FieldType.STRING,
                description="章节标题（如果检测到）",
                required=False,
                extraction_method="pdf_heading_detection"
            ),
            FieldDefinition(
                name="has_table",
                type=FieldType.BOOLEAN,
                description="页面是否包含表格",
                required=False,
                extraction_method="pdf_table_detection"
            ),
            FieldDefinition(
                name="has_image",
                type=FieldType.BOOLEAN,
                description="页面是否包含图片",
                required=False,
                extraction_method="pdf_image_detection"
            ),
            FieldDefinition(
                name="word_count",
                type=FieldType.INTEGER,
                description="页面字数",
                required=False,
                extraction_method="pdf_text_analysis"
            )
        ]

        # 3. 尝试检测表格并提取表格Schema
        table_fields = self._detect_table_schema(doc)
        if table_fields:
            fields.extend(table_fields)

        # 4. 提取PDF元信息
        metadata = doc.metadata

        doc.close()

        return {
            "fields": fields,
            "total_rows": len(doc),  # 页数
            "total_columns": len(fields),
            "extraction_strategy": "pdf_metadata_extraction",
            "extraction_confidence": 0.70,
            "extraction_metadata": {
                "title": metadata.get("title", ""),
                "author": metadata.get("author", ""),
                "subject": metadata.get("subject", ""),
                "total_pages": len(doc),
                "has_tables": len(table_fields) > 0
            }
        }

    def _detect_table_schema(self, doc) -> List[FieldDefinition]:
        """检测PDF中的表格并提取Schema"""
        # 简化实现：仅检测第一个表格
        # 实际可以使用 pdfplumber, tabula 等库

        try:
            import pdfplumber

            with pdfplumber.open(doc.name) as pdf:
                for page in pdf.pages[:5]:  # 检查前5页
                    tables = page.extract_tables()
                    if tables:
                        # 提取第一个表格的表头
                        table = tables[0]
                        headers = table[0]

                        table_fields = []
                        for header in headers:
                            if header:  # 跳过空表头
                                table_fields.append(FieldDefinition(
                                    name=f"table_{self._normalize_field_name(header)}",
                                    type=FieldType.STRING,
                                    description=f"表格列: {header}",
                                    source_field=header,
                                    extraction_method="pdf_table_extraction"
                                ))

                        return table_fields
        except:
            pass

        return []
```

### 5.2 Markdown 抽取器

```python
# api/src/services/function/schema_extraction/extractors/markdown_extractor.py

import re
from typing import List, Dict, Any
from .base_extractor import BaseSchemaExtractor
from ...models.document_schema import FieldDefinition, FieldType

class MarkdownSchemaExtractor(BaseSchemaExtractor):
    """Markdown Schema 抽取器"""

    def extract(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """从Markdown文件中抽取Schema"""

        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 1. 基础字段
        fields = [
            FieldDefinition(
                name="heading_level",
                type=FieldType.INTEGER,
                description="标题层级（1-6）",
                min_value=1,
                max_value=6,
                indexed=True,
                extraction_method="markdown_heading_parsing"
            ),
            FieldDefinition(
                name="heading_text",
                type=FieldType.STRING,
                description="标题文本",
                indexed=True,
                extraction_method="markdown_heading_parsing"
            ),
            FieldDefinition(
                name="content",
                type=FieldType.STRING,
                description="段落内容",
                required=True,
                extraction_method="markdown_text_extraction"
            ),
            FieldDefinition(
                name="content_type",
                type=FieldType.STRING,
                description="内容类型（text/code/table/list）",
                enum_values=["text", "code", "table", "list", "quote"],
                extraction_method="markdown_content_classification"
            ),
            FieldDefinition(
                name="code_language",
                type=FieldType.STRING,
                description="代码块语言（如果是代码）",
                required=False,
                extraction_method="markdown_code_fence_parsing"
            )
        ]

        # 2. 检测是否包含YAML Front Matter
        if self._has_yaml_frontmatter(content):
            yaml_fields = self._extract_yaml_schema(content)
            fields.extend(yaml_fields)

        # 3. 统计信息
        total_blocks = self._count_content_blocks(content)

        return {
            "fields": fields,
            "total_rows": total_blocks,
            "total_columns": len(fields),
            "extraction_strategy": "markdown_structure_analysis",
            "extraction_confidence": 0.85,
            "extraction_metadata": {
                "has_yaml_frontmatter": self._has_yaml_frontmatter(content),
                "total_headings": len(re.findall(r'^#{1,6}\s', content, re.MULTILINE)),
                "total_code_blocks": len(re.findall(r'```', content)) // 2
            }
        }

    def _has_yaml_frontmatter(self, content: str) -> bool:
        """检测是否有YAML Front Matter"""
        return content.strip().startswith('---\n')

    def _extract_yaml_schema(self, content: str) -> List[FieldDefinition]:
        """从YAML Front Matter中提取字段"""
        import yaml

        match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
        if not match:
            return []

        try:
            yaml_data = yaml.safe_load(match.group(1))
            fields = []

            for key, value in yaml_data.items():
                field_type = self._infer_type_from_value(value)
                fields.append(FieldDefinition(
                    name=f"frontmatter_{key}",
                    type=field_type,
                    description=f"Front Matter 字段: {key}",
                    source_field=key,
                    sample_values=[value],
                    extraction_method="markdown_yaml_frontmatter"
                ))

            return fields
        except:
            return []

    def _count_content_blocks(self, content: str) -> int:
        """统计内容块数量（段落+代码块+表格等）"""
        blocks = re.split(r'\n\n+', content)
        return len([b for b in blocks if b.strip()])
```

---

## 6. Schema 抽取服务

### 6.1 服务层设计

```python
# api/src/services/function/schema_extraction/schema_extraction_service.py

from typing import Dict, Any, Optional
from sqlmodel import Session
from ...models.document_schema import DocumentSchema, DocumentSchemaCreate, DocumentType
from .extractors.factory import SchemaExtractorFactory

class SchemaExtractionService:
    """Schema 抽取服务"""

    def __init__(self, session: Session):
        self.session = session

    async def extract_and_save_schema(
        self,
        doc_id: str,
        doc_name: str,
        file_path: str,
        file_type: str,
        **extraction_kwargs
    ) -> DocumentSchema:
        """
        抽取并保存文档Schema

        Args:
            doc_id: 文档ID
            doc_name: 文档名称
            file_path: 文件路径
            file_type: 文件类型（csv, xlsx, json, pdf等）
            **extraction_kwargs: 抽取参数

        Returns:
            DocumentSchema对象
        """
        # 1. 选择合适的抽取器
        extractor = SchemaExtractorFactory.create(file_type)

        # 2. 抽取Schema
        schema_data = extractor.extract(file_path, **extraction_kwargs)

        # 3. 判断文档类型
        doc_type = self._determine_doc_type(file_type)

        # 4. 创建Schema记录
        schema_create = DocumentSchemaCreate(
            doc_id=doc_id,
            doc_name=doc_name,
            doc_type=doc_type,
            file_type=file_type,
            **schema_data
        )

        schema = DocumentSchema.from_orm(schema_create)
        self.session.add(schema)
        await self.session.commit()
        await self.session.refresh(schema)

        return schema

    async def get_schema_by_doc_id(self, doc_id: str) -> Optional[DocumentSchema]:
        """根据文档ID获取Schema"""
        statement = select(DocumentSchema).where(DocumentSchema.doc_id == doc_id)
        result = await self.session.exec(statement)
        return result.first()

    async def update_schema(
        self, doc_id: str, fields: List[FieldDefinition]
    ) -> DocumentSchema:
        """更新Schema（用户手动调整后）"""
        schema = await self.get_schema_by_doc_id(doc_id)
        if not schema:
            raise ValueError(f"Schema for doc_id {doc_id} not found")

        schema.fields = fields
        schema.is_validated = True
        schema.updated_at = datetime.utcnow()

        self.session.add(schema)
        await self.session.commit()
        await self.session.refresh(schema)

        return schema

    def _determine_doc_type(self, file_type: str) -> DocumentType:
        """根据文件类型判断文档类型"""
        structured_types = ["csv", "tsv", "xlsx", "xls", "json", "jsonl", "parquet"]
        semi_structured_types = ["md", "markdown", "html", "xml", "rst"]

        if file_type.lower() in structured_types:
            return DocumentType.STRUCTURED
        elif file_type.lower() in semi_structured_types:
            return DocumentType.SEMI_STRUCTURED
        else:
            return DocumentType.UNSTRUCTURED
```

### 6.2 抽取器工厂

```python
# api/src/services/function/schema_extraction/extractors/factory.py

from typing import Dict, Type
from .base_extractor import BaseSchemaExtractor
from .csv_extractor import CSVSchemaExtractor
from .excel_extractor import ExcelSchemaExtractor
from .json_extractor import JSONSchemaExtractor
from .pdf_extractor import PDFSchemaExtractor
from .markdown_extractor import MarkdownSchemaExtractor

class SchemaExtractorFactory:
    """Schema 抽取器工厂"""

    _extractor_registry: Dict[str, Type[BaseSchemaExtractor]] = {}

    @classmethod
    def register(cls, file_type: str, extractor_class: Type[BaseSchemaExtractor]):
        """注册抽取器"""
        cls._extractor_registry[file_type.lower()] = extractor_class

    @classmethod
    def create(cls, file_type: str) -> BaseSchemaExtractor:
        """创建抽取器实例"""
        if not cls._extractor_registry:
            cls._init_registry()

        file_type_lower = file_type.lower()

        if file_type_lower not in cls._extractor_registry:
            # 默认使用通用抽取器
            return cls._extractor_registry.get("default")()

        extractor_class = cls._extractor_registry[file_type_lower]
        return extractor_class()

    @classmethod
    def _init_registry(cls):
        """初始化抽取器注册表"""
        # CSV/TSV
        cls.register("csv", CSVSchemaExtractor)
        cls.register("tsv", CSVSchemaExtractor)

        # Excel
        cls.register("xlsx", ExcelSchemaExtractor)
        cls.register("xls", ExcelSchemaExtractor)

        # JSON
        cls.register("json", JSONSchemaExtractor)
        cls.register("jsonl", JSONSchemaExtractor)

        # PDF
        cls.register("pdf", PDFSchemaExtractor)

        # Markdown
        cls.register("md", MarkdownSchemaExtractor)
        cls.register("markdown", MarkdownSchemaExtractor)

        # 默认抽取器（用于未知类型）
        cls.register("default", PDFSchemaExtractor)
```

---

## 7. Schema 到向量数据库的映射

### 7.1 映射策略

```python
# api/src/services/function/schema_extraction/schema_mapper.py

from typing import Dict, Any, List
from ...models.document_schema import DocumentSchema, FieldDefinition, FieldType
from ...models.vector_collection import VectorCollection

class SchemaMapper:
    """Schema 映射器：文档Schema -> 向量数据库Schema"""

    def generate_vector_schema(
        self,
        doc_schema: DocumentSchema,
        vector_dimension: int = 768,
        include_all_fields: bool = False
    ) -> Dict[str, Any]:
        """
        基于文档Schema生成向量数据库Schema

        Args:
            doc_schema: 文档Schema
            vector_dimension: 向量维度
            include_all_fields: 是否包含所有字段（False则只包含关键字段）

        Returns:
            向量数据库Schema配置
        """
        # 1. 固定字段（所有文档都有）
        schema_fields = [
            {
                "name": "id",
                "type": "string",
                "primary_key": True,
                "auto_id": False,
                "max_length": 128,
                "description": "唯一ID（doc_id + chunk_index）"
            },
            {
                "name": "vector",
                "type": "float_vector",
                "dimension": vector_dimension,
                "description": "文档向量嵌入"
            },
            {
                "name": "content",
                "type": "string",
                "max_length": 65535,
                "description": "文本内容"
            }
        ]

        # 2. 从文档Schema中选择字段
        if include_all_fields:
            # 包含所有字段
            mapped_fields = self._map_all_fields(doc_schema.fields)
        else:
            # 仅包含关键字段（唯一、索引、必填）
            mapped_fields = self._map_key_fields(doc_schema.fields)

        schema_fields.extend(mapped_fields)

        # 3. 添加元数据字段
        schema_fields.append({
            "name": "metadata",
            "type": "json",
            "description": "原始元数据（JSON格式）"
        })

        # 4. 生成字段映射规则
        field_mapping = self._generate_field_mapping(doc_schema.fields)

        # 5. 生成索引配置
        index_config = {
            "metric_type": "L2",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 1024}
        }

        return {
            "schema_fields": schema_fields,
            "index_config": index_config,
            "field_mapping": field_mapping
        }

    def _map_all_fields(self, fields: List[FieldDefinition]) -> List[Dict[str, Any]]:
        """映射所有字段"""
        mapped = []
        for field in fields:
            vector_field = self._convert_field_to_vector_schema(field)
            if vector_field:
                mapped.append(vector_field)
        return mapped

    def _map_key_fields(self, fields: List[FieldDefinition]) -> List[Dict[str, Any]]:
        """仅映射关键字段"""
        mapped = []
        for field in fields:
            # 选择标准：唯一、索引、必填、或名称包含关键词
            is_key_field = (
                field.unique or
                field.indexed or
                field.required or
                any(kw in field.name.lower() for kw in ['id', 'key', 'date', 'time', 'type'])
            )

            if is_key_field:
                vector_field = self._convert_field_to_vector_schema(field)
                if vector_field:
                    mapped.append(vector_field)

        return mapped

    def _convert_field_to_vector_schema(
        self, field: FieldDefinition
    ) -> Optional[Dict[str, Any]]:
        """将文档字段转换为向量数据库字段"""
        # 类型映射
        type_mapping = {
            FieldType.STRING: "string",
            FieldType.INTEGER: "int64",
            FieldType.FLOAT: "double",
            FieldType.BOOLEAN: "bool",
            FieldType.DATE: "int64",      # 转为时间戳
            FieldType.DATETIME: "int64",  # 转为时间戳
            FieldType.JSON: "json",
            FieldType.ARRAY: "array",
        }

        vector_type = type_mapping.get(field.type)
        if not vector_type:
            return None

        vector_field = {
            "name": field.name,
            "type": vector_type,
            "description": field.description or f"从 {field.source_field} 映射",
            "indexed": field.indexed
        }

        # 添加类型特定属性
        if vector_type == "string" and field.max_length:
            vector_field["max_length"] = min(field.max_length, 65535)

        return vector_field

    def _generate_field_mapping(
        self, fields: List[FieldDefinition]
    ) -> Dict[str, Any]:
        """生成字段映射规则"""
        mappings = {
            # 固定映射
            "id": {
                "source": "chunk_id",
                "transformer": "lambda x: x or str(uuid.uuid4())"
            },
            "vector": {
                "source": "embedding",
                "required": True
            },
            "content": {
                "source": "page_content"
            },
            "metadata": {
                "source": "metadata"
            }
        }

        # 动态添加文档字段映射
        for field in fields:
            if field.source_field:
                mapping_rule = {
                    "source": f"metadata.{field.source_field}",
                    "default": self._get_default_value(field)
                }

                # 添加类型转换器
                if field.type in (FieldType.INTEGER, FieldType.FLOAT):
                    mapping_rule["transformer"] = field.type.value
                elif field.type in (FieldType.DATE, FieldType.DATETIME):
                    mapping_rule["transformer"] = "timestamp"

                mappings[field.name] = mapping_rule

        return {"mappings": mappings}

    def _get_default_value(self, field: FieldDefinition) -> Any:
        """获取字段默认值"""
        type_defaults = {
            FieldType.STRING: "",
            FieldType.INTEGER: 0,
            FieldType.FLOAT: 0.0,
            FieldType.BOOLEAN: False,
            FieldType.DATE: 0,
            FieldType.DATETIME: 0,
            FieldType.JSON: {},
            FieldType.ARRAY: [],
        }
        return type_defaults.get(field.type)
```

---

## 8. API 路由设计

```python
# api/src/api/function/schema_extraction_api.py

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlmodel import Session
from typing import Optional
from ...core.database import get_session
from ...services.function.schema_extraction.schema_extraction_service import SchemaExtractionService
from ...services.function.schema_extraction.schema_mapper import SchemaMapper
from ...schemas.schema_extraction_schema import (
    SchemaExtractionRequest,
    SchemaExtractionResponse,
    SchemaUpdateRequest,
    VectorSchemaGenerationRequest
)

router = APIRouter(prefix="/schema-extraction", tags=["Schema Extraction"])

@router.post("/extract", response_model=SchemaExtractionResponse)
async def extract_schema(
    file: UploadFile = File(...),
    doc_id: Optional[str] = None,
    sample_rows: int = 100,
    session: Session = Depends(get_session)
):
    """
    从上传的文档中抽取Schema

    Args:
        file: 上传的文件
        doc_id: 文档ID（可选，默认使用文件名）
        sample_rows: 采样行数（仅结构化文档）
    """
    try:
        # 1. 保存临时文件
        import tempfile
        import os

        suffix = os.path.splitext(file.filename)[1]
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_file_path = tmp_file.name

        # 2. 抽取Schema
        file_type = suffix.lstrip('.')
        doc_id = doc_id or file.filename

        service = SchemaExtractionService(session)
        schema = await service.extract_and_save_schema(
            doc_id=doc_id,
            doc_name=file.filename,
            file_path=tmp_file_path,
            file_type=file_type,
            sample_rows=sample_rows
        )

        # 3. 清理临时文件
        os.unlink(tmp_file_path)

        return {"success": True, "data": schema}

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/schema/{doc_id}")
async def get_schema(
    doc_id: str,
    session: Session = Depends(get_session)
):
    """获取文档Schema"""
    service = SchemaExtractionService(session)
    schema = await service.get_schema_by_doc_id(doc_id)

    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")

    return {"success": True, "data": schema}

@router.put("/schema/{doc_id}")
async def update_schema(
    doc_id: str,
    request: SchemaUpdateRequest,
    session: Session = Depends(get_session)
):
    """更新Schema（用户手动调整）"""
    service = SchemaExtractionService(session)
    schema = await service.update_schema(doc_id, request.fields)

    return {"success": True, "data": schema}

@router.post("/generate-vector-schema")
async def generate_vector_schema(
    request: VectorSchemaGenerationRequest,
    session: Session = Depends(get_session)
):
    """
    基于文档Schema生成向量数据库Schema

    Args:
        doc_id: 文档ID
        vector_dimension: 向量维度
        include_all_fields: 是否包含所有字段
    """
    # 1. 获取文档Schema
    service = SchemaExtractionService(session)
    doc_schema = await service.get_schema_by_doc_id(request.doc_id)

    if not doc_schema:
        raise HTTPException(status_code=404, detail="Document schema not found")

    # 2. 生成向量Schema
    mapper = SchemaMapper()
    vector_schema = mapper.generate_vector_schema(
        doc_schema,
        request.vector_dimension,
        request.include_all_fields
    )

    return {
        "success": True,
        "data": {
            "doc_schema": doc_schema,
            "vector_schema": vector_schema
        }
    }
```

---

## 9. 前端 UI 设计

### 9.1 Schema 预览组件

```vue
<!-- web/src/components/SchemaPreview.vue -->

<template>
  <div class="schema-preview">
    <div class="header">
      <h3>文档 Schema 预览</h3>
      <div class="metadata">
        <span>文档类型: {{ schema.doc_type }}</span>
        <span>字段数量: {{ schema.fields.length }}</span>
        <span>置信度: {{ (schema.extraction_confidence * 100).toFixed(0) }}%</span>
      </div>
    </div>

    <div class="fields-table">
      <table>
        <thead>
          <tr>
            <th>字段名</th>
            <th>类型</th>
            <th>必填</th>
            <th>索引</th>
            <th>示例值</th>
            <th>来源</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="field in schema.fields" :key="field.name">
            <td>{{ field.name }}</td>
            <td>
              <select v-model="field.type" @change="onFieldChange">
                <option value="string">String</option>
                <option value="integer">Integer</option>
                <option value="float">Float</option>
                <option value="boolean">Boolean</option>
                <option value="date">Date</option>
                <option value="json">JSON</option>
              </select>
            </td>
            <td>
              <input type="checkbox" v-model="field.required" @change="onFieldChange" />
            </td>
            <td>
              <input type="checkbox" v-model="field.indexed" @change="onFieldChange" />
            </td>
            <td>
              <span class="sample-values">
                {{ field.sample_values?.slice(0, 2).join(', ') }}
              </span>
            </td>
            <td>{{ field.source_field }}</td>
            <td>
              <button @click="removeField(field)" class="btn-remove">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="actions">
      <button @click="addField" class="btn-add">添加字段</button>
      <button @click="saveSchema" class="btn-save">保存 Schema</button>
      <button @click="generateVectorSchema" class="btn-generate">
        生成向量 Schema
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{
  schema: DocumentSchema
}>()

const emit = defineEmits(['update', 'save', 'generate'])

const onFieldChange = () => {
  emit('update', props.schema)
}

const removeField = (field) => {
  const index = props.schema.fields.indexOf(field)
  if (index > -1) {
    props.schema.fields.splice(index, 1)
    emit('update', props.schema)
  }
}

const addField = () => {
  props.schema.fields.push({
    name: 'new_field',
    type: 'string',
    required: false,
    indexed: false
  })
  emit('update', props.schema)
}

const saveSchema = () => {
  emit('save', props.schema)
}

const generateVectorSchema = () => {
  emit('generate', props.schema)
}
</script>
```

---

## 10. 使用流程

### 10.1 完整工作流

```
用户上传文档
    │
    ▼
[自动抽取 Schema]
    │
    ├─ CSV/Excel: 直接从列定义抽取
    ├─ JSON: 分析JSON结构抽取
    └─ PDF: 从元数据和表格抽取
    │
    ▼
[Schema 预览和调整]
    │
    ├─ 查看抽取的字段
    ├─ 调整字段类型
    ├─ 标记索引字段
    └─ 添加/删除字段
    │
    ▼
[生成向量 Schema]
    │
    ├─ 选择向量维度
    ├─ 选择包含字段
    └─ 生成映射规则
    │
    ▼
[创建向量 Collection]
    │
    ▼
[文档处理流程]
    │
    ├─ 加载文档
    ├─ 切块（保留Schema信息在metadata中）
    ├─ 嵌入
    └─ 存储（应用字段映射）
```

### 10.2 代码示例

```python
# 完整使用示例

# 1. 上传文档并抽取Schema
schema_service = SchemaExtractionService(session)
doc_schema = await schema_service.extract_and_save_schema(
    doc_id="sales_2024.csv",
    doc_name="2024年销售数据",
    file_path="/path/to/sales_2024.csv",
    file_type="csv",
    sample_rows=100
)

# 2. 用户在UI中调整Schema（可选）
# ... 用户调整字段类型、索引等 ...

# 3. 生成向量Schema
schema_mapper = SchemaMapper()
vector_schema_config = schema_mapper.generate_vector_schema(
    doc_schema,
    vector_dimension=768,
    include_all_fields=False  # 仅包含关键字段
)

# 4. 创建向量Collection
collection_manager = CollectionManager(session)
collection = await collection_manager.create_collection({
    "provider": "milvus",
    "vector_db_name": "milvus",
    "collection_name": "sales_2024",
    **vector_schema_config
})

# 5. 处理文档并存储
# 5.1 加载
loader = LoaderFactory.create("csv_loader", {...})
documents = loader.load("/path/to/sales_2024.csv")

# 5.2 切块
chunker = ChunkStrategyFactory.create("simple", {...})
chunks = chunker.chunk(documents)

# 5.3 嵌入
embedder = EmbeddingStrategyFactory.create("huggingface", "bge-base-zh", {...})
embeddings = [embedder.embed(chunk.page_content, 768) for chunk in chunks]

# 5.4 存储（自动应用字段映射）
vector_store = VectorStoreFactory.create("milvus", "milvus", conn_params, collection_config)
vector_store.insert_vectors(
    embeddings,
    [chunk.metadata for chunk in chunks]  # metadata会根据field_mapping自动映射
)
```

---

## 11. 总结

本方案提供了完整的文档 Schema 自动抽取机制：

✅ **自动化**：根据文档类型自动选择合适的抽取策略
✅ **统一表示**：DocumentSchema 模型统一表示所有类型文档的 Schema
✅ **灵活映射**：SchemaMapper 自动生成文档 Schema 到向量 Schema 的映射
✅ **可扩展**：易于添加新文档类型的抽取器
✅ **用户友好**：提供 UI 预览和手动调整能力

### 核心优势

1. **解决了不同文档类型的 Schema 差异问题**
2. **自动化程度高，减少人工配置**
3. **与向量存储方案无缝集成**
4. **保留了用户自定义的灵活性**

---

**文档结束**
