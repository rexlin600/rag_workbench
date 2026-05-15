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
    redirect: '/function/document-retrieval',
    children: [
      // 文档加工
      {
        path: '/function/document-load',
        name: 'DocumentLoad',
        component: () => import('@/pages/workflow/DocumentLoad.vue'),
        meta: { title: '文档加载', menu: 'function' },
      },
      {
        path: '/function/document-chunk',
        name: 'DocumentChunk',
        component: () => import('@/pages/workflow/DocumentChunk.vue'),
        meta: { title: '文档切块', menu: 'function' },
      },
      {
        path: '/function/document-embed',
        name: 'DocumentEmbed',
        component: () => import('@/pages/workflow/DocumentEmbed.vue'),
        meta: { title: '文档嵌入', menu: 'function' },
      },
      {
        path: '/function/collection-func',
        name: 'CollectionFunc',
        component: () => import('@/pages/workflow/CollectionFunc.vue'),
        meta: { title: '集合功能', menu: 'function' },
      },
      {
        path: '/function/vector-store',
        name: 'VectorStore',
        component: () => import('@/pages/workflow/VectorStore.vue'),
        meta: { title: '向量存储', menu: 'function' },
      },
      {
        path: '/function/vector-retrieval',
        name: 'VectorRetrieval',
        component: () => import('@/pages/workflow/VectorRetrieval.vue'),
        meta: { title: '相似度检索', menu: 'function' },
      },
      {
        path: '/function/document-retrieval',
        name: 'DocumentRetrieval',
        component: () => import('@/pages/workflow/DocumentRetrieval.vue'),
        meta: { title: '知识问答', menu: 'function' },
      },
      {
        path: '/function/eval-history',
        name: 'EvalHistory',
        component: () => import('@/pages/workflow/EvalHistory.vue'),
        meta: { title: '评估历史', menu: 'eval' },
      },
      {
        path: '/function/eval-sets',
        name: 'EvalSetManager',
        component: () => import('@/pages/workflow/EvalSetManager.vue'),
        meta: { title: '评估数据集', menu: 'eval' },
      },
      {
        path: '/function/feedback-stats',
        name: 'FeedbackStats',
        component: () => import('@/pages/workflow/FeedbackStats.vue'),
        meta: { title: '用户反馈分析', menu: 'eval' },
      },
      // 资源管理
      {
        path: '/resource/loaded-documents',
        name: 'LoadedDocuments',
        component: () => import('@/pages/resource/LoadedDocuments.vue'),
        meta: { title: '加载文档管理', menu: 'resource' },
      },
      {
        path: '/resource/chunked-documents',
        name: 'ChunkedDocuments',
        component: () => import('@/pages/resource/ChunkedDocuments.vue'),
        meta: { title: '切块文档管理', menu: 'resource' },
      },
      {
        path: '/resource/embedded-documents',
        name: 'EmbeddedDocuments',
        component: () => import('@/pages/resource/EmbeddedDocuments.vue'),
        meta: { title: '嵌入文档管理', menu: 'resource' },
      },
      {
        path: '/resource/collections',
        name: 'CollectionManage',
        component: () => import('@/pages/resource/CollectionManage.vue'),
        meta: { title: '集合资源管理', menu: 'resource' },
      },
      {
        path: '/resource/vector-stores',
        name: 'VectorStores',
        component: () => import('@/pages/resource/VectorStores.vue'),
        meta: { title: '向量存储管理', menu: 'resource' },
      },
      // 配置管理
      {
        path: '/config/loaders',
        name: 'Loaders',
        component: () => import('@/pages/config/Loaders.vue'),
        meta: { title: '加载器管理', menu: 'config' },
      },
      {
        path: '/config/chunking-strategies',
        name: 'ChunkingStrategies',
        component: () => import('@/pages/config/ChunkingStrategies.vue'),
        meta: { title: '切块策略管理', menu: 'config' },
      },
      {
        path: '/config/embedding-models',
        name: 'EmbeddingModels',
        component: () => import('@/pages/config/EmbeddingModels.vue'),
        meta: { title: '嵌入模型管理', menu: 'config' },
      },
      {
        path: '/config/rerank-models',
        name: 'RerankModels',
        component: () => import('@/pages/config/RerankModels.vue'),
        meta: { title: 'Rerank模型管理', menu: 'config' },
      },
      {
        path: '/config/vector-databases',
        name: 'VectorDatabases',
        component: () => import('@/pages/config/VectorDatabases.vue'),
        meta: { title: '向量数据库管理', menu: 'config' },
      },
      {
        path: '/config/llm-config',
        name: 'LLMConfig',
        component: () => import('@/pages/config/LLMConfig.vue'),
        meta: { title: 'LLM模型管理', menu: 'config' },
      },
      {
        path: '/config/prompt-templates',
        name: 'PromptTemplateManage',
        component: () => import('@/pages/config/PromptTemplateManage.vue'),
        meta: { title: '提示词模板管理', menu: 'config' },
      },
      {
        path: '/config/qa-defaults',
        name: 'QAConfigDefaults',
        component: () => import('@/pages/config/QAConfigDefaults.vue'),
        meta: { title: '知识问答配置', menu: 'config' },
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
