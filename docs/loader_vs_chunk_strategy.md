# 加载器（Loader）与切块策略（Chunk Strategy）的关系

## 核心概念

### 加载器（Loader）的职责
- **从文件中提取文本内容**
- **返回 `List[Document]`**，每个 Document 包含：
  - `content`: 文本内容
  - `metadata`: 元数据（如页码、文件路径等）

### 切块策略（Chunk Strategy）的职责
- **对加载器返回的文档进行进一步切分**
- **将大文档切分成适合 RAG 检索的小块（chunks）**

## 关键问题：是否需要切块策略？

### 答案：**通常需要，但取决于加载器的分割粒度**

## 不同加载器的分割粒度

### 1. PyMuPDFLoader（PDF 加载器）

**分割粒度**：通常按页分割，每页一个 Document

**示例**：
```python
# 一个 10 页的 PDF 文档
documents = loader.load("document.pdf")
# 返回：10 个 Document，每页一个
# Document 1: 第 1 页内容（可能几千字）
# Document 2: 第 2 页内容（可能几千字）
# ...
```

**是否需要切块策略？** ✅ **需要**

**原因**：
- 一页 PDF 的内容可能很长（几千字）
- 直接用于 RAG 检索可能不够精确
- 需要进一步切分成更小的块（如 1000 字符/块）

**推荐策略**：
- `simple`：如果单页太大，按字符数切分
- `simple`：直接按字符数切分
- `semantic`：按语义边界切分（更智能）

---

### 2. TextLoader（文本加载器）

**分割粒度**：整个文件作为一个 Document

**示例**：
```python
# 一个 50KB 的文本文件
documents = loader.load("document.txt")
# 返回：1 个 Document，包含整个文件内容
# Document 1: 整个文件内容（可能几万字）
```

**是否需要切块策略？** ✅ **强烈需要**

**原因**：
- 整个文件作为一个 Document，内容可能非常大
- 必须切分成小块才能用于 RAG

**推荐策略**：
- `simple`：按分隔符和字符数切分
- `semantic`：按语义边界切分
- `token`：按 Token 数量切分（适配 LLM）

---

### 3. CSVLoader（CSV 加载器）

**分割粒度**：每行作为一个 Document

**示例**：
```python
# 一个 CSV 文件，每行是一条记录
documents = loader.load("data.csv")
# 返回：N 个 Document，每行一个
# Document 1: 第 1 行内容（如：姓名,年龄,城市）
# Document 2: 第 2 行内容（如：张三,25,北京）
# ...
```

**是否需要切块策略？** ⚠️ **取决于行内容长度**

**情况 1：每行内容很短（< 500 字符）**
- **不需要切分**：使用 `no_chunk` 策略
- 每行已经是一个合适的检索单元

**情况 2：每行内容很长（> 1000 字符）**
- **需要切分**：使用 `simple` 或其他策略
- 将长行切分成更小的块

---

### 4. UnstructuredMarkdownLoader（Markdown 加载器）

**分割粒度**：取决于 `mode` 参数

**示例 1：`mode="single"`**
```python
documents = loader.load("document.md", mode="single")
# 返回：1 个 Document，整个文件
# 需要切块策略 ✅
```

**示例 2：`mode="elements"`**
```python
documents = loader.load("document.md", mode="elements")
# 返回：N 个 Document，按元素分割（标题、段落等）
# 可能需要切块策略 ⚠️（取决于元素大小）
```

---

## 实际工作流程

```
文件（如 PDF）
    ↓
加载器（PyMuPDFLoader）
    ↓
返回：List[Document]（每页一个 Document，每页可能几千字）
    ↓
切块策略（simple/semantic/token 等）
    ↓
返回：List[Document]（切分成小块，每块 500-2000 字符）
    ↓
用于 RAG 检索
```

## 决策树

```
加载器返回的 Document 大小？
    │
    ├─ 很小（< 500 字符）
    │   └─ 使用 no_chunk 策略（不切分）
    │
    ├─ 中等（500-2000 字符）
    │   └─ 可选：使用 no_chunk 或 simple 策略
    │
    └─ 很大（> 2000 字符）
        └─ 必须使用切块策略（simple/semantic/token 等）
```

## 最佳实践

### 1. PDF 文档
```python
# 加载器：PyMuPDFLoader（按页分割）
# 切块策略：simple 或 no_chunk
# 原因：加载器已按页分割，如果单页太大用 simple 切分，否则用 no_chunk
```

### 2. 长文本文件
```python
# 加载器：TextLoader（整个文件）
# 切块策略：semantic 或 simple
# 原因：必须切分，语义切分效果更好
```

### 3. CSV 文件
```python
# 加载器：CSVLoader（每行一个）
# 切块策略：no_chunk（如果行短）或 simple（如果行长）
# 原因：取决于行内容长度
```

### 4. Markdown 文件
```python
# 加载器：UnstructuredMarkdownLoader（mode="elements"）
# 切块策略：simple
# 原因：利用 Markdown 的结构信息
```

## 总结

| 加载器类型 | 默认分割粒度 | 是否需要切块策略 | 推荐策略 |
|----------|------------|----------------|---------|
| PyMuPDFLoader | 按页 | ✅ 需要 | `simple` 或 `no_chunk` |
| TextLoader | 整个文件 | ✅ 强烈需要 | `semantic` 或 `simple` |
| CSVLoader | 按行 | ⚠️ 取决于行长度 | `no_chunk`（行短）或 `simple`（行长） |
| UnstructuredMarkdownLoader | 取决于 mode | ⚠️ 取决于元素大小 | `simple` |

## 关键要点

1. **加载器负责提取内容**，切块策略负责切分内容
2. **即使加载器已经分割**（如按页），通常仍需要切块策略
3. **切块策略的目标**：将文档切分成适合 RAG 检索的小块（通常 500-2000 字符）
4. **特殊情况**：如果加载器返回的 Document 已经很小（如 CSV 的短行），可以使用 `no_chunk` 策略

## 示例场景

### 场景 1：PDF 文档（10 页，每页 3000 字）

```python
# 1. 加载器：PyMuPDFLoader
documents = loader.load("document.pdf")
# 返回：10 个 Document，每页一个，每页约 3000 字

# 2. 切块策略：simple（chunk_size=1000, chunk_overlap=200）
chunks = chunk_strategy.chunk(documents, chunk_size=1000, chunk_overlap=200)
# 返回：约 30 个 Document（每页切分成 3 块）
```

### 场景 2：CSV 文件（1000 行，每行 50 字符）

```python
# 1. 加载器：CSVLoader
documents = loader.load("data.csv")
# 返回：1000 个 Document，每行一个，每行约 50 字符

# 2. 切块策略：no_chunk
chunks = chunk_strategy.chunk(documents)
# 返回：1000 个 Document（不切分，每行已经是一个合适的检索单元）
```

### 场景 3：长文本文件（50KB）

```python
# 1. 加载器：TextLoader
documents = loader.load("document.txt")
# 返回：1 个 Document，包含整个文件（约 5 万字）

# 2. 切块策略：semantic
chunks = chunk_strategy.chunk(documents, ...)
# 返回：约 50 个 Document（按语义边界切分）
```
