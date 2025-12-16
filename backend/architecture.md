# RAG Workbench 架构设计

## 系统架构

RAG Workbench 采用前后端分离的架构：

- **前端**: React + Ant Design
- **后端**: FastAPI (Python)
- **数据存储**: 文件系统（JSON 格式）

## 目录结构

详见项目根目录的 README.md

## 核心模块

### 后端模块

1. **app/api/v1/**: API 路由层
   - `config.py`: 配置管理路由
   - `parse.py`: 文档解析路由
   - `load.py`: 文档加载路由
   - `chunk.py`: 文档分片路由
   - `embed.py`: 文档嵌入路由
   - `vector.py`: 向量存储路由
   - `search.py`: 相似度检索路由

2. **app/core/**: 核心业务逻辑层
   - `parsing/`: 文档解析服务
   - `loading/`: 文档加载服务
   - `chunking/`: 文档分片服务
   - `embedding/`: 文档嵌入服务
   - `vector/`: 向量存储服务
   - `search/`: 相似度检索服务

3. **app/services/**: 业务服务层
   - `config_service.py`: 配置管理服务

4. **app/utils/**: 工具函数
   - `logger.py`: 日志配置
   - `file_utils.py`: 文件操作工具

### 前端模块

1. **api/**: API 调用层
   - `client.js`: Axios 客户端配置
   - `config.js`: 配置管理 API
   - `parse.js`: 文档解析 API
   - `load.js`: 文档加载 API
   - `chunk.js`: 文档分片 API
   - `embed.js`: 文档嵌入 API
   - `vector.js`: 向量存储 API
   - `search.js`: 相似度检索 API

2. **pages/**: 页面组件
   - `FunctionDebug/`: 功能调试页面
   - `ConfigManage/`: 配置管理页面
   - `ResourceManage/`: 资源管理页面

3. **components/**: 可复用组件
4. **hooks/**: 自定义 Hooks
5. **utils/**: 工具函数

## 数据流

1. 用户在前端操作
2. 前端调用 API
3. 后端处理请求
4. 后端调用核心服务
5. 服务处理业务逻辑
6. 返回结果给前端

## 配置管理

所有配置存储在 `config/` 目录下的 YAML 文件中，通过 `ConfigService` 统一管理。

