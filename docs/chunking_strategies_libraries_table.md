# 文档切块策略库快速参考表

## 策略库对照表

| 策略代码 | 策略名称 | 推荐库（优先级从高到低） | 版本要求 | 安装命令 |
|---------|---------|------------------------|---------|---------|
| `simple` | 简单分块 | 1. `langchain-text-splitters`<br>2. `langchain`<br>3. 手动实现 | `>=0.2.0` | `pip install langchain-text-splitters` |
| `token` | Token精确分块 | 1. `tiktoken`<br>2. `langchain-text-splitters`<br>3. `transformers`<br>4. 手动实现（基于tiktoken） | `tiktoken>=0.5.0`<br>`langchain-text-splitters>=0.2.0` | `pip install tiktoken`<br>`pip install langchain-text-splitters` |
| `semantic` | 语义分块 | 1. `sentence-transformers`<br>2. `langchain-experimental`<br>3. `openai`<br>4. `transformers + torch`<br>5. 手动实现 | `sentence-transformers>=2.2.0`<br>`numpy>=1.24.0` | `pip install sentence-transformers numpy` |
| `no_chunk` | 不分块 | 无需库 | - | - |
| `smart` | 智能分块 | 1. `unstructured`<br>2. `langchain`<br>3. 手动实现（策略选择器） | `unstructured>=0.10.0` | `pip install unstructured` |

## 辅助库对照表

| 功能 | 推荐库 | 版本要求 | 安装命令 | 用途 |
|-----|-------|---------|---------|------|
| 句子分割（语义分块） | `nltk` | `>=3.8` | `pip install nltk` | 将文本分割为句子 |
| 句子分割（语义分块） | `spacy` | `>=3.5.0` | `pip install spacy` | 更强大的NLP功能，包括句子分割 |
| OCR（智能分块） | `pytesseract` | `>=0.3.10` | `pip install pytesseract` | Tesseract OCR封装 |
| OCR（智能分块） | `easyocr` | `>=1.7.0` | `pip install easyocr` | 易于使用的OCR库 |
| OCR（智能分块） | `paddleocr` | `>=2.7.0` | `pip install paddleocr` | 百度PaddleOCR，中文效果好 |
| Markdown解析 | `markdown` | `>=3.4.0` | `pip install markdown` | Markdown文档解析 |
| HTML解析 | `beautifulsoup4` | `>=4.12.0` | `pip install beautifulsoup4` | HTML/XML解析 |

## 最小依赖安装（核心功能）

```bash
# 简单分块和自定义分块
pip install langchain-text-splitters>=0.2.0

# Token分块
pip install tiktoken>=0.5.0

# 语义分块
pip install sentence-transformers>=2.2.0 numpy>=1.24.0 nltk>=3.8

# 智能分块（可选）
pip install unstructured>=0.10.0
```

## 完整依赖安装（所有功能）

```bash
# 核心切分库
pip install langchain-text-splitters>=0.2.0
pip install tiktoken>=0.5.0
pip install sentence-transformers>=2.2.0
pip install numpy>=1.24.0

# 智能解析
pip install unstructured>=0.10.0

# 句子分割
pip install nltk>=3.8
# 或
pip install spacy>=3.5.0

# OCR（可选）
pip install pytesseract>=0.3.10
# 或
pip install easyocr>=1.7.0
# 或
pip install paddleocr>=2.7.0

# 文档解析（可选）
pip install pypdf>=3.0.0
pip install python-docx>=1.0.0
pip install beautifulsoup4>=4.12.0
pip install markdown>=3.4.0
```

## 库选择建议

### 简单分块（simple）
- **首选**：`langchain-text-splitters` - 功能完善，稳定可靠
- **备选**：手动实现 - 无依赖，轻量级

### Token分块（token）
- **首选**：`tiktoken` - OpenAI官方，准确度高
- **备选**：`langchain-text-splitters.TokenTextSplitter` - 封装好的接口

### 语义分块（semantic）
- **首选**：`sentence-transformers` + 手动实现 - 灵活可控
- **备选**：`langchain-experimental.SemanticChunker` - 开箱即用
- **注意**：需要句子分割库（`nltk` 或 `spacy`）

### 智能分块（smart）
- **首选**：`unstructured` - 功能强大，支持多种格式
- **备选**：手动实现策略选择器 - 组合使用其他策略

## 性能优化建议

1. **Token计算**：缓存 `tiktoken.Encoding` 实例
2. **Embedding计算**：
   - 使用轻量模型（如 `all-MiniLM-L6-v2`）
   - 批量处理句子
   - 考虑使用GPU加速
3. **文档解析**：`unstructured` 可能较慢，考虑异步处理
4. **OCR**：最慢的操作，建议异步或队列处理

## 中文支持

- **语义分块**：使用多语言模型 `paraphrase-multilingual-MiniLM-L12-v2`
- **句子分割**：使用 `spacy` 的中文模型 `zh_core_web_sm`
- **OCR**：`paddleocr` 对中文支持最好

## 注意事项

1. **模型下载**：`sentence-transformers` 首次使用会下载模型（需要网络）
2. **系统依赖**：`pytesseract` 需要系统安装 Tesseract OCR
3. **内存占用**：Embedding模型和OCR模型会占用内存
4. **API成本**：如果使用 OpenAI Embeddings，注意API调用成本
