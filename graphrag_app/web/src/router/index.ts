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
    path: '/home',
    redirect: '/chat/rag-flow',
  },
  {
    path: '/',
    component: MainLayout,
    redirect: '/chat/rag-flow',
    children: [
      // graph-rag: 知识问答
      {
        path: '/chat/rag-flow',
        name: 'RagFlow',
        component: () => import('@/pages/graph-rag/chat/RagFlowPage.vue'),
        meta: { title: 'RAG 流程编排', menu: 'chat' },
      },
      {
        path: '/chat/document-retrieval',
        name: 'DocumentRetrieval',
        component: () => import('@/pages/graph-rag/chat/DocumentRetrieval.vue'),
        meta: { title: '知识问答', menu: 'chat' },
      },
      {
        path: '/chat/similarity-search',
        name: 'SimilaritySearch',
        component: () => import('@/pages/graph-rag/chat/SimilaritySearch.vue'),
        meta: { title: '相似度检索', menu: 'chat' },
      },
      {
        path: '/chat/retrieval-quality',
        name: 'RetrievalQualityDashboard',
        component: () => import('@/pages/graph-rag/chat/RetrievalQualityDashboard.vue'),
        meta: { title: '检索质量看板', menu: 'chat' },
      },
      {
        path: '/chat/memory-management',
        name: 'MemoryManagement',
        component: () => import('@/pages/graph-rag/chat/MemoryManagement.vue'),
        meta: { title: '长期记忆管理', menu: 'chat' },
      },
      // graph-rag: RAG 配置
      {
        path: '/configuration/embedding-configs',
        name: 'EmbeddingConfigManage',
        component: () => import('@/pages/graph-rag/configuration/EmbeddingConfigManage.vue'),
        meta: { title: 'Embedding 配置', menu: 'configuration' },
      },
      {
        path: '/configuration/vector-databases',
        name: 'VectorDatabaseManage',
        component: () => import('@/pages/graph-rag/configuration/VectorDatabaseManage.vue'),
        meta: { title: 'Vector 配置', menu: 'configuration' },
      },
      {
        path: '/configuration/rerank-configs',
        name: 'RerankConfigManage',
        component: () => import('@/pages/graph-rag/configuration/RerankConfigManage.vue'),
        meta: { title: 'Rerank 配置', menu: 'configuration' },
      },
      {
        path: '/configuration/llm-configs',
        name: 'LLMConfigManage',
        component: () => import('@/pages/graph-rag/configuration/LLMConfigManage.vue'),
        meta: { title: 'LLM 配置', menu: 'configuration' },
      },
      {
        path: '/configuration/prompt-templates',
        name: 'PromptTemplateManage',
        component: () => import('@/pages/graph-rag/configuration/PromptTemplateManage.vue'),
        meta: { title: '提示词模板管理', menu: 'configuration' },
      },
      {
        path: '/configuration/qa-defaults',
        name: 'QAConfigDefaults',
        component: () => import('@/pages/graph-rag/configuration/QAConfigDefaults.vue'),
        meta: { title: '知识问答配置', menu: 'configuration' },
      },
      {
        path: '/configuration/web-search-configs',
        name: 'WebSearchConfigManage',
        component: () => import('@/pages/graph-rag/configuration/WebSearchConfigManage.vue'),
        meta: { title: 'Web Search 配置', menu: 'configuration' },
      },
      // 评估子系统
      {
        path: '/evaluation/runs',
        name: 'EvalRunHistory',
        component: () => import('@/pages/graph-rag/evaluation/EvalRunHistory.vue'),
        meta: { title: '评测任务', menu: 'evaluation' },
      },
      {
        path: '/evaluation/eval-sets',
        name: 'EvalSetsManage',
        component: () => import('@/pages/graph-rag/evaluation/EvalSetsManage.vue'),
        meta: { title: '评测数据集', menu: 'evaluation' },
      },
      {
        path: '/evaluation/analysis',
        name: 'EvalAnalysis',
        component: () => import('@/pages/graph-rag/evaluation/EvalAnalysis.vue'),
        meta: { title: '指标分析', menu: 'evaluation' },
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
