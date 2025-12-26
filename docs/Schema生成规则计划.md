# Schema 生成规则计划

## 1. 概述

本文档定义了一套基于不同文件类型的 Schema 生成规则，用于在文档切块过程中自动提取和生成结构化元数据（schema）。Schema 字段将存储在切块文档的 `metadata.schema` 中，是一个 JSON 对象。

### 1.1 设计目标

- **自动化提取**：基于文件类型自动提取结构化信息作为 schema
- **灵活定制**：支持用户自定义 schema，手动指定 schema 字段
- **向后兼容**：不破坏现有数据结构，schema 字段为可选字段
- **可扩展性**：易于扩展新的文件类型和提取规则

### 1.2 Schema 数据结构

Schema 是一个 JSON 对象，键值对结构，例如：

```json
{
  "field1": "value1",
  "field2": "value2",
  "nested": {
    "key": "value"
  }
}
```

## 2. 各类文件类型的 Schema 生成规则

### 2.1 表格类型文件

#### 2.1.1 CSV 文件（csv）

**规则**：使用 CSV 文件的表头（第一行）作为 schema 的 key，对应的行数据作为 value。

**提取逻辑**：
- 从加载器加载的 Document metadata 中获取列信息
- 如果 Document.metadata 中包含列名信息（如 `row` 字典），提取所有列名
- 对于每个切块（对应一行数据），将列名作为 key，对应列的值作为 value

**示例**：

CSV 文件内容：
```csv
name,age,city
张三,25,北京
李四,30,上海
```

切块 schema 示例（第一行数据）：
```json
{
  "name": "张三",
  "age": "25",
  "city": "北京"
}
```

**注意事项**：
- 如果 CSV 文件没有表头，需要通过加载器参数 `csv_args.fieldnames` 指定列名
- 数值类型可能需要类型推断或保持字符串格式
- 空值可以表示为 `null` 或空字符串

#### 2.1.2 Excel 文件（excel）

**规则**：与 CSV 类似，使用工作表的第一行作为表头，提取列名和对应的单元格值。

**提取逻辑**：
- 从加载器加载的 Document metadata 中获取工作表名称和列信息
- 提取表头（第一行）作为 schema key
- 提取对应行的数据作为 schema value
- 可以包含工作表信息（sheet_name）

**示例**：

切块 schema 示例：
```json
{
  "sheet_name": "Sheet1",
  "name": "张三",
  "age": 25,
  "city": "北京"
}
```

**注意事项**：
- 需要处理多个工作表的情况
- Excel 的数据类型（数字、日期等）需要适当处理
- 合并单元格的情况需要特殊处理

### 2.2 结构化数据文件

#### 2.2.1 JSON 文件（json）

**规则**：提取 JSON 对象的键值对作为 schema。如果 JSON 是数组，对数组中的每个对象提取键值对。

**提取逻辑**：
- 解析 JSON 内容，获取顶层键值对
- 如果值是对象，可以选择扁平化或保持嵌套结构
- 如果值是数组，可以提取数组长度或第一个元素的结构

**示例**：

JSON 文件内容：
```json
{
  "id": 1,
  "name": "产品名称",
  "price": 99.99,
  "category": {
    "id": 10,
    "name": "电子产品"
  }
}
```

切块 schema 示例（扁平化模式）：
```json
{
  "id": 1,
  "name": "产品名称",
  "price": 99.99,
  "category_id": 10,
  "category_name": "电子产品"
}
```

切块 schema 示例（嵌套模式）：
```json
{
  "id": 1,
  "name": "产品名称",
  "price": 99.99,
  "category": {
    "id": 10,
    "name": "电子产品"
  }
}
```

**注意事项**：
- 提供扁平化和嵌套两种模式选项
- 处理大型嵌套结构的性能问题
- 处理数组类型的策略（提取长度、第一个元素、或忽略）

#### 2.2.2 JSONL 文件（jsonl）

**规则**：每一行是一个独立的 JSON 对象，提取每行的键值对作为对应切块的 schema。

**提取逻辑**：
- 解析每一行的 JSON 对象
- 提取键值对，与 JSON 文件处理方式相同
- 如果切块包含多行，可以合并或取第一行

**示例**：

JSONL 文件内容：
```jsonl
{"id": 1, "name": "用户1", "email": "user1@example.com"}
{"id": 2, "name": "用户2", "email": "user2@example.com"}
```

切块 schema 示例（第一行）：
```json
{
  "id": 1,
  "name": "用户1",
  "email": "user1@example.com"
}
```

