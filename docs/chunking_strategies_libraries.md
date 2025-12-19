# 文档切块策略库清单

本文档整理了各种文档切块策略模式及其可选的 Python 库，为项目实现提供参考。

---

## 1. Simple（简单分块）

**策略描述**：按照固定字符数进行切分，支持自定义分隔符

**参数**：
- `separator`: 分隔符（如 `\n\n`, `\n`, `。`）
- `chunk_size`: 块大小（字符数）
- `chunk_overlap`: 重叠大小（字符数）

### 可选库

#### 1.1 langchain-text-splitters
- **包名**：`langchain-text-splitters`
- **版本**：`>=0.2.0`
- **特点**：
  - 官方维护，稳定可靠
  - 提供 `RecursiveCharacterTextSplitter` 和 `CharacterTextSplitter`
  - 支持递归切分，智能处理长文本
  - 支持自定义分隔符列表
- **优势**：功能完善，文档齐全，社区活跃
- **适用场景**：通用文本切分，需要递归切分能力
- **安装**：`pip install langchain-text-splitters`

#### 1.2 langchain（完整版）
- **包名**：`langchain`
- **版本**：`>=0.1.0`
- **特点**：
  - 包含 `langchain-text-splitters` 的所有功能
  - 提供更多文本处理工具
- **优势**：功能全面，但体积较大
- **适用场景**：需要 LangChain 其他功能时
- **安装**：`pip install langchain`

#### 1.3 手动实现
- **实现方式**：纯 Python 实现
- **特点**：
  - 无外部依赖
  - 完全可控
  - 轻量级
- **优势**：无依赖，可定制化高
- **适用场景**：简单场景，不想引入外部依赖
- **实现要点**：
  - 按分隔符分割文本
  - 检查每个片段大小
  - 超过 `chunk_size` 时递归切分
  - 添加 `chunk_overlap` 重叠

---

## 2. Token（Token 精确分块）

**策略描述**：基于 Token 数量切分，适配 LLM 窗口限制

**参数**：
- `encoding_name`: 编码模型（`cl100k_base`, `p50k_base`）
- `chunk_size`: Token 数量
- `chunk_overlap`: Token 重叠数

### 可选库

#### 3.1 tiktoken（推荐）
- **包名**：`tiktoken`
- **版本**：`>=0.5.0`
- **特点**：
  - OpenAI 官方 Tokenizer
  - 支持 `cl100k_base`（GPT-4/GPT-3.5）和 `p50k_base`（早期 GPT）
  - 性能优秀，纯 Python 实现
  - 支持多种编码方式
- **优势**：官方支持，准确度高，性能好
- **适用场景**：需要精确控制 Token 数量，适配 OpenAI API
- **安装**：`pip install tiktoken`
- **使用示例**：
  ```python
  import tiktoken
  encoding = tiktoken.get_encoding("cl100k_base")
  tokens = encoding.encode(text)
  ```

#### 3.2 langchain-text-splitters
- **包名**：`langchain-text-splitters`
- **版本**：`>=0.2.0`
- **特点**：
  - 提供 `TokenTextSplitter` 类
  - 内部使用 `tiktoken`
  - 封装了 Token 切分逻辑
- **优势**：使用简单，API 友好
- **适用场景**：需要简单易用的 Token 切分接口
- **安装**：`pip install langchain-text-splitters`

#### 3.3 transformers
- **包名**：`transformers`
- **版本**：`>=4.30.0`
- **特点**：
  - Hugging Face 的 Tokenizer
  - 支持多种模型（BERT, GPT-2, T5 等）
  - 可以自定义 Tokenizer
- **优势**：支持多种模型，灵活
- **适用场景**：需要适配特定模型的 Tokenizer
- **安装**：`pip install transformers`
- **注意**：主要用于 Hugging Face 模型，与 OpenAI 的 Token 计算可能不一致

#### 3.4 手动实现（基于 tiktoken）
- **实现方式**：使用 `tiktoken` 计算 Token，手动切分
- **特点**：
  - 完全控制切分逻辑
  - 可以自定义重叠策略
- **优势**：灵活，可定制
- **适用场景**：需要特殊 Token 切分逻辑
- **实现要点**：
  - 使用 `tiktoken` 编码文本
  - 按 Token 数量切分
  - 处理重叠
  - 解码回文本

---

## 3. Semantic（语义分块）

**策略描述**：基于 Embedding 相似度，在语义边界切分

**参数**：
- `breakpoint_threshold_type`: 阈值类型（`percentile`, `standard_deviation`, `interquartile`）
- `breakpoint_threshold_amount`: 阈值强度（0-1）
- `number_of_chunks`: 目标块数（可选）
- `buffer_size`: 缓冲区大小（1-5）

### 可选库

#### 3.1 sentence-transformers（推荐）
- **包名**：`sentence-transformers`
- **版本**：`>=2.2.0`
- **特点**：
  - 提供预训练的 Embedding 模型
  - 轻量级模型：`all-MiniLM-L6-v2`（推荐用于切分）
  - 支持中文：`paraphrase-multilingual-MiniLM-L12-v2`
  - 易于使用，API 简洁
