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
    redirect: '/chat/document-retrieval',
    children: [
      // 工作台
      {
        path: '/chat/rag-flow',
        name: 'RagFlow',
        component: () => import('@/pages/chat/RagFlowPage.vue'),
        meta: { title: 'RAG 流程编排', menu: 'chat' },
      },
      // 知识问答
      {
        path: '/chat/document-retrieval',
        name: 'DocumentRetrieval',
        component: () => import('@/pages/chat/DocumentRetrieval.vue'),
        meta: { title: '知识问答', menu: 'chat' },
      },
      {
        path: '/chat/feedback-stats',
        name: 'FeedbackStats',
        component: () => import('@/pages/chat/FeedbackStats.vue'),
        meta: { title: '用户反馈分析', menu: 'chat' },
      },
      // 文档加工
      {
        path: '/pipeline/document-load',
        name: 'DocumentLoad',
        component: () => import('@/pages/pipeline/DocumentLoad.vue'),
        meta: { title: '文档加载', menu: 'pipeline' },
      },
      {
        path: '/pipeline/document-chunk',
        name: 'DocumentChunk',
        component: () => import('@/pages/pipeline/DocumentChunk.vue'),
        meta: { title: '文档切块', menu: 'pipeline' },
      },
      {
        path: '/pipeline/document-embed',
        name: 'DocumentEmbed',
        component: () => import('@/pages/pipeline/DocumentEmbed.vue'),
        meta: { title: '文档嵌入', menu: 'pipeline' },
      },
      {
        path: '/pipeline/collection-func',
        name: 'CollectionFunc',
        component: () => import('@/pages/pipeline/CollectionFunc.vue'),
        meta: { title: '集合功能', menu: 'pipeline' },
      },
      {
        path: '/pipeline/vector-store',
        name: 'VectorStore',
        component: () => import('@/pages/pipeline/VectorStore.vue'),
        meta: { title: '向量存储', menu: 'pipeline' },
      },
      {
        path: '/pipeline/vector-retrieval',
        name: 'VectorRetrieval',
        component: () => import('@/pages/pipeline/VectorRetrieval.vue'),
        meta: { title: '相似度检索', menu: 'pipeline' },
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
        path: '/configuration/loaders',
        name: 'Loaders',
        component: () => import('@/pages/configuration/Loaders.vue'),
        meta: { title: '加载器管理', menu: 'configuration' },
      },
      {
        path: '/configuration/chunking-strategies',
        name: 'ChunkingStrategies',
        component: () => import('@/pages/configuration/ChunkingStrategies.vue'),
        meta: { title: '切块策略管理', menu: 'configuration' },
      },
      {
        path: '/configuration/embedding-models',
        name: 'EmbeddingModels',
        component: () => import('@/pages/configuration/EmbeddingModels.vue'),
        meta: { title: '嵌入模型管理', menu: 'configuration' },
      },
      {
        path: '/configuration/rerank-models',
        name: 'RerankModels',
        component: () => import('@/pages/configuration/RerankModels.vue'),
        meta: { title: 'Rerank模型管理', menu: 'configuration' },
      },
      {
        path: '/configuration/vector-databases',
        name: 'VectorDatabases',
        component: () => import('@/pages/configuration/VectorDatabases.vue'),
        meta: { title: '向量数据库管理', menu: 'configuration' },
      },
      {
        path: '/configuration/llm-config',
        name: 'LLMConfig',
        component: () => import('@/pages/configuration/LLMConfig.vue'),
        meta: { title: 'LLM模型管理', menu: 'configuration' },
      },
      {
        path: '/configuration/prompt-templates',
        name: 'PromptTemplateManage',
        component: () => import('@/pages/configuration/PromptTemplateManage.vue'),
        meta: { title: '提示词模板管理', menu: 'configuration' },
      },
      {
        path: '/configuration/qa-defaults',
        name: 'QAConfigDefaults',
        component: () => import('@/pages/configuration/QAConfigDefaults.vue'),
        meta: { title: '知识问答配置', menu: 'configuration' },
      },
      // 评估分析
      {
        path: '/evaluation/eval-history',
        name: 'EvalHistory',
        component: () => import('@/pages/evaluation/EvalHistory.vue'),
        meta: { title: '评估历史', menu: 'evaluation' },
      },
      {
        path: '/evaluation/eval-sets',
        name: 'EvalSetManager',
        component: () => import('@/pages/evaluation/EvalSetManager.vue'),
        meta: { title: '评估数据集', menu: 'evaluation' },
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