### 2.3 配置文件类型

#### 2.3.1 YAML 文件（yaml）

**规则**：提取 YAML 文件的键值对作为 schema，支持嵌套结构。

**提取逻辑**：
- 解析 YAML 内容
- 提取顶层键值对
- 支持嵌套结构的提取（可选择扁平化或保持嵌套）

**示例**：

YAML 文件内容：
```yaml
app:
  name: MyApp
  version: 1.0.0
database:
  host: localhost
  port: 5432
```

切块 schema 示例（扁平化）：
```json
{
  "app_name": "MyApp",
  "app_version": "1.0.0",
  "database_host": "localhost",
  "database_port": 5432
}
```

#### 2.3.2 TOML 文件（toml）

**规则**：提取 TOML 文件的键值对作为 schema，支持表（table）和数组表（array of tables）。

**提取逻辑**：
- 解析 TOML 内容
- 提取顶层键值对和表结构
- 对于表结构，可以使用点号分隔的键名（如 `table.key`）进行扁平化

**示例**：

TOML 文件内容：
```toml
title = "示例配置"
[server]
host = "0.0.0.0"
port = 8080
```

切块 schema 示例：
```json
{
  "title": "示例配置",
  "server_host": "0.0.0.0",
  "server_port": 8080
}
```

#### 2.3.3 Properties 文件（properties）

**规则**：提取 properties 文件的键值对作为 schema，键名直接作为 schema 的 key。

**提取逻辑**：
- 解析 properties 文件（支持标准的 key=value 或 key: value 格式）
- 忽略注释行（以 # 或 ! 开头）
- 提取键值对

**示例**：

Properties 文件内容：
```properties
# 应用配置
app.name=MyApp
app.version=1.0.0
database.url=jdbc:mysql://localhost:3306/db
```

切块 schema 示例：
```json
{
  "app.name": "MyApp",
  "app.version": "1.0.0",
  "database.url": "jdbc:mysql://localhost:3306/db"
}
```

#### 2.3.4 环境变量文件（env）

**规则**：提取 .env 文件的键值对作为 schema，与 Properties 文件类似。

**提取逻辑**：
- 解析 .env 文件（支持 `KEY=VALUE` 格式）
- 忽略注释行（以 # 开头）和空行
- 处理引号和转义字符
- 提取键值对

**示例**：

Env 文件内容：
```env
# 数据库配置
DB_HOST=localhost
DB_PORT=5432
DB_NAME=myapp
API_KEY=secret_key_123
```

切块 schema 示例：
```json
{
  "DB_HOST": "localhost",
  "DB_PORT": "5432",
  "DB_NAME": "myapp",
  "API_KEY": "secret_key_123"
}
```

#### 2.3.5 XML 文件（xml）

**规则**：提取 XML 文件的元素标签和属性作为 schema。

**提取逻辑**：
- 解析 XML 内容
- 提取根元素和子元素的标签名、属性名值对
- 对于文本内容，可以使用 `_text` 键或标签名作为键
- 对于重复元素，可以提取第一个或使用数组

**示例**：

XML 文件内容：
```xml
<?xml version="1.0"?>
<product id="1" category="electronics">
  <name>笔记本电脑</name>
  <price currency="CNY">5999</price>
  <specs>
    <cpu>Intel i7</cpu>
    <memory>16GB</memory>
  </specs>
</product>
```

切块 schema 示例（扁平化）：
```json
{
  "product_id": "1",
  "product_category": "electronics",
  "name": "笔记本电脑",
  "price": "5999",
  "price_currency": "CNY",
  "specs_cpu": "Intel i7",
  "specs_memory": "16GB"
}
```

### 2.4 文档类型文件

#### 2.4.1 Markdown 文件（markdown）

**规则**：提取 Markdown 文档的结构化元素，如标题、代码块语言、列表等。

**提取逻辑**：
- 解析 Markdown 语法
- 提取文档中的标题层级（H1-H6）
- 提取代码块的语言类型
- 提取链接、图片等元素信息
- 可以提取 YAML Front Matter（如果存在）

**示例**：

Markdown 文件内容：
```markdown
---
title: 文档标题
author: 作者名
---

# 第一章

这是一段内容。

```python
def hello():
    print("Hello")
```
```

切块 schema 示例（包含 Front Matter 的部分）：
```json
{
  "front_matter_title": "文档标题",
  "front_matter_author": "作者名",
  "heading_level": 1,
  "heading_text": "第一章"
}
```

