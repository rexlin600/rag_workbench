# RAG Workbench

一个功能完整的 RAG（检索增强生成）工作台，提供可视化的文档处理、向量化、存储和检索功能。

## 项目结构

```
rag-workbench/
├── frontend/                    # React 前端应用
│   ├── src/
│   │   ├── api/                # API 调用层
│   │   │   ├── client.js        # Axios 客户端配置
│   │   │   ├── config.js        # 配置管理 API
│   │   │   ├── parse.js         # 文档解析 API
│   │   │   ├── load.js          # 文档加载 API
│   │   │   ├── chunk.js         # 文档分片 API
│   │   │   ├── embed.js         # 文档嵌入 API
│   │   │   ├── vector.js        # 向量存储 API
│   │   │   ├── search.js        # 相似度检索 API
│   │   │   └── index.js         # API 统一导出
│   │   ├── components/          # 可复用组件
│   │   │   └── Layout/          # 布局组件
│   │   ├── pages/               # 页面组件
│   │   │   ├── FunctionDebug/   # 功能调试页面
│   │   │   ├── ConfigManage/    # 配置管理页面
│   │   │   └── ResourceManage/  # 资源管理页面
│   │   ├── hooks/               # 自定义 Hooks
│   │   ├── utils/               # 工具函数
│   │   └── styles/              # 样式文件
│   ├── scripts/                 # 前端脚本
│   ├── public/                  # 静态资源
│   └── package.json
│
├── backend/                     # FastAPI 后端服务
│   ├── app/                     # 应用核心代码
│   │   ├── api/                 # API 路由
│   │   │   └── v1/              # API 版本1
│   │   │       ├── config.py    # 配置管理路由
│   │   │       ├── parse.py     # 文档解析路由
│   │   │       ├── load.py      # 文档加载路由
│   │   │       ├── chunk.py     # 文档分片路由
│   │   │       ├── embed.py     # 文档嵌入路由
│   │   │       ├── vector.py    # 向量存储路由
│   │   │       └── search.py    # 相似度检索路由
│   │   ├── core/                # 核心业务逻辑
│   │   │   ├── parsing/         # 解析服务
│   │   │   ├── loading/         # 加载服务
│   │   │   ├── chunking/        # 分片服务
│   │   │   ├── embedding/       # 嵌入服务
│   │   │   ├── vector/          # 向量存储服务
│   │   │   └── search/         # 检索服务
│   │   ├── models/              # 数据模型（Pydantic）
│   │   ├── services/            # 业务服务层
│   │   ├── utils/               # 工具函数
│   │   ├── config.py            # 应用配置
│   │   └── api/                 # API 依赖注入
│   │       └── deps.py
│   ├── tests/                   # 测试代码
│   ├── scripts/                 # 后端脚本
│   ├── config/                  # 配置文件（YAML格式）
│   │   ├── loading_config.yaml  # 文档加载配置
│   │   ├── parsing_config.yaml  # 文档解析工具配置
│   │   ├── chunking_strategies.yaml
│   │   ├── embedding_models.yaml
│   │   ├── rerank_models.yaml
│   │   └── vector_databases.yaml
│   ├── data/                    # 数据目录（运行时生成）
│   │   ├── 01_load_documents/   # 已加载的文档
│   │   ├── 02_chunk_documents/  # 已分块的文档
│   │   ├── 03_embedding_documents/  # 生成的嵌入向量
│   │   ├── 04_vector_collections/  # 向量集合
│   │   └── temp/                # 临时文件
│   ├── main.py                  # 应用入口
│   └── requirements.txt
│
├── docs/                        # 项目文档
│   ├── architecture.md          # 架构设计文档
│   ├── api/                     # API 文档
│   ├── development/             # 开发文档
│   └── deployment/              # 部署文档
│
├── scripts/                     # 项目级脚本
│   ├── setup.sh                 # 项目初始化脚本
│   └── clean.sh                 # 清理脚本
│
├── .env.example                 # 环境变量示例
└── README.md
```

## 功能特性

### 功能调试模块

1. **文档解析** - 支持多种文档类型和解析工具
2. **文档加载** - 上传并加载文档，保存到数据目录
3. **文档分片** - 多种分片策略，可配置参数
4. **文档嵌入** - 支持多个嵌入模型提供商
5. **向量存储** - 支持多种向量数据库
6. **相似度检索** - 配置化检索参数

### 配置管理模块

1. **文档类型配置** - 查看支持的文档类型
2. **文档解析配置** - 查看解析工具配置
3. **文档分片配置** - 查看分片策略配置
4. **嵌入模型配置** - 查看嵌入模型提供商和模型列表
5. **向量数据库配置** - 查看向量数据库和索引模式

## 快速开始

### 项目初始化

```bash
# 运行初始化脚本
./scripts/setup.sh
```

### 后端启动

```bash
cd backend
pip install -r requirements.txt
python main.py
```

后端服务将在 http://localhost:4000 启动。

### 前端启动

```bash
cd frontend
npm install
npm start
```

前端应用将在 http://localhost:3000 启动。

## 配置说明

所有配置都存储在 `backend/config/` 目录下的 YAML 文件中：

- `loading_config.yaml` - 文档加载配置（包含加载器和支持的文档类型）
- `parsing_config.yaml` - 文档解析工具配置
- `chunking_strategies.yaml` - 文档分片策略配置
- `embedding_models.yaml` - 嵌入模型配置
- `rerank_models.yaml` - 重排序模型配置
- `vector_databases.yaml` - 向量数据库配置

注意：文档类型信息现在从 `loading_config.yaml` 中动态提取，不再需要单独的 `document_types.yaml` 文件。

## 环境变量

项目使用环境变量进行配置，详见：

- 项目根目录：`.env.example`
- 后端：`backend/.env.example`
- 前端：`frontend/.env.example`

复制示例文件为 `.env` 或 `.env.local` 并修改相应配置。

## 使用流程

1. **文档解析**：上传文件 → 选择解析工具 → 选择解析模式 → 解析并预览
2. **文档加载**：上传文件 → 选择解析工具 → 加载并保存
3. **文档分片**：选择已加载文档 → 选择分片策略 → 配置参数 → 执行分片
4. **文档嵌入**：选择文档 → 选择提供商 → 选择模型 → 生成嵌入
5. **向量存储**：选择嵌入文件 → 选择向量数据库 → 选择索引模式 → 入库
6. **相似度检索**：输入查询 → 选择向量数据 → 配置参数 → 检索

## 技术栈

### 前端
- React 18
- React Router 6
- Ant Design 5
- Axios

### 后端
- FastAPI
- Python 3.8+

## 开发文档

- [架构设计](./docs/architecture.md)
- [开发环境搭建](./docs/development/setup.md)

## 许可证

MIT License
