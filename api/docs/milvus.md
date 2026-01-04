# Milvus Docker 部署指南

本项目使用 Docker Compose 部署 Milvus Standalone 向量数据库。

## 快速开始

### 1. 启动 Milvus

在 `api` 目录下运行：

```bash
cd api
docker-compose -f docker-compose.milvus.yml up -d
```

### 2. 检查服务状态

```bash
docker-compose -f docker-compose.milvus.yml ps
```

你应该看到两个服务正在运行：
- `rag_workbench_milvus` - Milvus 向量数据库
- `rag_workbench_attu` - Attu 可视化管理界面

### 3. 访问服务

- **Milvus gRPC 端口**: `localhost:19530`
- **Attu 管理界面**: http://localhost:3001

### 4. 停止服务

```bash
docker-compose -f docker-compose.milvus.yml down
```

如需完全删除数据：

```bash
docker-compose -f docker-compose.milvus.yml down -v
```

## 服务说明

### Milvus Standalone

- **镜像**: `milvusdb/milvus:v2.4.1`
- **端口**:
  - `19530` - gRPC 接口（主要）
  - `9091` - 健康检查端口
- **数据存储**: `./db/milvus/` 目录
- **特性**:
  - 嵌入式 etcd
  - 本地文件存储
  - 支持多种索引类型（HNSW、IVF_FLAT、IVF_SQ8、IVF_PQ 等）

### Attu - 可视化管理界面

- **镜像**: `zilliz/attu:v2.4`
- **端口**: `3001`
- **功能**:
  - 可视化管理 Collections
  - 查看数据和索引
  - 执行向量搜索
  - 监控性能

## 配置说明

### 后端配置

在 RAG Workbench 后端中，Milvus Standalone 默认配置为：

```json
{
  "host": "localhost",
  "port": 19530,
  "user": "",
  "password": "",
  "index_type": "HNSW"
}
```

可通过配置管理页面修改这些参数。

### 索引类型选择

| 索引类型 | 适用场景 | 性能 | 内存占用 |
|---------|---------|------|----------|
| **HNSW** | 推荐，适合大多数场景 | 高 | 高 |
| **FLAT** | 小数据量精准搜索 | 中 | 低 |
| **IVF_FLAT** | 大数据量 | 中 | 中 |
| **IVF_SQ8** | 需要压缩内存 | 中 | 低 |
| **IVF_PQ** | 高压缩比 | 低 | 很低 |

## 数据持久化

Milvus 数据存储在 `api/db/milvus/` 目录下，包括：
- 向量数据
- 索引文件
- etcd 元数据

## 故障排除

### 1. 端口冲突

如果 19530 或 3001 端口被占用，修改 `docker-compose.milvus.yml` 中的端口映射：

```yaml
ports:
  - "19531:19530"  # 使用 19531 替代 19530
```

### 2. 权限问题

确保 `api/db/milvus/` 目录有写入权限：

```bash
chmod -R 755 api/db/milvus
```

### 3. 内存不足

Milvus 需要一定的内存。如果内存不足，可以：
1. 调整 Docker Desktop 的内存限制（推荐 4GB+）
2. 使用更轻量的索引类型（如 IVF_SQ8）

### 4. 查看日志

```bash
docker-compose -f docker-compose.milvus.yml logs -f milvus-standalone
```

## 生产环境部署

对于生产环境，建议：

1. **使用外部存储**：配置 MinIO 或 S3
2. **部署集群模式**：使用 Milvus Cluster 替代 Standalone
3. **启用认证**：配置用户名和密码
4. **监控告警**：集成 Prometheus 和 Grafana

详见 [Milvus 官方文档](https://milvus.io/docs)

## 参考资源

- [Milvus 官方文档](https://milvus.io/docs)
- [Attu 文档](https://github.com/zilliztech/attu)
- [索引类型对比](https://milvus.io/docs/index.md)