切块 schema 示例（代码块部分）：
```json
{
  "code_block_language": "python",
  "code_block_type": "fenced"
}
```

**注意事项**：
- 标题层级可以作为切块的上下文信息
- Front Matter 可以应用到所有切块或只应用到文档头部切块

#### 2.4.2 PDF 文件（pdf）

**规则**：提取 PDF 文档的元数据和结构化信息。

**提取逻辑**：
- 提取 PDF 元数据（标题、作者、创建日期等）
- 提取页面信息（页码、页数）
- 如果 PDF 有书签/目录，提取章节信息
- 提取表格、图片等元素（如果可识别）

**示例**：

切块 schema 示例：
```json
{
  "pdf_title": "文档标题",
  "pdf_author": "作者名",
  "page_number": 1,
  "total_pages": 10,
  "chapter": "第一章 概述"
}
```

**注意事项**：
- PDF 解析可能无法提取完整的结构化信息
- 元数据可能不完整或为空
- 页面信息对于定位内容很重要

#### 2.4.3 Word 文档（docx）

**规则**：提取 Word 文档的元数据和结构信息。

**提取逻辑**：
- 提取文档属性（标题、作者、创建日期等）
- 提取段落样式（标题、正文、列表等）
- 提取表格信息（如果切块包含表格）
- 提取图片、链接等信息

**示例**：

切块 schema 示例：
```json
{
  "docx_title": "文档标题",
  "paragraph_style": "Heading 1",
  "heading_level": 1,
  "has_table": false,
  "has_image": false
}
```

#### 2.4.4 PowerPoint 文档（pptx）

**规则**：提取 PowerPoint 文档的幻灯片信息和结构。

**提取逻辑**：
- 提取幻灯片编号
- 提取幻灯片标题
- 提取幻灯片布局类型
- 提取备注信息（如果存在）

**示例**：

切块 schema 示例：
```json
{
  "slide_number": 1,
  "slide_title": "第一张幻灯片",
  "slide_layout": "Title Slide",
  "has_notes": false
}
```

#### 2.4.5 RTF 文件（rtf）

**规则**：提取 RTF 文件的基本结构信息。

**提取逻辑**：
- RTF 解析相对复杂，可以提取基本信息
- 提取段落样式（如果可识别）
- 提取字体、格式信息（如果相关）

**示例**：

切块 schema 示例：
```json
{
  "format": "rtf",
  "paragraph_count": 1
}
```

#### 2.4.6 纯文本文件（txt）

**规则**：对于纯文本文件，默认不生成 schema，或使用自定义 schema。

**提取逻辑**：
- 默认返回空 schema `{}`
- 如果用户提供了自定义 schema 规则，则应用自定义规则
- 可以提取行号、段落号等位置信息

**示例**：

切块 schema 示例（使用位置信息）：
```json
{
  "line_range": "1-10",
  "paragraph_index": 0
}
```

### 2.5 日志文件（log）

**规则**：提取日志条目的结构化字段，如时间戳、日志级别、模块名等。

**提取逻辑**：
- 使用正则表达式匹配常见的日志格式
- 提取时间戳、日志级别（INFO、ERROR、WARN 等）
- 提取模块名、线程ID等（如果存在）
- 支持多种日志格式（如 Log4j、Python logging 等）

**示例**：

日志文件内容：
```
2024-01-15 10:30:45 [INFO] [user_service] User login successful, user_id=12345
2024-01-15 10:30:46 [ERROR] [payment_service] Payment failed, order_id=67890
```

切块 schema 示例（第一行）：
```json
{
  "timestamp": "2024-01-15 10:30:45",
  "log_level": "INFO",
  "module": "user_service",
  "message_type": "User login",
  "user_id": "12345"
}
```

**注意事项**：
- 需要配置日志格式模式或使用多种常见格式
- 对于非标准格式，可能需要自定义正则表达式
- 提取的字段可能因日志格式而异

## 3. 自定义 Schema 支持方案

### 3.1 自定义 Schema 配置方式

除了自动提取 schema 外，系统需要支持用户手动指定 schema。提供以下几种方式：

#### 3.1.1 通过切块参数配置

在切块策略参数中增加 `custom_schema` 字段，允许用户为特定切块指定 schema。

**参数格式**：
```json
{
  "chunk_strategy_params": {
    "custom_schema": {
      "field1": "value1",
      "field2": "value2"
    }
  }
}
```

**应用规则**：
- 如果提供了 `custom_schema`，则所有切块都应用该 schema
- 可以覆盖自动提取的 schema 字段，或与自动提取的字段合并

