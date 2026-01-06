# RAG Workbench

<div align="center">

**一个全栈 RAG (检索增强生成) 工作流管理平台**

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![Vue](https://img.shields.io/badge/vue-3.5-brightgreen.svg)](https://vuejs.org/)

提供完整的文档加载、分块、嵌入、向量存储和检索功能的可视化操作界面

</div>

---

## 目录

- [功能特性](#功能特性)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [项目结构](#项目结构)
- [开发指南](#开发指南)
- [部署](#部署)
- [路线图](#路线图)
- [贡献指南](#贡献指南)
- [许可证](#许可证)

---

## 功能特性

### 文档处理
- 多格式文档加载器（PDF、Word、PPT、Excel、CSV、JSON、HTML、Markdown、TXT、XML）
- 可插拔的分块策略（无分块、简单分块、分层分块）
- 灵活的文档解析和管理

### 向量化与存储
- 多种嵌入模型支持（HuggingFace、阿里云、BGE）
- 向量数据库集成（Milvus）
- Collection 管理和检索功能

### 可视化界面
- 直观的 Web UI 用于配置和操作
- 实时任务执行和进度监控
- 资源管理（已加载、已分块、已嵌入文档）
- 配置管理（加载器、策略、模型、数据库）

### 架构设计
- **策略模式**：可扩展的文档处理策略
- **工厂模式**：灵活的组件创建
- **前后端分离**：RESTful API 设计
- **异步处理**：高性能的异步 I/O 操作

---

## 技术栈

### 后端
- **框架**：FastAPI
- **数据库**：MySQL + SQLModel (async)
- **向量数据库**：Milvus
- **Python 版本**：>= 3.10, < 3.13
- **包管理**：uv

### 前端
- **框架**：Vue 3 (Composition API)
- **构建工具**：Vite
- **UI 库**：Shadcn-vue + Tailwind CSS
- **状态管理**：Pinia
- **类型安全**：TypeScript

---

## 快速开始

### 前置要求

- Python >= 3.10
- Node.js >= 18
- MySQL >= 8.0
- Docker & Docker Compose (用于 Milvus)

### 1. 克隆项目

```bash
git clone <repository-url>
cd rag_workbench
```

### 2. 安装依赖

使用项目提供的安装脚本：

```bash
./scripts/install.sh
```

或手动安装：

```bash
# 后端依赖
cd api
uv sync

# 前端依赖
cd ../web
npm install
```

### 3. 配置环境变量

#### 后端配置 (`api/.env`)

```bash
# 从项目根目录执行
cp api/.env.example api/.env
```

编辑 `api/.env` 文件，配置数据库连接：

```env
# 必需配置
DB_HOST=localhost
DB_PORT=3306
DB_USER=your_user
DB_PASSWORD=your_password
DB_NAME=rag_workbench

# 可选配置
HOST=0.0.0.0
PORT=4000
DEBUG=false
```

#### 前端配置 (`web/.env`)

```bash
cd web
cp .env.example .env
```

编辑 `.env` 文件：

```env
VITE_API_URL=http://localhost:4000
```

### 4. 初始化数据库

```bash
cd api
uv run python -m src.db.session init_db
```

这将创建必要的数据库表并插入默认配置数据。

### 5. 启动向量数据库 (Milvus)

```bash
cd api/docker/milvus-standalone
docker-compose up -d
```

访问 Attu 管理界面：http://localhost:3001

### 6. 启动服务

使用便捷脚本：

```bash
# 从项目根目录
./scripts/start.sh
```

或手动启动：

```bash
# 启动后端 (端口 4000)
cd api
uv run uvicorn src.main:app --host 0.0.0.0 --port 4000 --reload

# 启动前端 (端口 5173)
cd web
npm run dev
```

### 7. 访问应用

- **前端应用**：http://localhost:5173
- **API 文档 (Swagger)**：http://localhost:4000/docs
- **API 文档 (ReDoc)**：http://localhost:4000/redoc
- **Milvus 管理界面**：http://localhost:3001

---

## 项目结构

```
rag_workbench/
├── api/                    # 后端 FastAPI 应用
│   ├── src/
│   │   ├── controller/    # API 路由控制器
│   │   ├── models/        # SQLModel 数据库模型
│   │   ├── schemas/       # Pydantic 模式
│   │   ├── services/      # 业务逻辑服务层
│   │   │   ├── workflow/  # 核心 RAG 工作流
│   │   │   │   ├── loaders/    # 文档加载器
│   │   │   │   ├── chunks/     # 分块策略
│   │   │   │   ├── embedding/  # 嵌入模型
│   │   │   │   ├── store/      # 向量存储
│   │   │   │   └── collection/ # 集合管理
│   │   │   ├── config/    # 配置管理
│   │   │   └── resource/  # 资源管理
│   │   ├── core/          # 核心配置
│   │   └── utils/         # 工具函数
│   ├── config/            # 配置文件（环境变量等）
│   └── tests/             # 测试文件
├── web/                   # 前端 Vue 应用
│   ├── src/
│   │   ├── pages/         # 页面组件
│   │   ├── components/    # 可复用组件
│   │   ├── services/      # API 客户端
│   │   ├── composables/   # Vue 组合式函数
│   │   ├── router/        # 路由配置
│   │   ├── types/         # TypeScript 类型定义
│   │   ├── utils/         # 工具函数
│   │   └── styles/        # 全局样式
│   ├── config/            # 配置文件
│   └── public/            # 静态资源
├── data/                  # 数据目录
│   ├── db/                # 数据库文件
│   ├── logs/              # 日志文件
│   ├── temp/              # 临时文件
│   └── docs/              # 文档资源
├── scripts/               # 安装和管理脚本
├── deploy/                # 部署配置
└── README.md              # 项目说明
```

---

## 开发指南

### 添加新的文档加载器

1. 在 `api/src/services/function/loaders/strategies/` 创建新策略
2. 实现加载器接口（继承基类）
3. 在工厂中注册：`api/src/services/function/loaders/factory/`
4. 通过 API 或数据库添加配置

### 添加新的前端页面

1. 在 `web/src/views/<domain>/` 创建组件
2. 在 `web/src/router/index.ts` 添加路由
3. 如需要，在 `web/src/api/` 添加 API 客户端
4. 使用 `web/src/components/ui/` 中的现有 UI 组件

### 代码风格

**后端：**
- 使用异步/等待处理所有数据库操作
- 遵循 PEP 8 规范
- 使用类型注解
- API 路由使用 `/api/v1` 前缀

**前端：**
- 使用 Vue 3 Composition API (`<script setup lang="ts">`)
- 使用 TypeScript 定义接口
- 使用 Shadcn-vue 组件库
- 通过 `src/api/axios.ts` 的集中式 axios 实例进行 API 调用

### 测试

使用 `example-docs/` 中的示例文档测试 RAG 工作流：

1. 加载文档
2. 分块
3. 嵌入
4. 存储
5. 检索

---

## 部署

### 生产环境配置

1. **设置环境变量**：使用生产环境的配置
2. **构建前端**：`cd web && npm run build`
3. **使用 Gunicorn/Uvicorn** 运行后端
4. **使用 Nginx/Caddy** 作为反向代理
5. **配置 Milvus 集群** 用于生产环境

### Docker 部署

```bash
# 构建并启动所有服务
docker-compose up -d
```

---

## 路线图

- [ ] 支持更多向量数据库（Chroma, Qdrant, Weaviate）
- [ ] 添加更多嵌入模型（OpenAI, Cohere）
- [ ] 实现高级分块策略（语义分块、父子分块）
- [ ] 添加用户认证和权限管理
- [ ] 支持多租户
- [ ] 添加 API 速率限制
- [ ] 实现任务队列和异步处理
- [ ] 添加监控和日志聚合
- [ ] 编写单元测试和集成测试
- [ ] CI/CD 流水线

---

## 常见问题

### Q: Intel Mac 上 torch 安装失败？

A: 对于 Intel Mac，`uv sync --extra embedding` 可能失败。可以：
- 使用阿里云嵌入策略（不需要 torch）
- 或手动安装 torch

### Q: 如何重置数据库？

A: 运行 `uv run python -m src.db.session init_db` 重新初始化数据库

### Q: Milvus 连接失败？

A: 确保 Docker 容器正在运行：`docker ps | grep milvus`

---

## 贡献指南

我们欢迎所有形式的贡献！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

请确保：
- 代码符合项目的代码风格
- 添加必要的测试
- 更新相关文档

---

## 联系方式

如有问题或建议，请通过以下方式联系：

- 提交 Issue
- 发起 Discussion
- Pull Request

---

## 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

---

## 致谢

感谢以下开源项目：

- [FastAPI](https://fastapi.tiangolo.com/)
- [Vue.js](https://vuejs.org/)
- [Milvus](https://milvus.io/)
- [LangChain](https://langchain.com/)
- [Shadcn-vue](https://www.shadcn-vue.com/)

---

<div align="center">

**⭐ 如果这个项目对你有帮助，请给它一个星标！**

</div>
