# Chroma 向量数据库 Docker 部署

本目录包含 Chroma 向量数据库的 Docker Compose 配置。

## 快速启动

### Linux/macOS

```bash
# 启动
./start.sh

# 停止
./stop.sh
```

### Windows

```cmd
# 启动
start.bat

# 停止
stop.bat
```

## 访问信息

- **HTTP API**: http://localhost:8000
- **默认端口**: 8000

## 配置说明

### 环境变量

- `IS_PERSISTENT=TRUE`: 启用持久化存储
- `ANONYMIZED_TELEMETRY=FALSE`: 禁用匿名遥测

### 数据持久化

数据存储在 Docker volume `chroma_data` 中，位置：`/chroma/chroma`

## 常用命令

```bash
# 查看日志
docker-compose logs -f chroma

# 查看运行状态
docker-compose ps

# 重启服务
docker-compose restart

# 完全清理（包括数据卷）
docker-compose down -v
```

## Python 客户端示例

```python
import chromadb

# 连接到 Chroma
client = chromadb.HttpClient(host='localhost', port=8000)

# 创建集合
collection = client.create_collection(name="my_collection")

# 添加文档
collection.add(
    documents=["This is a document", "This is another document"],
    metadatas=[{"source": "my_source"}, {"source": "my_source"}],
    ids=["id1", "id2"]
)

# 查询
results = collection.query(
    query_texts=["This is a query document"],
    n_results=2
)
```

## 注意事项

1. 确保端口 8000 未被占用
2. 默认不需要认证，生产环境建议配置认证
3. 数据持久化已启用，重启不会丢失数据

## 更多信息

- [Chroma 官方文档](https://docs.trychroma.com/)
- [Chroma GitHub](https://github.com/chroma-core/chroma)