- **优势**：模型质量好，速度快，支持多语言
- **适用场景**：需要高质量语义切分
- **安装**：`pip install sentence-transformers`
- **使用示例**：
  ```python
  from sentence_transformers import SentenceTransformer
  model = SentenceTransformer('all-MiniLM-L6-v2')
  embeddings = model.encode(sentences)
  ```

#### 3.2 langchain-experimental
- **包名**：`langchain-experimental`
- **版本**：`>=0.0.40`
- **特点**：
  - 提供 `SemanticChunker` 类
  - 封装了语义切分逻辑
  - 内部使用 Embedding 模型
- **优势**：开箱即用，API 统一
- **适用场景**：快速实现语义切分
- **安装**：`pip install langchain-experimental`
- **注意**：需要额外安装 Embedding 模型（如 `sentence-transformers`）

#### 3.3 openai（OpenAI Embeddings）
- **包名**：`openai`
- **版本**：`>=1.0.0`
- **特点**：
  - 使用 OpenAI 的 Embedding API
  - 模型：`text-embedding-ada-002`, `text-embedding-3-small/large`
  - 需要 API 调用，有成本
- **优势**：质量高，但需要网络和 API Key
- **适用场景**：对质量要求极高，有 API 预算
- **安装**：`pip install openai`
- **注意**：需要 API Key，有调用成本

#### 3.4 transformers + torch
- **包名**：`transformers`, `torch`
- **版本**：`transformers>=4.30.0`, `torch>=2.0.0`
- **特点**：
  - 使用 Hugging Face 的 Embedding 模型
  - 可以本地运行，无需 API
  - 模型选择多
- **优势**：本地运行，无 API 成本
- **适用场景**：需要完全本地化，或使用特定模型
- **安装**：`pip install transformers torch`
- **注意**：需要 GPU 加速（可选），模型体积较大

#### 3.5 手动实现（基于 sentence-transformers）
- **实现方式**：使用 `sentence-transformers` 计算 Embedding，手动实现切分逻辑
- **特点**：
  - 完全控制切分算法
  - 可以实现自定义阈值算法
- **优势**：最大灵活性
- **适用场景**：需要特殊语义切分逻辑
- **实现要点**：
  - 句子分割（使用 `nltk` 或 `spacy`）
  - 计算 Embedding
  - 计算相似度矩阵
  - 根据阈值算法找切分点
  - 合并片段为块

#### 3.6 辅助库（句子分割）

##### nltk
- **包名**：`nltk`
- **版本**：`>=3.8`
- **特点**：
  - 自然语言处理工具包
  - 提供句子分割功能
  - 支持多语言
- **安装**：`pip install nltk`
- **使用**：需要下载数据：`nltk.download('punkt')`

##### spacy
- **包名**：`spacy`
- **版本**：`>=3.5.0`
- **特点**：
  - 工业级 NLP 库
  - 提供句子分割和更多 NLP 功能
  - 性能好
- **安装**：`pip install spacy`
- **使用**：需要下载模型：`python -m spacy download en_core_web_sm` 或 `zh_core_web_sm`

---

## 4. No Chunk（不分块）

**策略描述**：保留原始文档结构，不进行二次切分

**参数**：无

### 可选库

#### 4.1 无需库
- **实现方式**：直接返回原文档列表
- **特点**：最简单，无需任何处理
- **优势**：零开销
- **适用场景**：文档已按需切分（如 CSV 每行一个文档）

---

## 5. Smart（智能分块）

**策略描述**：系统根据文档类型自动选择最佳解析器和分块策略

**参数**：
- `quality_mode`: 质量模式（`fast`, `balanced`, `high_quality`）
- `chunk_size`: 块大小
- `chunk_overlap`: 重叠大小
- `preserve_code_blocks`: 保护代码块
- `preserve_tables`: 保护表格
- `enable_ocr`: 启用 OCR

### 可选库

#### 5.1 unstructured（推荐）
- **包名**：`unstructured`
- **版本**：`>=0.10.0`
- **特点**：
  - 智能文档解析库
  - 支持多种文档格式（PDF, Word, HTML, Markdown 等）
  - 可以识别文档结构（标题、段落、表格、代码块等）
  - 提供结构化输出
- **优势**：功能强大，支持多种格式，智能识别结构
- **适用场景**：需要智能解析和结构识别
- **安装**：`pip install unstructured`
- **注意**：可能需要额外依赖（如 `pytesseract` 用于 OCR）

#### 5.2 langchain（文档加载器集合）
- **包名**：`langchain`
- **版本**：`>=0.1.0`
- **特点**：
  - 提供多种文档加载器
  - 可以自动选择加载器
  - 配合切分器使用
- **优势**：集成度高
- **适用场景**：需要统一的文档处理流程
- **安装**：`pip install langchain`

#### 5.3 手动实现（策略选择器）
- **实现方式**：组合使用其他策略和库
- **特点**：
  - 根据文档类型选择切分策略
  - 可以组合多个策略
