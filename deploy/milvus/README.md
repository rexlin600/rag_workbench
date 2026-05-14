# Milvus Standalone Docker 部署

本文档介绍如何使用 Docker Compose 部署 Milvus Standalone 向量数据库。

## 快速开始

### 方式一：使用启动脚本（推荐）

在 `api` 目录下运行：

**Windows:**
```cmd
cd api\docker\milvus-standalone
start.bat
```

**Linux/macOS:**
```bash
cd api/docker/milvus-standalone
chmod +x start.sh
./start.sh
```

脚本会自动：
1. 检查 Docker 是否运行
2. 启动 Milvus 和 Attu 服务
3. 显示服务访问地址

### 方式二：手动启动

```bash
cd api/docker/milvus-standalone
docker-compose up -d
```

## 服务说明

启动成功后，会启动以下两个服务：

| 服务 | 容器名 | 访问地址 | 说明 |
|-----|-------|---------|------|
| **Milvus** | rag_workbench_milvus | `localhost:19530` | 向量数据库 gRPC 接口 |
| **Attu** | rag_workbench_attu | http://localhost:3001 | 可视化管理界面 |

## 停止服务

**Windows:**
```cmd
cd api\docker\milvus-standalone
stop.bat
```

**Linux/macOS:**
```bash
cd api/docker/milvus-standalone
./stop.sh
```

或手动停止：
```bash
docker-compose down
```

如需删除数据：
```bash
docker-compose down -v
# 然后手动删除宿主机上的 MILVUS_DATA_DIR
rm -rf "$MILVUS_DATA_DIR"
```

## 目录结构

```
api/
├── docker/
│   └── milvus-standalone/       # Docker 部署配置
│       ├── docker-compose.yml   # Docker Compose 配置文件
│       ├── start.sh             # Linux/macOS 启动脚本
│       ├── start.bat            # Windows 启动脚本
│       ├── stop.sh              # Linux/macOS 停止脚本
│       └── stop.bat             # Windows 停止脚本
<host runtime data root>/
└── db/
    └── milvus/                  # Milvus 数据存储目录（运行时生成）
        ├── etcd/                # etcd 元数据
        └── milvus.db/           # 向量数据
```

## 配置说明

### Docker Compose 配置

**Milvus Standalone 服务：**
- **镜像**: `milvusdb/milvus:v2.4.1`
- **端口**:
  - `19530` - gRPC 接口（主要）
  - `9091` - 健康检查端口
- **数据存储**: 挂载到 `MILVUS_DATA_DIR` 指向的宿主机目录
- **特性**:
  - 嵌入式 etcd（无需外部 etcd）
  - 本地文件存储
  - 支持多种索引类型（HNSW、IVF_FLAT、IVF_SQ8、IVF_PQ 等）

**Attu 管理界面：**
- **镜像**: `zilliz/attu:v2.4`
- **端口**: `3001` (映射到容器内 3000)
- **功能**:
  - 可视化管理 Collections
  - 查看数据和索引
  - 执行向量搜索
  - 监控性能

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

可通过配置管理页面（Vector Databases）修改这些参数。

### 索引类型选择

| 索引类型 | 适用场景 | 性能 | 内存占用 |
|---------|---------|------|----------|
| **HNSW** | 推荐，适合大多数场景 | 高 | 高 |
| **FLAT** | 小数据量精准搜索 | 中 | 低 |
| **IVF_FLAT** | 大数据量 | 中 | 中 |
| **IVF_SQ8** | 需要压缩内存 | 中 | 低 |
| **IVF_PQ** | 高压缩比 | 低 | 很低 |

## 数据持久化

Milvus 数据存储在 `MILVUS_DATA_DIR` 指向的宿主机目录，包括：
- 向量数据
- 索引文件
- etcd 元数据

**注意**:
- 推荐将 `MILVUS_DATA_DIR` 指向 `RAGWB_DATA_DIR/db/milvus`
- 删除此目录会导致 Milvus 数据丢失
- 备份数据时请包含整个 `MILVUS_DATA_DIR` 目录

## 常用操作

### 查看服务状态

```bash
cd api/docker/milvus-standalone
docker-compose ps
```

### 查看日志

```bash
# 查看所有日志
docker-compose logs -f

# 只查看 Milvus 日志
docker-compose logs -f milvus-standalone

# 只查看 Attu 日志
docker-compose logs -f attu
```

### 重启服务

```bash
docker-compose restart
```

## 故障排除

### 1. 端口冲突

如果 19530 或 3001 端口被占用，修改 `docker-compose.yml` 中的端口映射：

```yaml
ports:
  - "19531:19530"  # 使用 19531 替代 19530
```

同时需要修改后端配置中的 Milvus 端口。

### 2. 权限问题

确保 `MILVUS_DATA_DIR` 目录有写入权限：

```bash
# Linux/macOS
chmod -R 755 "$MILVUS_DATA_DIR"
```

### 3. 内存不足

Milvus 需要一定的内存。如果内存不足，可以：
1. 调整 Docker Desktop 的内存限制（推荐 4GB+）
2. 使用更轻量的索引类型（如 IVF_SQ8）

### 4. Docker 未运行

启动脚本会自动检查 Docker 是否运行。如果 Docker 未运行：
- **Windows**: 启动 Docker Desktop
- **Linux/macOS**: 启动 Docker 服务 `sudo systemctl start docker` 或 `sudo service docker start`

### 5. 服务启动失败

查看详细日志：
```bash
cd api/docker/milvus-standalone
docker-compose logs -f
```

## 生产环境部署

对于生产环境，建议：

1. **使用外部存储**：配置 MinIO 或 S3 替代本地存储
2. **部署集群模式**：使用 Milvus Cluster 替代 Standalone
3. **启用认证**：配置用户名和密码
4. **监控告警**：集成 Prometheus 和 Grafana
5. **数据备份**：定期备份 `MILVUS_DATA_DIR` 目录

详见 [Milvus 官方文档](https://milvus.io/docs)

## 参考资源

- [Milvus 官方文档](https://milvus.io/docs)
- [Attu 文档](https://github.com/zilliztech/attu)
- [索引类型对比](https://milvus.io/docs/index.md)
- [Docker Compose 文档](https://docs.docker.com/compose/)

## 相关文档

- [Milvus 使用指南](../milvus.md) - Milvus 总体使用说明
- [API 部署指南](../../DEPLOYMENT.md) - API 服务部署完整指南
