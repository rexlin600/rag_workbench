import MainLayout from '@/components/layouts/MainLayout.vue'
import { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/pages/auth/Login.vue'),
    meta: { title: '登录' },
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('@/pages/auth/Register.vue'),
    meta: { title: '注册' },
  },
  {
    path: '/',
    component: MainLayout,
    redirect: '/home',
    children: [
      {
        path: 'home',
        name: 'Home',
        component: () => import('@/pages/Home.vue'),
        meta: { title: '首页', menu: '快速访问' },
      },
      // data-hub: 文档加工管道
      {
        path: '/pipeline/document-load',
        name: 'DocumentLoad',
        component: () => import('@/pages/data-hub/pipeline/DocumentLoad.vue'),
        meta: { title: '文档加载', menu: 'pipeline' },
      },
      {
        path: '/pipeline/document-chunk',
        name: 'DocumentChunk',
        component: () => import('@/pages/data-hub/pipeline/DocumentChunk.vue'),
        meta: { title: '文档切块', menu: 'pipeline' },
      },
      {
        path: '/pipeline/document-embed',
        name: 'DocumentEmbed',
        component: () => import('@/pages/data-hub/pipeline/DocumentEmbed.vue'),
        meta: { title: '文档嵌入', menu: 'pipeline' },
      },
      {
        path: '/pipeline/collection-func',
        name: 'CollectionFunc',
        component: () => import('@/pages/data-hub/pipeline/CollectionFunc.vue'),
        meta: { title: '集合功能', menu: 'pipeline' },
      },
      {
        path: '/pipeline/vector-store',
        name: 'VectorStore',
        component: () => import('@/pages/data-hub/pipeline/VectorStore.vue'),
        meta: { title: '向量存储', menu: 'pipeline' },
      },
      {
        path: '/pipeline/vector-retrieval',
        name: 'VectorRetrieval',
        component: () => import('@/pages/data-hub/pipeline/VectorRetrieval.vue'),
        meta: { title: '相似度检索', menu: 'pipeline' },
      },
      // data-hub: 资源管理
      {
        path: '/resource/loaded-documents',
        name: 'LoadedDocuments',
        component: () => import('@/pages/data-hub/resource/LoadedDocuments.vue'),
        meta: { title: '加载文档管理', menu: 'resource' },
      },
      {
        path: '/resource/chunked-documents',
        name: 'ChunkedDocuments',
        component: () => import('@/pages/data-hub/resource/ChunkedDocuments.vue'),
        meta: { title: '切块文档管理', menu: 'resource' },
      },
      {
        path: '/resource/embedded-documents',
        name: 'EmbeddedDocuments',
        component: () => import('@/pages/data-hub/resource/EmbeddedDocuments.vue'),
        meta: { title: '嵌入文档管理', menu: 'resource' },
      },
      {
        path: '/resource/collections',
        name: 'CollectionManage',
        component: () => import('@/pages/data-hub/resource/CollectionManage.vue'),
        meta: { title: '集合资源管理', menu: 'resource' },
      },
      {
        path: '/resource/vector-stores',
        name: 'VectorStores',
        component: () => import('@/pages/data-hub/resource/VectorStores.vue'),
        meta: { title: '向量存储管理', menu: 'resource' },
      },
      // data-hub: 数据管道配置
      {
        path: '/configuration/loaders',
        name: 'Loaders',
        component: () => import('@/pages/data-hub/configuration/Loaders.vue'),
        meta: { title: '加载器管理', menu: 'configuration' },
      },
      {
        path: '/configuration/chunking-strategies',
        name: 'ChunkingStrategies',
        component: () => import('@/pages/data-hub/configuration/ChunkingStrategies.vue'),
        meta: { title: '切块策略管理', menu: 'configuration' },
      },
      {
        path: '/configuration/vector-databases',
        name: 'VectorDatabases',
        component: () => import('@/pages/data-hub/configuration/VectorDatabases.vue'),
        meta: { title: '向量数据库管理', menu: 'configuration' },
      },
      // llm-studio: 模型配置
      {
        path: '/configuration/embedding-models',
        name: 'EmbeddingModels',
        component: () => import('@/pages/llm-studio/EmbeddingModels.vue'),
        meta: { title: '嵌入模型管理', menu: 'configuration' },
      },
      {
        path: '/configuration/rerank-models',
        name: 'RerankModels',
        component: () => import('@/pages/llm-studio/RerankModels.vue'),
        meta: { title: 'Rerank模型管理', menu: 'configuration' },
      },
      {
        path: '/configuration/llm-config',
        name: 'LLMConfig',
        component: () => import('@/pages/llm-studio/LLMConfig.vue'),
        meta: { title: 'LLM模型管理', menu: 'configuration' },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: () => import('@/pages/NotFound.vue'),
    meta: { title: '页面不存在' },
  },
]

export default routes
