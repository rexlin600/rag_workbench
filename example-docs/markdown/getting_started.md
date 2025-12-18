# RAG Workbench 快速开始指南

## 简介

RAG Workbench 是一个强大的工具，用于构建、测试和优化 RAG（检索增强生成）系统。

## 核心功能

### 1. 文档加载
支持多种文件格式的文档加载：
- CSV 文件
- 文本文件
- Markdown 文件
- YAML 配置文件
- 更多格式...

### 2. 文档分块
提供多种分块策略：
- 按字符数分块
- 按段落分块
- 按句子分块
- 自定义分块规则

### 3. 文档嵌入
支持多种嵌入模型：
- OpenAI Embeddings
- 本地嵌入模型
- 自定义模型

## 使用示例

```python
from app.services.function import LoadingService

service = LoadingService()
result = service.load_document(
    file_path="example.txt",
    loader_id="text_loader",
    splitter_id="character_splitter"
)
```

## 更多信息

访问 [项目文档](https://github.com/your-repo/rag-workbench) 获取更多信息。
