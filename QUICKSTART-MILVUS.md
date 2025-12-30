# Milvus 快速启动指南

## 问题：Milvus 连接错误

如果您看到以下错误：
```
查询失败: 连接向量数据库失败: <MilvusException: (code=2, message=Fail connecting to server on localhost:19530)>
```

这是因为 Milvus 服务没有在本地运行。以下是解决方案：

---

## 解决方案 1：使用 Milvus Lite（推荐，最简单）

✅ **优点：**
- 无需启动独立服务
- 数据存储在本地文件
- 适合开发和测试

### 步骤：

1. **验证 Milvus Lite 已安装**
   ```bash
   cd api
   uv run python test_milvus_lite.py
   ```

   如果看到 "🎉 Milvus Lite 测试成功！"，说明可以使用 Milvus Lite。

2. **在系统中配置 Milvus**

   打开浏览器访问：http://localhost:3000

   - 进入 "配置管理" -> "向量数据库"
   - 点击 "添加向量数据库"
   - 填写以下信息：
     - **供应商标识**: `milvus`
     - **供应商显示名称**: `Milvus`
     - **数据库标识名**: `milvus_lite`
     - **展示名称**: `Milvus Lite`
     - **描述**: `本地嵌入式 Milvus`
     - **是否为本地数据库**: ✅ 是
     - **配置参数**:
       ```json
       [
         {
           "key": "endpoint",
           "value": "./milvus_data/demo.db",
           "type": "string",
           "label": "连接端点",
           "required": true
         }
       ]
       ```
     - **启用**: ✅ 是

3. **创建集合并使用**

   现在您可以在 "功能调试" -> "集合管理" 中创建集合了。

---

## 解决方案 2：使用 Docker 启动完整 Milvus

✅ **优点：**
- 完整的 Milvus 功能
- 生产级别的性能
- 支持分布式部署

### 步骤：

1. **启动 Milvus 服务**
   ```bash
   # 从项目根目录
   docker-compose -f docker-compose-milvus.yml up -d
   ```

2. **验证服务启动**
   ```bash
   # 查看服务状态
   docker-compose -f docker-compose-milvus.yml ps

   # 查看日志
   docker-compose -f docker-compose-milvus.yml logs -f standalone

   # 检查端口
   lsof -i :19530
   ```

3. **配置向量数据库**

   - **endpoint**: `localhost:19530`
   - **api_key**: (留空)

4. **停止服务**
   ```bash
   # 停止但保留数据
   docker-compose -f docker-compose-milvus.yml down

   # 停止并删除数据
   docker-compose -f docker-compose-milvus.yml down -v
   rm -rf volumes/
   ```

---

## 解决方案 3：使用 DashVector（阿里云）

✅ **优点：**
- 无需本地部署
- 云服务，高可用
- 按需付费

### 步骤：

1. **获取 DashVector 凭证**
   - 访问 [阿里云 DashVector](https://dashvector.console.aliyun.com/)
   - 创建实例，获取 endpoint 和 API Key

2. **配置 DashVector**

   配置参数：
   ```json
   {
     "endpoint": "vrs-cn-xxxxxxxx.dashvector.cn-hangzhou.aliyuncs.com",
     "api_key": "sk-xxxxxxxxxxxxxxxx",
     "DASHVECTOR_ENDPOINT": "vrs-cn-xxxxxxxx.dashvector.cn-hangzhou.aliyuncs.com",
     "DASHVECTOR_API_KEY": "sk-xxxxxxxxxxxxxxxx"
   }
   ```

---

## 推荐方案对比

| 方案 | 适用场景 | 优先级 | 难度 |
|------|---------|--------|------|
| Milvus Lite | 开发测试、POC | ⭐⭐⭐ | ⭐ 简单 |
| Docker Milvus | 生产环境、完整功能 | ⭐⭐ | ⭐⭐ 中等 |
| DashVector | 云端部署、高可用 | ⭐ | ⭐⭐⭐ 需要账号 |

---

## 常见问题

### Q1: Milvus Lite 和完整 Milvus 有什么区别？

**Milvus Lite:**
- 嵌入式版本，数据存储在本地文件
- 适合开发测试
- 功能略有限制（如不支持集群）

**完整 Milvus:**
- 独立服务，支持分布式部署
- 生产级性能
- 功能完整

### Q2: 如何切换不同的向量数据库？

在创建集合时，选择不同的向量数据库配置即可。每个集合可以使用不同的向量数据库。

### Q3: 数据存储在哪里？

- **Milvus Lite**: 本地文件（如 `./milvus_data/demo.db`）
- **Docker Milvus**: Docker volumes（`./volumes/milvus/`）
- **DashVector**: 阿里云

---

## 更多帮助

详细文档：[docs/vector-database-setup.md](docs/vector-database-setup.md)
