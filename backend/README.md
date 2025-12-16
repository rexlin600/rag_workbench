# RAG Workbench - 后端

基于 FastAPI 的后端服务。

## 快速启动

### 方法 1：使用启动脚本（推荐）

```bash
cd backend
./start.sh
```

### 方法 2：手动启动

```bash
cd backend

# 安装依赖
pip install -r requirements.txt

# 启动服务
python main.py
```

或者使用 uvicorn：

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 4000
```

## 服务地址

- API 服务: http://localhost:4000
- API 文档: http://localhost:4000/docs
- 交互式 API 文档: http://localhost:4000/redoc

## API 接口

### 配置管理接口

- `GET /api/config/document-types` - 获取文档类型配置
- `GET /api/config/parsing-tools` - 获取文档解析工具配置
- `GET /api/config/chunking-strategies` - 获取文档分片策略配置
- `GET /api/config/embedding-models` - 获取嵌入模型配置
- `GET /api/config/vector-databases` - 获取向量数据库配置

### 功能调试接口（待实现）

- `POST /api/parse/upload` - 上传文件
- `POST /api/parse/document` - 解析文档
- `POST /api/load/document` - 加载文档
- `GET /api/load/files` - 获取已加载文件列表
- `POST /api/chunk/document` - 文档分片
- `POST /api/embed/generate` - 生成嵌入向量
- `GET /api/embed/files` - 获取嵌入文件列表
- `POST /api/vector/store` - 向量存储
- `POST /api/retrieval/search` - 相似度检索

## 开发说明

配置文件位于 `config/` 目录，使用 YAML 格式。

数据文件存储在 `data/` 目录：
- `01_load_documents/` - 已加载的文档
- `02_chunk_documents/` - 已分块的文档
- `03_embedding_documents/` - 生成的嵌入向量
- `04_vector_collections/` - 向量集合
- `temp/` - 临时文件
