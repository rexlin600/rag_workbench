# RAG Workbench Web

基于 Vue 3 + Vite + Tailwind CSS + Shadcn-vue 构建的前端应用。

## 技术栈

- **Vue 3** - 渐进式 JavaScript 框架
- **Vite** - 下一代前端构建工具
- **TypeScript** - 类型安全的 JavaScript
- **Vue Router** - 官方路由管理器
- **Tailwind CSS** - 实用优先的 CSS 框架
- **Shadcn-vue** - 高质量的 Vue 组件库
- **Axios** - HTTP 客户端
- **Lucide Vue Next** - 图标库

## 项目结构

```
web/
├── public/                 # 静态资源 (favicon 等)
├── src/
│   ├── styles/            # 全局样式文件
│   ├── components/        # 🧩 公共组件
│   │   ├── layouts/      # 布局组件
│   │   └── ui/           # Shadcn-vue 组件（通过 CLI 添加）
│   ├── pages/            # 📄 页面级组件 (对应路由)
│   │   ├── function/     # 功能调试页面
│   │   ├── resource/     # 资源管理页面
│   │   └── config/       # 配置管理页面
│   ├── router/           # 🛣️ 路由配置
│   │   └── index.ts
│   ├── services/         # 📡 Axios 请求封装 (对接后端)
│   │   ├── axios.ts      # 拦截器配置
│   │   └── index.ts      # API 统一导出
│   ├── composables/      # 🔧 组合式函数 (useToast 等)
│   ├── utils/            # 🔧 工具函数
│   │   ├── cn.ts         # Shadcn-vue 工具函数
│   │   ├── colorUtils.ts # 颜色工具
│   │   ├── formatters.ts # 格式化工具
│   │   ├── parameterConverter.ts # 参数转换工具
│   │   └── index.ts      # 统一导出
│   ├── types/            # TypeScript 类型定义
│   ├── App.vue           # 根组件
│   └── main.ts           # 入口文件
├── config/                # 配置文件目录
│   ├── tailwind.config.js    # Tailwind CSS 配置
│   ├── postcss.config.js     # PostCSS 配置
│   └── eslint.config.js      # ESLint 配置
├── components.json       # Shadcn-vue 配置
├── package.json          # 前端依赖列表
├── tsconfig.json         # TypeScript 配置
├── vite.config.ts        # Vite 构建配置
└── index.html            # HTML 入口
```

## 页面结构

### 一、功能调试
1. 文档加载
2. 文档切块
3. 文档解析
4. 文档嵌入
5. 向量存储
6. 文档检索

### 二、资源管理
1. 加载文档管理
2. 切块文档管理
3. 嵌入文档管理
4. 向量存储管理

### 三、配置管理
1. 文档类型管理
2. 加载器管理
3. 切片策略管理
4. 嵌入模型管理
5. Rerank模型管理
6. 向量数据库管理
7. LLM管理

## 开发

### 安装依赖

```bash
npm install
# 或
pnpm install
# 或
yarn install
```

### 启动开发服务器

```bash
npm run dev
# 或
pnpm dev
# 或
yarn dev
```

### 构建生产版本

```bash
npm run build
# 或
pnpm build
# 或
yarn build
```

### 预览生产构建

```bash
npm run preview
# 或
pnpm preview
# 或
yarn preview
```

## 环境变量

创建 `.env` 文件配置环境变量：

```env
VITE_API_URL=http://localhost:4000
```

## Shadcn-vue 组件

Shadcn-vue 是通过 CLI 工具使用的，组件会直接添加到你的项目中。添加组件：

```bash
# 使用 pnpm (推荐)
pnpm dlx shadcn-vue@latest add button

# 或使用 npm
npx shadcn-vue@latest add button

# 使用 Radix Vue 版本（如果默认是 Reka UI）
pnpm dlx shadcn-vue@radix add button
```

首次使用前，确保 `components.json` 配置文件已正确设置（已在项目中配置好）。

更多组件和使用说明请参考 [Shadcn-vue 文档](https://www.shadcn-vue.com/)。
