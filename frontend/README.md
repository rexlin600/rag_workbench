# RAG Workbench - 前端

基于 React + Ant Design 开发的 RAG Workbench 前端应用。

## 快速开始

### 安装依赖

```bash
npm install
```

### 启动开发服务器

**推荐方式（自动处理 ESLint 缓存）：**

```bash
./start.sh
```

**或直接使用 npm：**

```bash
npm start
```

应用将在 http://localhost:3000 启动。

## ESLint 缓存权限问题

如果遇到 ESLint 缓存权限错误，运行修复脚本：

```bash
./fix-eslint-cache.sh
```

这个脚本会：
1. 删除有问题的 `node_modules/.cache` 目录
2. 创建专用的临时缓存目录 `/tmp/eslint-cache-rag-workbench`
3. 创建 `.env.local` 文件配置环境变量

## 环境变量

项目使用 `.env.local` 文件配置环境变量（已添加到 .gitignore）：

- `ESLINT_CACHE_DIR`: ESLint 缓存目录（默认：/tmp/eslint-cache-rag-workbench）
- `FAST_REFRESH`: 启用快速刷新（默认：true）
- `WDS_SOCKET_HOST`: WebSocket 主机（默认：localhost）
- `WDS_SOCKET_PORT`: WebSocket 端口（默认：3000）

## 热重载

React 开发服务器默认支持热重载（Fast Refresh）：
- 修改代码后自动刷新页面
- 保持组件状态
- CSS 修改立即生效

如果热重载不工作，检查浏览器控制台是否有错误。

## 构建生产版本

```bash
npm run build
```

构建文件将输出到 `build/` 目录。

## 技术栈

- React 18
- React Router 6
- Ant Design 5
- Axios
- React Syntax Highlighter

## 项目结构

```
src/
├── components/        # 公共组件
│   └── Layout/       # 布局组件
├── pages/            # 页面组件
│   ├── FunctionDebug/    # 功能调试页面
│   └── ConfigManage/     # 配置管理页面
└── services/         # API 服务
    └── api.js        # API 接口封装
```