- **优势**：完全可控
- **适用场景**：需要复杂的策略选择逻辑
- **实现要点**：
  - 文档类型检测（从 metadata 或文件扩展名）
  - 根据 `quality_mode` 选择处理精度
  - 代码块/表格识别（可用正则或 `unstructured`）
  - 调用选定的子策略

#### 5.4 辅助库（代码块/表格识别）

##### 正则表达式（简单场景）
- **实现方式**：使用 Python `re` 模块
- **特点**：
  - 识别 Markdown 代码块（```...```）
  - 识别 HTML 表格标签
- **优势**：无依赖，简单快速
- **适用场景**：简单文档格式

##### markdown（Markdown 解析）
- **包名**：`markdown`
- **版本**：`>=3.4.0`
- **特点**：
  - Markdown 解析库
  - 可以提取代码块、表格等结构
- **安装**：`pip install markdown`

##### beautifulsoup4（HTML 解析）
- **包名**：`beautifulsoup4`
- **版本**：`>=4.12.0`
- **特点**：
  - HTML/XML 解析
  - 可以提取表格、代码块等
- **安装**：`pip install beautifulsoup4`

#### 5.5 OCR 相关库（如果启用 OCR）

##### pytesseract
- **包名**：`pytesseract`
- **版本**：`>=0.3.10`
- **特点**：
  - Python 的 Tesseract OCR 封装
  - 需要系统安装 Tesseract
- **安装**：`pip install pytesseract`
- **注意**：需要系统安装 Tesseract OCR 引擎

##### easyocr
- **包名**：`easyocr`
- **版本**：`>=1.7.0`
- **特点**：
  - 易于使用的 OCR 库
  - 支持多语言
  - 无需额外系统依赖
- **安装**：`pip install easyocr`
- **注意**：首次使用需要下载模型

##### paddleocr
- **包名**：`paddleocr`
- **版本**：`>=2.7.0`
- **特点**：
  - 百度 PaddleOCR
  - 中文识别效果好
  - 支持多语言
- **安装**：`pip install paddleocr`
- **注意**：模型体积较大

---

## 依赖库汇总

### 核心依赖（必需）

```txt
# 简单分块
langchain-text-splitters>=0.2.0

# Token 分块
tiktoken>=0.5.0

# 语义分块
sentence-transformers>=2.2.0
numpy>=1.24.0

# 辅助库（语义分块）
nltk>=3.8  # 或 spacy>=3.5.0
```

### 可选依赖（按需安装）

```txt
# 智能分块
unstructured>=0.10.0

# OCR（如果启用）
pytesseract>=0.3.10  # 或 easyocr>=1.7.0, paddleocr>=2.7.0

# PDF 解析（如果需要）
pypdf>=3.0.0

# Word 解析（如果需要）
python-docx>=1.0.0

# HTML/Markdown 解析（如果需要）
beautifulsoup4>=4.12.0
markdown>=3.4.0
```

### 完整 requirements.txt 示例

```txt
# 核心切分库
langchain-text-splitters>=0.2.0
tiktoken>=0.5.0
sentence-transformers>=2.2.0
numpy>=1.24.0

# 智能解析（可选）
unstructured>=0.10.0

# 句子分割（语义分块需要）
nltk>=3.8

# OCR（可选）
pytesseract>=0.3.10

# 文档解析（可选）
pypdf>=3.0.0
python-docx>=1.0.0
```

---

## 实现优先级建议

### 第一阶段（基础功能）
1. **no_chunk** - 无需实现，直接返回
2. **simple** - 使用 `langchain-text-splitters`

### 第二阶段（中等复杂度）
3. **token** - 使用 `tiktoken` 或 `langchain-text-splitters.TokenTextSplitter`

### 第三阶段（高级功能）
4. **semantic** - 使用 `sentence-transformers` + 手动实现切分逻辑
5. **smart** - 使用 `unstructured` + 策略选择器

---

## 性能考虑

1. **Token 计算**：`tiktoken` 性能优秀，建议缓存 encoder 实例
2. **Embedding 计算**：`sentence-transformers` 建议使用轻量模型（如 `all-MiniLM-L6-v2`），批量处理
3. **文档解析**：`unstructured` 可能较慢，考虑异步处理
4. **OCR**：OCR 处理最慢，建议异步或队列处理

---

## 注意事项

1. **模型下载**：`sentence-transformers` 首次使用会下载模型，需要网络
2. **系统依赖**：`pytesseract` 需要系统安装 Tesseract OCR
3. **内存占用**：Embedding 模型和 OCR 模型会占用内存
4. **API 成本**：如果使用 OpenAI Embeddings，注意 API 调用成本
5. **中文支持**：语义分块建议使用多语言模型（如 `paraphrase-multilingual-MiniLM-L12-v2`）

---

## 参考资料

- [LangChain Text Splitters](https://python.langchain.com/docs/modules/data_connection/document_transformers/)
- [TikToken](https://github.com/openai/tiktoken)
- [Sentence Transformers](https://www.sbert.net/)
- [Unstructured](https://github.com/Unstructured-IO/unstructured)