#### 3.1.2 通过 Schema 映射配置

为特定的文档类型配置 Schema 映射规则，支持更细粒度的控制。

**配置格式**（可在配置文件中定义）：
```json
{
  "schema_mappings": {
    "csv": {
      "enabled": true,
      "flatten": true,
      "include_row_number": true,
      "custom_fields": {
        "source_type": "csv_file",
        "processed_at": "{{timestamp}}"
      }
    },
    "json": {
      "enabled": true,
      "mode": "nested",
      "max_depth": 3,
      "array_strategy": "first_element"
    }
  }
}
```

#### 3.1.3 通过 Schema 生成器函数

允许用户提供自定义的 schema 生成函数（Python 函数），用于特殊场景。

**接口定义**：
```python
def custom_schema_generator(
    chunk_content: str,
    chunk_metadata: dict,
    document_metadata: dict,
    file_type: str
) -> dict:
    """
    自定义 schema 生成函数
    
    Args:
        chunk_content: 切块内容
        chunk_metadata: 切块元数据
        document_metadata: 文档元数据
        file_type: 文件类型
    
    Returns:
        dict: schema 字典
    """
    # 自定义逻辑
    return {"custom_field": "custom_value"}
```

### 3.2 Schema 合并策略

当同时存在自动提取的 schema 和自定义 schema 时，需要定义合并策略：

1. **覆盖模式（Override）**：自定义 schema 完全覆盖自动提取的 schema
2. **合并模式（Merge）**：自定义 schema 与自动提取的 schema 合并，自定义字段优先
3. **追加模式（Append）**：自定义字段追加到自动提取的 schema 中，不覆盖已有字段

**默认策略**：合并模式（Merge）

### 3.3 Schema 验证

对生成的 schema 进行验证，确保：

- Schema 是有效的 JSON 对象
- 键名符合命名规范（建议使用字母、数字、下划线）
- 值的类型合理（字符串、数字、布尔值、对象、数组等）
- Schema 大小限制（避免过大的 schema 影响性能）

## 4. 实施方案

### 4.1 架构设计

#### 4.1.1 Schema 生成器接口

定义一个统一的 Schema 生成器接口：

```python
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional

class SchemaGenerator(ABC):
    """Schema 生成器基类"""
    
    @abstractmethod
    def generate_schema(
        self,
        chunk_content: str,
        chunk_metadata: dict,
        document_metadata: dict,
        loader_metadata: Optional[dict] = None,
        custom_schema: Optional[dict] = None
    ) -> Dict[str, Any]:
        """
        生成 schema
        
        Args:
            chunk_content: 切块内容
            chunk_metadata: 切块元数据
            document_metadata: 文档元数据（包含 doc_category 等）
            loader_metadata: 加载器返回的额外元数据（如 CSV 的列信息）
            custom_schema: 用户自定义的 schema
        
        Returns:
            dict: schema 字典
        """
        pass
```

#### 4.1.2 各文件类型的 Schema 生成器实现

为每种文件类型实现对应的 SchemaGenerator：

- `CSVSchemaGenerator`
- `ExcelSchemaGenerator`
- `JSONSchemaGenerator`
- `JSONLSchemaGenerator`
- `YAMLSchemaGenerator`
- `TOMLSchemaGenerator`
- `PropertiesSchemaGenerator`
- `EnvSchemaGenerator`
- `XMLSchemaGenerator`
- `MarkdownSchemaGenerator`
- `PDFSchemaGenerator`
- `DOCXSchemaGenerator`
- `PPTXSchemaGenerator`
- `RTFSchemaGenerator`
- `TextSchemaGenerator`
- `LogSchemaGenerator`

#### 4.1.3 Schema 生成器工厂

使用工厂模式根据文件类型创建对应的生成器：

```python
class SchemaGeneratorFactory:
    """Schema 生成器工厂"""
    
    _generators = {
        "csv": CSVSchemaGenerator,
        "excel": ExcelSchemaGenerator,
        "json": JSONSchemaGenerator,
        # ... 其他类型
    }
    
    @classmethod
    def create_generator(cls, file_type: str) -> SchemaGenerator:
        """根据文件类型创建生成器"""
        generator_class = cls._generators.get(file_type)
        if generator_class:
            return generator_class()
        else:
            return DefaultSchemaGenerator()  # 返回默认生成器（返回空 schema）
```

#### 4.1.4 集成到切块服务

