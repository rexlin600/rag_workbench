# API 参考文档

## 文档加载 API

### POST /api/function/load/document

加载并处理文档。

**请求参数：**
- `file`: 上传的文件
- `loader_id`: 加载器 ID
- `splitter_id`: 切分策略 ID
- `splitter_params`: 切分参数（JSON 字符串）
- `loader_params`: 加载器参数（JSON 字符串）

**响应示例：**
```json
{
  "success": true,
  "data": {
    "chunks": [
      {
        "content": "文档内容...",
        "metadata": {
          "source": "example.txt",
          "chunk_index": 0
        }
      }
    ]
  }
}
```

## 配置管理 API

### GET /api/manage/load-config/loaders

获取所有可用的加载器列表。

### GET /api/manage/chunk-config/strategies

获取所有可用的切分策略列表。
