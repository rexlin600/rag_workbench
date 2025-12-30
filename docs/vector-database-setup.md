# 向量数据库配置指南

## Milvus 配置

### 方案 1: 使用 Milvus Lite（推荐用于开发）

Milvus Lite 是嵌入式版本，无需启动独立服务，数据存储在本地文件。

**配置参数：**
```json
{
  "endpoint": "./milvus_data/demo.db"
}
```

这会在项目目录下创建 `milvus_data/demo.db` 文件存储数据。

### 方案 2: 使用 Docker 启动完整 Milvus

**启动服务：**
```bash
# 从项目根目录
docker-compose -f docker-compose-milvus.yml up -d

# 查看状态
docker-compose -f docker-compose-milvus.yml ps

# 查看日志
docker-compose -f docker-compose-milvus.yml logs -f standalone
```

**配置参数：**
```json
{
  "endpoint": "localhost:19530"
}
```

**停止服务：**
```bash
docker-compose -f docker-compose-milvus.yml down
```

**完全清理（包括数据）：**
```bash
docker-compose -f docker-compose-milvus.yml down -v
rm -rf volumes/
```

### 方案 3: 使用远程 Milvus 或 Zilliz Cloud

**配置参数：**
```json
{
  "endpoint": "https://your-instance.zillizcloud.com:19530",
  "api_key": "your-api-key"
}
```

## DashVector 配置

阿里云向量数据库服务，无需本地部署。

**配置参数：**
```json
{
  "endpoint": "vrs-cn-xxxxxxxx.dashvector.cn-hangzhou.aliyuncs.com",
  "api_key": "sk-xxxxxxxxxxxxxxxx",
  "DASHVECTOR_ENDPOINT": "vrs-cn-xxxxxxxx.dashvector.cn-hangzhou.aliyuncs.com",
  "DASHVECTOR_API_KEY": "sk-xxxxxxxxxxxxxxxx"
}
```

或者设置环境变量：
```bash
export DASHVECTOR_ENDPOINT="vrs-cn-xxxxxxxx.dashvector.cn-hangzhou.aliyuncs.com"
export DASHVECTOR_API_KEY="sk-xxxxxxxxxxxxxxxx"
# 或使用 DASHSCOPE_API_KEY
export DASHSCOPE_API_KEY="sk-xxxxxxxxxxxxxxxx"
```

## 在系统中配置向量数据库

1. **通过 Web 界面配置：**
   - 访问 "配置管理" -> "向量数据库"
   - 添加或编辑向量数据库配置
   - 填写上述配置参数

2. **通过 API 配置：**
   ```bash
   # 创建 Milvus 配置（使用 Milvus Lite）
   curl -X POST http://localhost:4000/api/v1/vector-databases \
     -H "Content-Type: application/json" \
     -d '{
       "provider": "milvus",
       "provider_display_name": "Milvus",
       "vector_db_name": "milvus_lite",
       "vector_db_display_name": "Milvus Lite",
       "description": "本地嵌入式 Milvus",
       "is_local": true,
       "parameters": [
         {
           "key": "endpoint",
           "value": "./milvus_data/demo.db",
           "type": "string",
           "label": "连接端点",
           "required": true
         }
       ],
       "enable": true
     }'
   ```

## 常见问题

### Q: Milvus 连接错误 "illegal connection params or server unavailable"

**原因：** Milvus 服务未启动

**解决方案：**
1. 使用 Milvus Lite（配置 endpoint 为文件路径，如 `./milvus_data/demo.db`）
2. 或启动 Docker Milvus 服务：`docker-compose -f docker-compose-milvus.yml up -d`
3. 检查服务状态：`lsof -i :19530` 或 `docker ps`

### Q: DashVector 初始化失败 "缺失 Api-Key 或 Endpoint"

**原因：** 未配置 DashVector 凭证

**解决方案：**
1. 在向量数据库配置中添加 `endpoint` 和 `api_key` 参数
2. 或设置环境变量 `DASHVECTOR_ENDPOINT` 和 `DASHVECTOR_API_KEY`

### Q: 如何切换向量数据库？

在集合管理界面创建集合时，可以选择已配置的向量数据库。每个集合可以使用不同的向量数据库。
