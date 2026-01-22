# 端到端 RAG 查询详细设计文档

> 基于 P0 优先级功能的详细实现方案

---

## 目录

- [1. 功能概述](#1-功能概述)
- [2. 页面设计](#2-页面设计)
- [3. API 接口设计](#3-api-接口设计)
- [4. 参数说明](#4-参数说明)
- [5. 底层实现设计](#5-底层实现设计)
- [6. 系统兼容性设计](#6-系统兼容性设计)
- [7. 数据流设计](#7-数据流设计)
- [8. 错误处理](#8-错误处理)
- [9. 性能优化](#9-性能优化)
- [10. 测试策略](#10-测试策略)

---

## 1. 功能概述

### 1.1 实现目标

实现完整的"用户查询 → 检索 → 生成答案"闭环，这是当前系统最核心的缺失功能。

### 1.2 核心功能

| 功能点 | 描述 | 优先级 |
|--------|------|--------|
| 端到端查询接口 | 接收查询，返回答案 | P0 |
| 流式输出支持 | SSE 流式返回生成结果 | P1 |
| 检索+生成编排 | 协调检索和LLM调用 | P0 |
| 上下文注入 | 自动将检索结果注入提示词 | P0 |
| 提示词模板 | 支持自定义提示词模板 | P1 |
| 查询历史 | 保存查询历史记录 | P2 |
| 来源引用 | 标注答案来源文档 | P0 |

### 1.3 系统架构图

```mermaid
graph TB
    A[用户查询] --> B[RAG Query API]
    B --> C[参数验证]
    C --> D[检索编排器]
    D --> E[向量检索服务]
    E --> F[向量数据库<br/>Milvus/DashVector]
    F --> G[检索结果]
    G --> H[上下文构建器]
    H --> I[提示词模板管理器]
    I --> J[LLM 服务]
    J --> K[LLM Provider<br/>OpenAI/阿里云/Claude]
    K --> L[生成答案]
    L --> M[结果格式化]
    M --> N[返回响应]
    
    style B fill:#e1f5ff
    style D fill:#fff4e1
    style I fill:#f3e5f5
    style J fill:#e8f5e9
```

---

## 2. 页面设计

### 2.1 页面布局

采用与现有 `VectorRetrieval.vue` 相似的布局风格，分为左右两栏：

```
┌─────────────────────────────────────────────────────────────┐
│  端到端 RAG 查询                                             │
├──────────────────────────┬──────────────────────────────────┤
│  左侧配置区 (384px)      │  右侧结果展示区 (flex-1)         │
│  ┌────────────────────┐  │  ┌────────────────────────────┐  │
│  │ 1. 部署类型选择    │  │  │  查询结果展示              │  │
│  │   - 本地/云端      │  │  │  - 生成的答案              │  │
│  ├────────────────────┤  │  │  - 来源文档列表            │  │
│  │ 2. 向量数据库选择  │  │  │  - 查询元数据              │  │
│  ├────────────────────┤  │  │  - 性能统计                │  │
│  │ 3. Collection选择  │  │  └────────────────────────────┘  │
│  ├────────────────────┤  │                                  │
│  │ 4. 嵌入模型选择    │  │                                  │
│  ├────────────────────┤  │                                  │
│  │ 5. LLM 模型选择    │  │                                  │
│  ├────────────────────┤  │                                  │
│  │ 6. 提示词模板选择  │  │                                  │
│  ├────────────────────┤  │                                  │
│  │ 7. 检索参数配置    │  │                                  │
│  ├────────────────────┤  │                                  │
│  │ 8. 生成参数配置    │  │                                  │
│  ├────────────────────┤  │                                  │
│  │ 9. 用户查询输入    │  │                                  │
│  ├────────────────────┤  │                                  │
│  │ 10. 执行按钮       │  │                                  │
│  └────────────────────┘  │                                  │
└──────────────────────────┴──────────────────────────────────┘
```

### 2.2 UI 组件设计

#### 2.2.1 左侧配置区组件

```typescript
// 配置区组件结构
interface RagQueryConfig {
  // 1. 部署类型
  deploymentType: 'local' | 'cloud' | null
  
  // 2. 向量数据库
  selectedVectorDb: VectorDatabase | null
  
  // 3. Collection
  selectedCollection: CollectionInfo | null
  
  // 4. 嵌入模型
  selectedEmbeddingModel: EmbeddingModel | null
  
  // 5. LLM 模型
  selectedLLM: LLMConfig | null
  
  // 6. 提示词模板
  selectedTemplate: PromptTemplate | null
  
  // 7. 检索参数
  retrievalParams: {
    topK: number
    scoreThreshold: number
    [key: string]: any
  }
  
  // 8. 生成参数
  generationParams: {
    temperature: number
    maxTokens: number
    stream: boolean
    [key: string]: any
  }
  
  // 9. 用户查询
  userQuery: string
}
```

#### 2.2.2 右侧结果展示区组件

```typescript
// 结果展示区组件结构
interface RagQueryResult {
  // 生成的答案
  answer: string
  
  // 来源文档
  sources: Array<{
    chunkId: string
    content: string
    score: number
    rank: number
    metadata: Record<string, any>
  }>
  
  // 查询元数据
  metadata: {
    query: string
    retrievalTime: number
    generationTime: number
    totalTime: number
    tokenCount?: {
      input: number
      output: number
      total: number
    }
  }
  
  // 使用的配置
  config: {
    vectorDb: string
    collection: string
    embeddingModel: string
    llmModel: string
    template: string
  }
}
```

### 2.3 页面交互流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant P as 页面
    participant API as RAG Query API
    participant DB as 向量数据库
    participant LLM as LLM 服务
    
    U->>P: 选择配置项
    P->>P: 加载可用选项
    U->>P: 输入查询文本
    U->>P: 点击"开始查询"
    P->>API: POST /api/v1/rag/query
    API->>DB: 向量检索
    DB-->>API: 返回检索结果
    API->>LLM: 生成答案
    LLM-->>API: 返回生成结果
    API-->>P: 返回完整响应
    P->>P: 展示结果
    P->>U: 显示答案和来源
```

### 2.4 关键交互细节

#### 2.4.1 配置联动

1. **部署类型 → 向量数据库**：根据部署类型过滤向量数据库
2. **向量数据库 → Collection**：根据选择的数据库加载 Collection 列表
3. **Collection → 嵌入模型**：根据 Collection 维度过滤嵌入模型
4. **嵌入模型 → LLM**：无直接联动，独立选择
5. **提示词模板**：根据模板类型（RAG查询）过滤

#### 2.4.2 参数验证

1. **必填项检查**：所有配置项必须选择
2. **维度匹配**：嵌入模型维度必须与 Collection 维度一致
3. **模型启用状态**：只显示已启用的模型
4. **查询文本非空**：用户查询不能为空

#### 2.4.3 流式输出支持

当 `stream=true` 时，使用 SSE (Server-Sent Events) 实时推送生成内容：

```typescript
// 流式输出处理
const handleStreamQuery = async () => {
  const eventSource = new EventSource('/api/v1/rag/query/stream')
  
  eventSource.onmessage = (event) => {
    const data = JSON.parse(event.data)
    if (data.type === 'token') {
      // 追加 token 到答案
      currentAnswer.value += data.token
    } else if (data.type === 'sources') {
      // 显示来源文档
      sources.value = data.sources
    } else if (data.type === 'done') {
      // 完成标记
      eventSource.close()
    }
  }
  
  eventSource.onerror = () => {
    eventSource.close()
  }
}
```

---

## 3. API 接口设计

### 3.1 端到端查询接口

#### 3.1.1 非流式查询

```python
POST /api/v1/rag/query

请求头:
Content-Type: application/json

请求体:
{
    "query": "用户问题",
    "collection_name": "目标集合",
    "vector_db_provider": "milvus",
    "embedding_provider": "huggingface",
    "embedding_model": "BAAI/bge-base-zh-v1.5",
    "llm_provider": "alibaba",
    "llm_model": "qwen-plus",
    "template_id": "rag_default",
    "retrieval_params": {
        "top_k": 5,
        "score_threshold": 0.7,
        "metric_type": "COSINE"
    },
    "generation_params": {
        "temperature": 0.7,
        "max_tokens": 2000,
        "stream": false
    }
}

响应 (200 OK):
{
    "success": true,
    "data": {
        "answer": "生成的答案内容",
        "sources": [
            {
                "chunk_id": "xxx",
                "content": "相关文档片段",
                "score": 0.95,
                "rank": 1,
                "metadata": {
                    "doc_id": "doc_001",
                    "doc_name": "文档名称.pdf"
                }
            }
        ],
        "query_metadata": {
            "query": "用户问题",
            "retrieval_time": 120,
            "generation_time": 1500,
            "total_time": 1620,
            "token_count": {
                "input": 500,
                "output": 300,
                "total": 800
            }
        },
        "config_used": {
            "vector_db": "milvus",
            "collection": "test_collection",
            "embedding_model": "BAAI/bge-base-zh-v1.5",
            "llm_model": "qwen-plus",
            "template": "rag_default"
        }
    }
}

错误响应 (400/500):
{
    "success": false,
    "message": "错误描述",
    "detail": "详细错误信息"
}
```

#### 3.1.2 流式查询 (SSE)

```python
GET /api/v1/rag/query/stream?query=xxx&collection_name=xxx&...

请求头:
Accept: text/event-stream
Cache-Control: no-cache

响应 (text/event-stream):
data: {"type": "start", "query": "用户问题"}

data: {"type": "token", "token": "你", "index": 1}

data: {"type": "token", "token": "好", "index": 2}

data: {"type": "sources", "sources": [...]}

data: {"type": "metadata", "retrieval_time": 120, "generation_time": 1500}

data: {"type": "done", "total_time": 1620}
```

### 3.2 辅助接口

#### 3.2.1 获取默认模板

```python
GET /api/v1/rag/template/default

响应:
{
    "success": true,
    "data": {
        "template_code": "rag_default",
        "template_name": "RAG 标准查询模板",
        "system_prompt": "...",
        "user_prompt_template": "..."
    }
}
```

#### 3.2.2 验证配置

```python
POST /api/v1/rag/validate-config

请求体:
{
    "collection_name": "test_collection",
    "embedding_model": "BAAI/bge-base-zh-v1.5",
    "llm_model": "qwen-plus"
}

响应:
{
    "success": true,
    "data": {
        "valid": true,
        "warnings": [
            "嵌入模型维度与 Collection 不完全匹配"
        ]
    }
}
```

---

## 4. 参数说明

### 4.1 请求参数详细说明

| 参数名 | 类型 | 必填 | 默认值 | 说明 |
|--------|------|------|--------|------|
| **查询参数** |
| query | string | 是 | - | 用户查询文本 |
| **向量数据库参数** |
| vector_db_provider | string | 是 | - | 向量数据库提供商 (milvus/dashvector) |
| collection_name | string | 是 | - | 目标集合名称 |
| **嵌入参数** |
| embedding_provider | string | 是 | - | 嵌入模型提供商 |
| embedding_model | string | 是 | - | 嵌入模型名称 |
| **LLM 参数** |
| llm_provider | string | 是 | - | LLM 提供商 (openai/alibaba/claude) |
| llm_model | string | 是 | - | LLM 模型名称 |
| **提示词参数** |
| template_id | string | 否 | rag_default | 提示词模板 ID |
| **检索参数** |
| retrieval_params | object | 否 | 见下文 | 检索配置参数 |
| **生成参数** |
| generation_params | object | 否 | 见下文 | 生成配置参数 |

### 4.2 retrieval_params 默认值

```typescript
{
    top_k: 5,                    // 返回 Top-K 结果
    score_threshold: 0.7,        // 相似度阈值
    metric_type: "COSINE",       // 度量类型
    filter_expression: "",       // 过滤表达式
    include_vector: false        // 是否包含向量数据
}
```

### 4.3 generation_params 默认值

```typescript
{
    temperature: 0.7,            // 温度参数 (0-1)
    max_tokens: 2000,           // 最大生成 token 数
    stream: false,               // 是否流式输出
    top_p: 1.0,                 // Top-p 采样
    frequency_penalty: 0.0,     // 频率惩罚
    presence_penalty: 0.0        // 存在惩罚
}
```

### 4.4 响应字段说明

| 字段名 | 类型 | 说明 |
|--------|------|------|
| **answer** | string | 生成的答案 |
| **sources** | array | 来源文档列表 |
| sources[].chunk_id | string | 文档块 ID |
| sources[].content | string | 文档内容 |
| sources[].score | float | 相似度分数 |
| sources[].rank | int | 排名 |
| sources[].metadata | object | 元数据 |
| **query_metadata** | object | 查询元数据 |
| query_metadata.query | string | 用户查询 |
| query_metadata.retrieval_time | int | 检索耗时 (ms) |
| query_metadata.generation_time | int | 生成耗时 (ms) |
| query_metadata.total_time | int | 总耗时 (ms) |
| query_metadata.token_count | object | Token 统计 |
| **config_used** | object | 使用的配置 |

---

## 5. 底层实现设计

### 5.1 目录结构

```
api/src/
├── controller/
│   └── rag/
│       └── rag_api.py              # RAG API 路由
├── services/
│   └── rag/
│       ├── rag_query_service.py    # RAG 查询核心服务
│       ├── orchestrator.py         # 检索-生成编排器
│       ├── context_builder.py      # 上下文构建器
│       ├── prompt_manager.py       # 提示词管理器
│       └── result_formatter.py     # 结果格式化器
├── models/
│   ├── rag_query_request.py        # 请求模型
│   └── rag_query_response.py       # 响应模型
└── schemas/
    ├── rag_query.py                # RAG 查询 Schema
    └── rag_config.py               # RAG 配置 Schema
```

### 5.2 核心类设计

#### 5.2.1 RAGQueryService

```python
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession

class RAGQueryService:
    """RAG 查询核心服务"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.orchestrator = RAGOrchestrator(session)
        self.context_builder = ContextBuilder()
        self.prompt_manager = PromptManager()
        self.result_formatter = ResultFormatter()
    
    async def query(
        self,
        request: RAGQueryRequest
    ) -> RAGQueryResponse:
        """
        执行端到端 RAG 查询
        
        Args:
            request: 查询请求
            
        Returns:
            RAGQueryResponse: 查询响应
        """
        # 1. 验证请求
        await self._validate_request(request)
        
        # 2. 获取配置
        configs = await self._get_configs(request)
        
        # 3. 执行编排
        result = await self.orchestrator.execute(
            query=request.query,
            configs=configs,
            retrieval_params=request.retrieval_params,
            generation_params=request.generation_params
        )
        
        # 4. 格式化响应
        response = self.result_formatter.format(result)
        
        return response
    
    async def _validate_request(self, request: RAGQueryRequest):
        """验证请求参数"""
        # 验证嵌入模型维度与 Collection 匹配
        # 验证模型是否启用
        # 验证模板是否存在
        pass
    
    async def _get_configs(self, request: RAGQueryRequest) -> Dict[str, Any]:
        """获取配置信息"""
        # 从数据库获取向量数据库配置
        # 获取嵌入模型配置
        # 获取 LLM 配置
        # 获取提示词模板
        pass
```

#### 5.2.2 RAGOrchestrator

```python
import time
from typing import Dict, Any

class RAGOrchestrator:
    """检索-生成编排器"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.retrieval_service = RetrievalService()
        self.llm_service = LLMService()
    
    async def execute(
        self,
        query: str,
        configs: Dict[str, Any],
        retrieval_params: Dict[str, Any],
        generation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        执行 RAG 编排流程
        
        流程：
        1. 向量检索
        2. 上下文构建
        3. 提示词生成
        4. LLM 生成
        5. 结果组装
        """
        start_time = time.time()
        
        # 1. 向量检索
        retrieval_start = time.time()
        retrieval_result = await self._retrieve(
            query=query,
            vector_db_config=configs['vector_db'],
            embedding_config=configs['embedding'],
            params=retrieval_params
        )
        retrieval_time = (time.time() - retrieval_start) * 1000
        
        # 2. 上下文构建
        context = self._build_context(retrieval_result)
        
        # 3. 提示词生成
        prompt = self._build_prompt(
            query=query,
            context=context,
            template=configs['template']
        )
        
        # 4. LLM 生成
        generation_start = time.time()
        llm_result = await self._generate(
            prompt=prompt,
            llm_config=configs['llm'],
            params=generation_params
        )
        generation_time = (time.time() - generation_start) * 1000
        
        # 5. 结果组装
        total_time = (time.time() - start_time) * 1000
        
        return {
            'answer': llm_result['answer'],
            'sources': retrieval_result['results'],
            'metadata': {
                'retrieval_time': retrieval_time,
                'generation_time': generation_time,
                'total_time': total_time,
                'token_count': llm_result.get('token_count')
            }
        }
    
    async def _retrieve(
        self,
        query: str,
        vector_db_config: Dict,
        embedding_config: Dict,
        params: Dict
    ) -> Dict:
        """执行向量检索"""
        # 调用现有的向量检索服务
        pass
    
    def _build_context(self, retrieval_result: Dict) -> str:
        """构建上下文"""
        # 将检索结果格式化为上下文字符串
        pass
    
    def _build_prompt(
        self,
        query: str,
        context: str,
        template: Dict
    ) -> str:
        """构建提示词"""
        # 使用模板管理器生成提示词
        pass
    
    async def _generate(
        self,
        prompt: str,
        llm_config: Dict,
        params: Dict
    ) -> Dict:
        """执行 LLM 生成"""
        # 调用 LLM 服务生成答案
        pass
```

#### 5.2.3 ContextBuilder

```python
class ContextBuilder:
    """上下文构建器"""
    
    def build(self, retrieval_results: list, max_tokens: int = 4000) -> str:
        """
        构建上下文字符串
        
        Args:
            retrieval_results: 检索结果列表
            max_tokens: 最大 token 数
            
        Returns:
            str: 格式化的上下文
        """
        # 按相似度排序
        sorted_results = sorted(
            retrieval_results,
            key=lambda x: x['score'],
            reverse=True
        )
        
        # 构建 JSON 格式的上下文
        context_items = []
        for i, result in enumerate(sorted_results, 1):
            context_items.append({
                'id': i,
                'content': result['content'],
                'score': result['score'],
                'metadata': result.get('metadata', {})
            })
        
        import json
        return json.dumps(context_items, ensure_ascii=False, indent=2)
```

#### 5.2.4 PromptManager

```python
from typing import Dict, Any

class PromptManager:
    """提示词管理器"""
    
    def build_prompt(
        self,
        query: str,
        context: str,
        template: Dict[str, Any],
        variables: Dict[str, Any] = None
    ) -> tuple[str, str]:
        """
        构建提示词
        
        Args:
            query: 用户查询
            context: 上下文
            template: 模板配置
            variables: 额外变量
            
        Returns:
            (system_prompt, user_prompt): 系统提示词和用户提示词
        """
        # 获取模板
        system_prompt = template.get('system_prompt', '')
        user_template = template.get('user_prompt_template', '')
        
        # 准备变量
        vars_dict = {
            'query': query,
            'context': context,
            'documents': context,
            'question': query
        }
        
        if variables:
            vars_dict.update(variables)
        
        # 格式化用户提示词
        user_prompt = user_template.format(**vars_dict)
        
        return system_prompt, user_prompt
```

#### 5.2.5 ResultFormatter

```python
class ResultFormatter:
    """结果格式化器"""
    
    def format(self, raw_result: Dict[str, Any]) -> RAGQueryResponse:
        """
        格式化原始结果为标准响应
        
        Args:
            raw_result: 原始结果
            
        Returns:
            RAGQueryResponse: 标准响应
        """
        return RAGQueryResponse(
            answer=raw_result['answer'],
            sources=[
                SourceItem(
                    chunk_id=src.get('chunk_id', ''),
                    content=src['content'],
                    score=src['score'],
                    rank=src.get('rank', 0),
                    metadata=src.get('metadata', {})
                )
                for src in raw_result['sources']
            ],
            query_metadata=QueryMetadata(
                query=raw_result.get('query', ''),
                retrieval_time=raw_result['metadata']['retrieval_time'],
                generation_time=raw_result['metadata']['generation_time'],
                total_time=raw_result['metadata']['total_time'],
                token_count=raw_result['metadata'].get('token_count')
            )
        )
```

### 5.3 数据模型定义

#### 5.3.1 请求模型

```python
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any

class RAGQueryRequest(BaseModel):
    """RAG 查询请求模型"""
    
    # 查询参数
    query: str = Field(..., min_length=1, description="用户查询文本")
    
    # 向量数据库参数
    vector_db_provider: str = Field(..., description="向量数据库提供商")
    collection_name: str = Field(..., description="集合名称")
    
    # 嵌入参数
    embedding_provider: str = Field(..., description="嵌入模型提供商")
    embedding_model: str = Field(..., description="嵌入模型名称")
    
    # LLM 参数
    llm_provider: str = Field(..., description="LLM 提供商")
    llm_model: str = Field(..., description="LLM 模型名称")
    
    # 提示词参数
    template_id: Optional[str] = Field(
        default="rag_default",
        description="提示词模板 ID"
    )
    
    # 检索参数
    retrieval_params: Optional[Dict[str, Any]] = Field(
        default_factory=lambda: {
            "top_k": 5,
            "score_threshold": 0.7,
            "metric_type": "COSINE"
        },
        description="检索参数"
    )
    
    # 生成参数
    generation_params: Optional[Dict[str, Any]] = Field(
        default_factory=lambda: {
            "temperature": 0.7,
            "max_tokens": 2000,
            "stream": False
        },
        description="生成参数"
    )
```

#### 5.3.2 响应模型

```python
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

class SourceItem(BaseModel):
    """来源文档项"""
    chunk_id: str
    content: str
    score: float
    rank: int
    metadata: Dict[str, Any] = {}

class TokenCount(BaseModel):
    """Token 统计"""
    input: int
    output: int
    total: int

class QueryMetadata(BaseModel):
    """查询元数据"""
    query: str
    retrieval_time: int
    generation_time: int
    total_time: int
    token_count: Optional[TokenCount] = None

class ConfigUsed(BaseModel):
    """使用的配置"""
    vector_db: str
    collection: str
    embedding_model: str
    llm_model: str
    template: str

class RAGQueryResponse(BaseModel):
    """RAG 查询响应"""
    answer: str
    sources: List[SourceItem]
    query_metadata: QueryMetadata
    config_used: ConfigUsed
```

### 5.4 API 路由实现

```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.database import get_session
from src.core.logger import setup_logger
from src.services.rag.rag_query_service import RAGQueryService
from src.schemas.rag_query import RAGQueryRequest, RAGQueryResponse
from src.utils.api_logger import log_api_call

logger = setup_logger(__name__)

router = APIRouter(prefix="/rag", tags=["RAG 查询"])

@router.post("/query", summary="端到端 RAG 查询")
@log_api_call
async def rag_query(
    request: RAGQueryRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    执行端到端 RAG 查询
    
    流程：
    1. 验证请求参数
    2. 执行向量检索
    3. 构建上下文
    4. 生成提示词
    5. 调用 LLM 生成答案
    6. 返回结果
    """
    try:
        service = RAGQueryService(session)
        result = await service.query(request)
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"RAG 查询失败: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")

@router.get("/template/default", summary="获取默认 RAG 模板")
async def get_default_template():
    """获取默认的 RAG 查询模板"""
    # 从数据库获取默认模板
    pass

@router.post("/validate-config", summary="验证配置")
async def validate_config(request: dict):
    """验证 RAG 查询配置是否有效"""
    pass
```

---

## 6. 系统兼容性设计

### 6.1 与现有系统集成

#### 6.1.1 复用现有服务

| 现有服务 | 用途 | 集成方式 |
|---------|------|---------|
| [`CollectionFuncService`](api/src/services/workflow/collection_func_service.py) | 获取 Collection 配置 | 直接调用 |
| [`EmbeddingStrategyFactory`](api/src/services/workflow/embedding/factory.py) | 生成查询向量 | 使用工厂模式 |
| 向量检索策略 | 执行向量检索 | 复用现有策略 |
| [`PromptTemplate`](api/src/models/prompt_template.py) | 提示词模板管理 | 从数据库读取 |
| [`LLMConfig`](api/src/models/llm_config.py) | LLM 配置管理 | 从数据库读取 |

#### 6.1.2 数据库表复用

```sql
-- 复用现有表
vector_database          -- 向量数据库配置
embedding_model          -- 嵌入模型配置
llm_config              -- LLM 配置
prompt_template          -- 提示词模板

-- 可选：新增表（P2 功能）
rag_query_history        -- 查询历史记录
CREATE TABLE rag_query_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    query TEXT NOT NULL,
    answer TEXT,
    sources JSON,
    metadata JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 6.2 配置管理兼容

#### 6.2.1 向量数据库配置

使用现有的 [`VectorDatabase`](api/src/models/vector_database.py) 模型：

```python
# 从现有表读取
stmt = select(VectorDatabase).where(
    VectorDatabase.provider == request.vector_db_provider,
    VectorDatabase.vector_db_name == request.collection_name
)
vector_db = await session.execute(stmt)
```

#### 6.2.2 嵌入模型配置

使用现有的 [`EmbeddingModel`](api/src/models/embedding_model.py) 模型：

```python
# 从现有表读取
stmt = select(EmbeddingModel).where(
    EmbeddingModel.provider == request.embedding_provider,
    EmbeddingModel.model_name == request.embedding_model
)
embedding_model = await session.execute(stmt)
```

#### 6.2.3 LLM 配置

使用现有的 [`LLMConfig`](api/src/models/llm_config.py) 模型：

```python
# 从现有表读取
stmt = select(LLMConfig).where(
    LLMConfig.provider == request.llm_provider,
    LLMConfig.model_name == request.llm_model
)
llm_config = await session.execute(stmt)
```

#### 6.2.4 提示词模板

使用现有的 [`PromptTemplate`](api/src/models/prompt_template.py) 模型：

```python
# 从现有表读取
stmt = select(PromptTemplate).where(
    PromptTemplate.template_code == request.template_id,
    PromptTemplate.template_type == 1,  # RAG查询类型
    PromptTemplate.is_enabled == True
)
template = await session.execute(stmt)
```

### 6.3 API 风格兼容

#### 6.3.1 统一响应格式

与现有 API 保持一致：

```python
# 成功响应
{
    "success": True,
    "data": { ... },
    "message": "操作成功"
}

# 错误响应
{
    "success": False,
    "message": "错误描述",
    "detail": "详细信息"
}
```

#### 6.3.2 日志记录

复用现有的 [`@log_api_call`](api/src/utils/api_logger.py) 装饰器：

```python
@router.post("/query", summary="端到端 RAG 查询")
@log_api_call
async def rag_query(...):
    ...
```

### 6.4 前端集成

#### 6.4.1 路由集成

在现有路由中添加 RAG 查询页面：

```typescript
// web/src/router/index.ts
{
  path: '/workflow/rag-query',
  name: 'RAGQuery',
  component: () => import('@/pages/workflow/RAGQuery.vue'),
  meta: { title: 'RAG 查询' }
}
```

#### 6.4.2 API 服务集成

创建新的 API 服务文件：

```typescript
// web/src/services/ragQueryApi.ts
import axios from './axios'

export interface RAGQueryRequest {
  query: string
  vector_db_provider: string
  collection_name: string
  embedding_provider: string
  embedding_model: string
  llm_provider: string
  llm_model: string
  template_id?: string
  retrieval_params?: Record<string, any>
  generation_params?: Record<string, any>
}

export interface RAGQueryResponse {
  answer: string
  sources: SourceItem[]
  query_metadata: QueryMetadata
  config_used: ConfigUsed
}

export async function ragQuery(request: RAGQueryRequest) {
  const response = await axios.post('/api/v1/rag/query', request)
  return response.data
}
```

#### 6.4.3 复用现有组件

复用以下组件：
- [`ParameterForm`](web/src/components/ui/ParameterForm.vue) - 参数配置表单
- [`Dialog`](web/src/components/ui/Dialog.vue) - 对话框
- [`MarkdownEditor`](web/src/components/editors/MarkdownEditor.vue) - Markdown 编辑器
- [`Toast`](web/src/components/ui/Toast.vue) - 消息提示

---

## 7. 数据流设计

### 7.1 完整数据流

```mermaid
graph LR
    A[用户输入查询] --> B[前端验证]
    B --> C[发送 API 请求]
    C --> D[RAG API 路由]
    D --> E[参数验证]
    E --> F[获取配置]
    F --> G[编排器执行]
    G --> H[向量检索]
    H --> I[检索结果]
    I --> J[上下文构建]
    J --> K[提示词生成]
    K --> L[LLM 生成]
    L --> M[生成结果]
    M --> N[结果格式化]
    N --> O[返回响应]
    O --> P[前端展示]
    
    style G fill:#fff4e1
    style H fill:#e1f5ff
    style L fill:#e8f5e9
```

### 7.2 数据转换流程

#### 7.2.1 请求转换

```
前端请求对象
    ↓
Pydantic 验证
    ↓
RAGQueryRequest 模型
    ↓
服务层处理
```

#### 7.2.2 检索流程

```
用户查询文本
    ↓
嵌入策略生成向量
    ↓
向量检索策略执行
    ↓
检索结果 (原始格式)
    ↓
标准化为 SourceItem[]
```

#### 7.2.3 生成流程

```
检索结果
    ↓
上下文构建器
    ↓
格式化上下文 (JSON)
    ↓
提示词模板管理器
    ↓
完整提示词 (system + user)
    ↓
LLM 服务
    ↓
生成结果
```

#### 7.2.4 响应转换

```
原始结果 (Dict)
    ↓
结果格式化器
    ↓
RAGQueryResponse 模型
    ↓
Pydantic 序列化
    ↓
JSON 响应
    ↓
前端展示
```

### 7.3 数据结构转换示例

#### 7.3.1 检索结果转换

```python
# 原始检索结果 (来自向量数据库)
raw_result = {
    'id': '12345',
    'distance': 0.1234,
    'entity': {
        'content': '文档内容...',
        'metadata': {'doc_id': 'doc_001'}
    }
}

# 转换为 SourceItem
source_item = SourceItem(
    chunk_id=raw_result['id'],
    content=raw_result['entity']['content'],
    score=1 - raw_result['distance'],  # 转换为相似度
    rank=1,
    metadata=raw_result['entity']['metadata']
)
```

#### 7.3.2 上下文转换

```python
# 检索结果列表
retrieval_results = [
    {'content': '内容1', 'score': 0.95, 'metadata': {...}},
    {'content': '内容2', 'score': 0.87, 'metadata': {...}}
]

# 转换为 JSON 上下文
context = json.dumps([
    {'id': 1, 'content': '内容1', 'score': 0.95, 'metadata': {...}},
    {'id': 2, 'content': '内容2', 'score': 0.87, 'metadata': {...}}
], ensure_ascii=False, indent=2)
```

---

## 8. 错误处理

### 8.1 错误分类

| 错误类型 | HTTP 状态码 | 处理方式 |
|---------|------------|---------|
| 参数验证错误 | 400 | 返回详细错误信息 |
| 配置不存在 | 404 | 提示用户检查配置 |
| 模型未启用 | 400 | 提示启用模型 |
| 维度不匹配 | 400 | 提示选择匹配的模型 |
| 向量检索失败 | 500 | 记录日志，返回友好提示 |
| LLM 调用失败 | 500 | 记录日志，返回友好提示 |
| 超时 | 504 | 提示重试或调整参数 |

### 8.2 错误响应格式

```python
{
    "success": False,
    "message": "错误类型描述",
    "detail": {
        "field": "参数名",
        "reason": "具体原因",
        "suggestion": "解决建议"
    }
}
```

### 8.3 错误处理实现

```python
class RAGQueryService:
    
    async def query(self, request: RAGQueryRequest) -> RAGQueryResponse:
        try:
            # 1. 验证请求
            await self._validate_request(request)
            
            # 2. 获取配置
            configs = await self._get_configs(request)
            
            # 3. 执行编排
            result = await self.orchestrator.execute(...)
            
            # 4. 格式化响应
            return self.result_formatter.format(result)
            
        except ConfigNotFoundError as e:
            raise HTTPException(
                status_code=404,
                detail={
                    "message": "配置不存在",
                    "detail": str(e),
                    "suggestion": "请检查配置是否已创建并启用"
                }
            )
        except DimensionMismatchError as e:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "维度不匹配",
                    "detail": str(e),
                    "suggestion": "请选择与 Collection 维度一致的嵌入模型"
                }
            )
        except RetrievalError as e:
            logger.error(f"向量检索失败: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "向量检索失败",
                    "detail": "检索服务暂时不可用",
                    "suggestion": "请稍后重试或联系管理员"
                }
            )
        except LLMError as e:
            logger.error(f"LLM 调用失败: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "LLM 调用失败",
                    "detail": "生成服务暂时不可用",
                    "suggestion": "请稍后重试或更换模型"
                }
            )
```

---

## 9. 性能优化

### 9.1 检索优化

| 优化项 | 实现方式 | 预期效果 |
|--------|---------|---------|
| 向量缓存 | 缓存常用查询的向量 | 减少重复嵌入计算 |
| 批量检索 | 支持批量查询 | 提高并发性能 |
| 索引优化 | 使用合适的索引类型 | 提升检索速度 |
| 参数调优 | nprobe、ef 等参数 | 平衡速度和精度 |

### 9.2 生成优化

| 优化项 | 实现方式 | 预期效果 |
|--------|---------|---------|
| 流式输出 | SSE 实时推送 | 提升用户体验 |
| Token 限制 | 控制上下文长度 | 减少生成时间 |
| 模型选择 | 根据场景选择模型 | 平衡成本和质量 |
| 缓存 | 缓存常见问答 | 减少重复计算 |

### 9.3 并发优化

```python
# 使用异步并发
import asyncio

class RAGOrchestrator:
    
    async def execute(self, ...):
        # 并发执行多个任务
        tasks = [
            self._retrieve(...),
            self._get_template(...)  # 可以并发获取模板
        ]
        
        results = await asyncio.gather(*tasks)
        retrieval_result, template = results
        
        # 继续处理...
```

### 9.4 资源管理

```python
# 使用连接池
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

engine = create_async_engine(
    DATABASE_URL,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True
)

# 使用上下文管理器
async with AsyncSession(engine) as session:
    service = RAGQueryService(session)
    result = await service.query(request)
```

---

## 10. 测试策略

### 10.1 单元测试

```python
# tests/test_rag_query_service.py
import pytest
from src.services.rag.rag_query_service import RAGQueryService

@pytest.mark.asyncio
async def test_query_success():
    """测试成功查询"""
    request = RAGQueryRequest(
        query="测试查询",
        vector_db_provider="milvus",
        collection_name="test_collection",
        embedding_provider="huggingface",
        embedding_model="BAAI/bge-base-zh-v1.5",
        llm_provider="alibaba",
        llm_model="qwen-plus"
    )
    
    service = RAGQueryService(mock_session)
    result = await service.query(request)
    
    assert result.answer is not None
    assert len(result.sources) > 0

@pytest.mark.asyncio
async def test_dimension_mismatch():
    """测试维度不匹配"""
    request = RAGQueryRequest(
        query="测试查询",
        vector_db_provider="milvus",
        collection_name="test_collection",  # 768 维
        embedding_provider="huggingface",
        embedding_model="model-1024",  # 1024 维
        ...
    )
    
    with pytest.raises(DimensionMismatchError):
        service = RAGQueryService(mock_session)
        await service.query(request)
```

### 10.2 集成测试

```python
# tests/test_rag_integration.py
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_rag_query_endpoint():
    """测试 RAG 查询端点"""
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/rag/query",
            json={
                "query": "Python 是什么？",
                "vector_db_provider": "milvus",
                "collection_name": "test_collection",
                "embedding_provider": "huggingface",
                "embedding_model": "BAAI/bge-base-zh-v1.5",
                "llm_provider": "alibaba",
                "llm_model": "qwen-plus"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "answer" in data["data"]
        assert "sources" in data["data"]
```

### 10.3 性能测试

```python
# tests/test_performance.py
import pytest
import time

@pytest.mark.asyncio
async def test_query_performance():
    """测试查询性能"""
    request = RAGQueryRequest(...)
    
    start_time = time.time()
    result = await service.query(request)
    end_time = time.time()
    
    # 验证性能指标
    assert result.query_metadata.total_time < 3000  # < 3秒
    assert result.query_metadata.retrieval_time < 500  # < 500ms
```

### 10.4 前端测试

```typescript
// web/src/pages/workflow/RAGQuery.spec.ts
import { mount } from '@vue/test-utils'
import RAGQuery from './RAGQuery.vue'

describe('RAGQuery', () => {
  it('renders correctly', () => {
    const wrapper = mount(RAGQuery)
    expect(wrapper.find('h2').text()).toBe('端到端 RAG 查询')
  })
  
  it('validates required fields', async () => {
    const wrapper = mount(RAGQuery)
    await wrapper.find('button[type="submit"]').trigger('click')
    expect(wrapper.text()).toContain('请完成所有必填项')
  })
})
```

---

## 附录

### A. 默认提示词模板

```python
# 系统提示词
SYSTEM_PROMPT = """你是一个专业的智能助手，擅长基于提供的上下文信息回答用户问题。
请确保你的回答：
1. 准确基于提供的上下文信息
2. 清晰、简洁、有条理
3. 如果上下文中没有相关信息，请明确说明
4. 必要时引用来源文档"""

# 用户提示词模板
USER_PROMPT_TEMPLATE = """## 任务说明
请基于以下上下文信息回答用户问题。

## 上下文信息
```json
{context}
```

## 用户问题
```
{query}
```

## 回答要求
1. 基于上下文信息准确回答
2. 如果上下文中没有相关信息，请明确说明
3. 回答要清晰、简洁、有条理
4. 必要时引用来源文档"""
```

### B. 配置示例

```json
{
  "query": "如何提高机器学习模型准确率？",
  "vector_db_provider": "milvus",
  "collection_name": "ml_docs",
  "embedding_provider": "huggingface",
  "embedding_model": "BAAI/bge-base-zh-v1.5",
  "llm_provider": "alibaba",
  "llm_model": "qwen-plus",
  "template_id": "rag_default",
  "retrieval_params": {
    "top_k": 5,
    "score_threshold": 0.7,
    "metric_type": "COSINE"
  },
  "generation_params": {
    "temperature": 0.7,
    "max_tokens": 2000,
    "stream": false
  }
}
```

### C. 响应示例

```json
{
  "success": true,
  "data": {
    "answer": "提高机器学习模型准确率的方法包括：\n\n1. **数据质量提升**：确保数据集的质量和多样性，处理缺失值和异常值。\n\n2. **特征工程**：选择和构建有意义的特征，包括特征选择、特征变换等。\n\n3. **模型选择**：根据问题特点选择合适的模型架构。\n\n4. **超参数调优**：使用网格搜索、随机搜索等方法优化模型参数。\n\n5. **集成学习**：使用 Bagging、Boosting 等方法组合多个模型。\n\n6. **正则化**：使用 L1、L2 正则化防止过拟合。",
    "sources": [
      {
        "chunk_id": "chunk_001",
        "content": "提高机器学习模型准确率的方法包括数据质量提升、特征工程、模型选择等...",
        "score": 0.95,
        "rank": 1,
        "metadata": {
          "doc_id": "doc_001",
          "doc_name": "机器学习指南.pdf"
        }
      },
      {
        "chunk_id": "chunk_002",
        "content": "超参数调优是提高模型性能的重要手段...",
        "score": 0.87,
        "rank": 2,
        "metadata": {
          "doc_id": "doc_002",
          "doc_name": "深度学习实战.pdf"
        }
      }
    ],
    "query_metadata": {
      "query": "如何提高机器学习模型准确率？",
      "retrieval_time": 120,
      "generation_time": 1500,
      "total_time": 1620,
      "token_count": {
        "input": 500,
        "output": 300,
        "total": 800
      }
    },
    "config_used": {
      "vector_db": "milvus",
      "collection": "ml_docs",
      "embedding_model": "BAAI/bge-base-zh-v1.5",
      "llm_model": "qwen-plus",
      "template": "rag_default"
    }
  }
}
```

---

**文档版本**: v1.0  
**最后更新**: 2026-01-13  
**维护者**: RAG Workbench Team
