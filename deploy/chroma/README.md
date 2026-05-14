# ChromaDB Docker 配置

ChromaDB 是一个开源的向量数据库，专为 AI 应用程序设计。

## 快速开始

### Windows

```bash
# 启动 ChromaDB
start.bat

# 停止 ChromaDB
stop.bat
```

### Linux/macOS

```bash
# 启动 ChromaDB
./start.sh

# 停止 ChromaDB
./stop.sh
```

## 服务信息

- **ChromaDB 服务**: http://localhost:8000
- **API 文档**: http://localhost:8000/docs
- **健康检查**: http://localhost:8000/api/v1/heartbeat

## 配置说明

### 端口映射

- `8000:8000` - ChromaDB HTTP API 端口

### 数据持久化

数据存储在 `CHROMA_DATA_DIR` 指向的宿主机目录，推荐设置为 `RAGWB_DATA_DIR/db/chroma`

### 网络配置

ChromaDB 连接到 `rag_workbench_network` 网络，可以与其他服务（如 API）通信。

## 环境变量

- `ALLOW_RESET=TRUE` - 允许重置数据库
- `ANONYMIZED_TELEMETRY=FALSE` - 禁用匿名遥测

## 使用示例

在 Python 中使用 ChromaDB：

```python
import chromadb

# 连接到 ChromaDB 服务
client = chromadb.HttpClient(host="localhost", port=8000)

# 创建集合
collection = client.create_collection("my_collection")

# 添加向量
collection.add(
    embeddings=[[1.0, 2.0, 3.0]],
    ids=["id1"],
    documents=["This is a document"]
)

# 查询向量
results = collection.query(
    query_embeddings=[[1.0, 2.0, 3.0]],
    n_results=1
)
```

## 故障排除

### 容器无法启动

```bash
# 查看日志
docker logs rag_workbench_chroma

# 重启容器
docker restart rag_workbench_chroma
```

### 端口冲突

如果 8000 端口已被占用，可以修改 `docker-compose.yml` 中的端口映射：

```yaml
ports:
  - "8001:8000"  # 使用 8001 端口
```

## 清理数据

```bash
# 停止服务
./stop.sh  # 或 stop.bat

# 删除数据
rm -rf "$CHROMA_DATA_DIR"

# 重新启动
./start.sh  # 或 start.bat
```

## 参考资料

- [ChromaDB 官方文档](https://docs.trychroma.com/)
- [ChromaDB GitHub](https://github.com/chroma-core/chroma)
- [Docker Hub](https://hub.docker.com/r/chromadb/chroma)
