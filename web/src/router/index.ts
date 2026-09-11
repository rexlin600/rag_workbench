import MainLayout from '@/components/layouts/MainLayout.vue'
import KnowledgeChat from '@/pages/workbench/KnowledgeChat.vue'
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
    redirect: '/workbench/qna',
    children: [
      {
        path: 'home',
        redirect: '/workbench/qna',
      },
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
        meta: { title: '向量嵌入', menu: 'pipeline' },
      },
      {
        path: '/pipeline/vector-store',
        name: 'VectorStore',
        component: () => import('@/pages/data-hub/pipeline/VectorStore.vue'),
        meta: { title: '向量写入', menu: 'pipeline' },
      },
      {
        path: '/pipeline/collection-func',
        name: 'CollectionFunc',
        component: () => import('@/pages/data-hub/pipeline/CollectionFunc.vue'),
        meta: { title: '集合管理', menu: 'pipeline' },
      },
      {
        path: '/pipeline/similarity-search',
        name: 'SimilaritySearch',
        component: () => import('@/pages/data-hub/pipeline/SimilaritySearch.vue'),
        meta: { title: '检索调试', menu: 'pipeline' },
      },
      {
        path: '/workbench/similarity-search',
        redirect: '/pipeline/similarity-search',
      },
      { path: '/resource/loaded-documents', redirect: '/pipeline/document-load' },
      { path: '/resource/chunked-documents', redirect: '/pipeline/document-chunk' },
      { path: '/resource/embedded-documents', redirect: '/pipeline/document-embed' },
      { path: '/resource/vector-stores', redirect: '/pipeline/vector-store' },
      { path: '/resource/collections', redirect: '/pipeline/collection-func' },
      {
        path: '/workbench/rag-flow',
        redirect: '/workbench/qna',
      },
      {
        path: '/workbench/qna',
        name: 'KnowledgeChat',
        component: KnowledgeChat,
        meta: { title: '知识问答', menu: 'workbench' },
      },
      {
        path: '/workbench/memory-management',
        name: 'MemoryManagement',
        component: () => import('@/pages/workbench/MemoryManagement.vue'),
        meta: { title: '长期记忆', menu: 'qa-config' },
      },
      {
        path: '/evaluation/eval-sets',
        name: 'EvalSetsManage',
        component: () => import('@/pages/evaluation/EvalSetsManage.vue'),
        meta: { title: '评测数据', menu: 'evaluation' },
      },
      {
        path: '/evaluation/eval-sets/:setId/items',
        name: 'EvalSetItemsManage',
        component: () => import('@/pages/evaluation/EvalSetItemsManage.vue'),
        meta: { title: '题目管理', menu: 'evaluation' },
      },
      {
        path: '/evaluation/runs',
        name: 'EvalRunHistory',
        component: () => import('@/pages/evaluation/EvalRunHistory.vue'),
        meta: { title: '评测任务', menu: 'evaluation' },
      },
      {
        path: '/evaluation/analysis',
        name: 'EvalAnalysis',
        component: () => import('@/pages/evaluation/EvalAnalysis.vue'),
        meta: { title: '评测分析', menu: 'evaluation' },
      },
      {
        path: '/workbench/retrieval-quality',
        name: 'RetrievalQualityDashboard',
        component: () => import('@/pages/workbench/RetrievalQualityDashboard.vue'),
        meta: { title: '检索质量', menu: 'evaluation' },
      },
      {
        path: '/ai-config/llm-configs',
        name: 'LLMConfigManage',
        component: () => import('@/pages/ai-config/LLMConfigManage.vue'),
        meta: { title: '大语言模型', menu: 'ai-config' },
      },
      {
        path: '/ai-config/embedding-configs',
        name: 'EmbeddingConfigManage',
        component: () => import('@/pages/ai-config/EmbeddingConfigManage.vue'),
        meta: { title: '嵌入模型', menu: 'ai-config' },
      },
      {
        path: '/ai-config/embedding-models',
        redirect: '/ai-config/embedding-configs',
      },
      {
        path: '/ai-config/vector-databases',
        name: 'VectorDatabaseManage',
        component: () => import('@/pages/ai-config/VectorConfigManage.vue'),
        meta: { title: '向量数据库', menu: 'ai-config' },
      },
      {
        path: '/ai-config/rerank-configs',
        name: 'RerankConfigManage',
        component: () => import('@/pages/ai-config/RerankConfigManage.vue'),
        meta: { title: '重排序模型', menu: 'ai-config' },
      },
      {
        path: '/ai-config/prompt-templates',
        name: 'PromptTemplateManage',
        component: () => import('@/pages/ai-config/PromptTemplateManage.vue'),
        meta: { title: '提示词模版', menu: 'ai-config' },
      },
      {
        path: '/ai-config/web-search-configs',
        name: 'WebSearchConfigManage',
        component: () => import('@/pages/ai-config/WebSearchConfigManage.vue'),
        meta: { title: '联网检索', menu: 'ai-config' },
      },
      {
        path: '/qa-config/chat',
        name: 'ChatConfig',
        component: () => import('@/pages/qa-config/ChatConfig.vue'),
        meta: { title: '问答编排', menu: 'qa-config' },
      },
      { path: '/qa-config/web-search-configs', redirect: '/ai-config/web-search-configs' },
      { path: '/configuration/llm-configs', redirect: '/ai-config/llm-configs' },
      { path: '/configuration/embedding-configs', redirect: '/ai-config/embedding-configs' },
      { path: '/configuration/embedding-models', redirect: '/ai-config/embedding-configs' },
      { path: '/configuration/vector-databases', redirect: '/ai-config/vector-databases' },
      { path: '/configuration/rerank-configs', redirect: '/ai-config/rerank-configs' },
      { path: '/configuration/prompt-templates', redirect: '/ai-config/prompt-templates' },
      { path: '/configuration/qa-defaults', redirect: '/qa-config/chat' },
      { path: '/configuration/web-search-configs', redirect: '/ai-config/web-search-configs' },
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