在 `chunk_document_service.py` 中集成 schema 生成逻辑：

```python
from src.services.function.schema_generators.factory import SchemaGeneratorFactory

# 在 chunk_document 方法中
# 1. 获取文件类型
file_type = document_metadata.get("doc_category")

# 2. 创建 schema 生成器
schema_generator = SchemaGeneratorFactory.create_generator(file_type)

# 3. 获取加载文档的 metadata（包含 loader 返回的额外信息）
loaded_doc_metadata = self._get_loaded_document_metadata(doc_id, db)

# 4. 对每个切块生成 schema
for idx, chunk in enumerate(chunks, start=1):
    content = chunk.content if hasattr(chunk, 'content') else str(chunk)
    
    # 生成 schema
    schema = schema_generator.generate_schema(
        chunk_content=content,
        chunk_metadata={"chunk_index": idx},
        document_metadata=document_metadata,
        loader_metadata=loaded_doc_metadata.get("loader_metadata"),
        custom_schema=chunk_strategy_params.get("custom_schema")
    )
    
    # 使用生成的 schema
    chunk_metadata = ChunkingDocumentMetadata(
        # ... 其他字段
        schema=schema,
    )
```

### 4.2 数据流转

#### 4.2.1 加载阶段

在文档加载阶段，Loader 可以将结构化信息存储在 Document.metadata 中，供后续 Schema 生成使用。

**示例（CSV Loader）**：
```python
# 在 CSVLoader._load_impl 中
for langchain_doc in langchain_docs:
    documents.append(
        Document(
            content=langchain_doc.page_content,
            metadata={
                **langchain_doc.metadata,
                "source": file_path,
                "type": "csv",
                "file_type": "csv",
                "csv_columns": list(langchain_doc.metadata.keys()),  # 保存列名
                "csv_row_data": langchain_doc.metadata,  # 保存行数据（如果可用）
            },
        )
    )
```

#### 4.2.2 切块阶段

在切块阶段，Schema 生成器从加载文档的 metadata 中获取结构化信息，结合切块内容生成 schema。

**数据来源**：
1. 加载文档的 metadata（包含 loader 提取的结构信息）
2. 切块内容（用于解析和提取）
3. 文档元数据（文件类型、文件名等）
4. 用户自定义的 schema

### 4.3 配置管理

#### 4.3.1 Schema 生成配置

可以在配置文件中定义每种文件类型的默认 schema 生成配置：

```yaml
# config/schema_config.yaml
schema_generation:
  enabled: true  # 是否启用 schema 生成
  default_mode: "auto"  # auto | custom | disabled
  
  file_type_configs:
    csv:
      enabled: true
      extract_columns: true
      include_row_number: false
      flatten_nested: false
    
    json:
      enabled: true
      mode: "nested"  # nested | flattened
      max_depth: 5
      array_strategy: "first_element"  # first_element | length | ignore
    
    markdown:
      enabled: true
      extract_front_matter: true
      extract_headings: true
      extract_code_blocks: true
```

#### 4.3.2 自定义 Schema 配置

支持在数据库或配置文件中定义自定义 schema 模板：

```json
{
  "schema_templates": {
    "product_catalog": {
      "file_types": ["csv", "excel"],
      "schema": {
        "catalog_type": "product",
        "source": "{{doc_name}}",
        "processed_date": "{{timestamp}}"
      }
    }
  }
}
```

### 4.4 性能优化

#### 4.4.1 缓存机制

- 对于相同文件类型的 schema 生成器，可以复用实例
- 对于解析结果（如 JSON、YAML），可以缓存解析结果

#### 4.4.2 延迟加载

- Schema 生成器按需加载，避免一次性加载所有生成器
- 对于复杂的解析（如 PDF、XML），可以考虑异步处理

#### 4.4.3 Schema 大小限制

- 限制 schema 的最大深度和键数量
- 对于过大的 schema，可以截断或摘要化

## 5. 实施步骤

### 5.1 第一阶段：基础框架（1-2周）

1. 定义 SchemaGenerator 接口和基类
2. 实现 SchemaGeneratorFactory
3. 集成到 chunk_document_service
4. 实现 DefaultSchemaGenerator（返回空 schema）

### 5.2 第二阶段：表格类型支持（1周）

1. 实现 CSVSchemaGenerator
2. 实现 ExcelSchemaGenerator
3. 测试和优化

### 5.3 第三阶段：结构化数据支持（1周）

1. 实现 JSONSchemaGenerator
2. 实现 JSONLSchemaGenerator
3. 实现 XMLSchemaGenerator
4. 测试和优化

### 5.4 第四阶段：配置文件支持（1周）

1. 实现 YAMLSchemaGenerator
2. 实现 TOMLSchemaGenerator
3. 实现 PropertiesSchemaGenerator
4. 实现 EnvSchemaGenerator
5. 测试和优化

### 5.5 第五阶段：文档类型支持（2周）

1. 实现 MarkdownSchemaGenerator
2. 实现 PDFSchemaGenerator（基础版本）
3. 实现 DOCXSchemaGenerator
4. 实现 PPTXSchemaGenerator
5. 实现 RTFSchemaGenerator
6. 测试和优化

### 5.6 第六阶段：日志和文本支持（1周）

1. 实现 LogSchemaGenerator
2. 实现 TextSchemaGenerator
3. 测试和优化

### 5.7 第七阶段：自定义 Schema 支持（1周）

1. 实现自定义 schema 配置功能
2. 实现 schema 合并策略
3. 实现 schema 验证
4. 测试和优化

### 5.8 第八阶段：优化和完善（1-2周）

1. 性能优化
2. 错误处理完善
3. 日志记录
4. 文档更新
5. 全面测试

## 6. 其他方案和建议

### 6.1 基于 LLM 的 Schema 提取

对于复杂的文档类型（如 PDF、DOCX），可以考虑使用 LLM 来提取结构化信息：

**优势**：
- 能够理解文档语义，提取更准确的信息
- 适应性强，可以处理各种文档格式和结构

**劣势**：
- 需要调用 LLM API，成本较高
- 处理速度较慢
- 需要额外的配置和 API 密钥

**实施建议**：
- 作为可选的高级功能
- 仅对特定文件类型或复杂场景使用
- 提供配置开关，允许用户选择是否启用

### 6.2 Schema 模板系统

提供预定义的 Schema 模板，用户可以快速应用：

**模板示例**：
```json
{
  "templates": {
    "ecommerce_product": {
      "description": "电商产品信息模板",
      "schema": {
        "product_id": null,
        "product_name": null,
        "price": null,
        "category": null,
        "brand": null
      }
    },
    "user_profile": {
      "description": "用户画像模板",
      "schema": {
        "user_id": null,
        "username": null,
        "email": null,
        "age": null,
        "location": null
      }
    }
  }
}
```

### 6.3 Schema 版本管理

如果 schema 格式发生变化，需要支持版本管理：

- Schema 中包含版本号字段
- 支持 schema 迁移和转换
- 向后兼容旧版本的 schema

### 6.4 Schema 查询和过滤

基于 schema 字段进行查询和过滤：

- 在检索切块时，可以根据 schema 字段进行过滤
- 例如：查询 `schema.category == "电子产品"` 的所有切块
- 可以构建基于 schema 的索引，提高查询效率

### 6.5 Schema 可视化

在前端界面中展示和编辑 schema：

- 在切块详情页面显示 schema 字段
- 允许用户手动编辑 schema
- 提供 schema 统计和可视化（如字段分布图）

### 6.6 Schema 校验和修复

提供 schema 校验和自动修复功能：

- 校验 schema 是否符合预期格式
- 自动修复常见的 schema 问题（如类型不匹配、缺失字段等）
- 提供 schema 质量评分

## 7. 注意事项

### 7.1 数据隐私和安全

- Schema 可能包含敏感信息，需要确保数据安全
- 对于包含敏感字段的 schema，考虑数据脱敏

### 7.2 性能考虑

- Schema 生成不应显著影响切块性能
- 对于大文件，考虑流式处理或批量处理
- 设置合理的超时和资源限制

### 7.3 错误处理

- Schema 生成失败不应导致整个切块流程失败
- 提供降级策略（如返回空 schema）
- 记录详细的错误日志，便于排查问题

### 7.4 向后兼容

- 现有没有 schema 的切块文档应继续正常工作
- Schema 字段为可选字段，不应破坏现有功能
- 提供迁移工具，为现有文档补充 schema

## 8. 总结

本计划定义了一套完整的 Schema 生成规则和实施方案，涵盖了所有支持的文件类型。通过自动提取和自定义配置相结合的方式，可以灵活地为切块文档生成结构化元数据，提高文档的可检索性和可分析性。

实施过程建议分阶段进行，先实现基础框架和常用文件类型，再逐步扩展到所有文件类型。同时考虑性能、安全性和用户体验，确保系统的稳定性和可维护性。

