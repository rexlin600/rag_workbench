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
    redirect: '/workbench/rag-flow',
  },
  {
    path: '/',
    component: MainLayout,
    redirect: '/workbench/rag-flow',
    children: [
      // workbench: 工作台
      {
        path: '/workbench/rag-flow',
        name: 'RagFlow',
        component: () => import('@/pages/workbench/RagFlow.vue'),
        meta: { title: 'RAG 流程编排', menu: 'workbench' },
      },
      {
        path: '/workbench/qna',
        name: 'KnowledgeChat',
        component: () => import('@/pages/workbench/KnowledgeChat.vue'),
        meta: { title: '知识问答', menu: 'workbench' },
      },
      {
        path: '/workbench/similarity-search',
        name: 'SimilaritySearch',
        component: () => import('@/pages/workbench/SimilaritySearch.vue'),
        meta: { title: '相似度检索', menu: 'workbench' },
      },
      {
        path: '/workbench/retrieval-quality',
        name: 'RetrievalQualityDashboard',
        component: () => import('@/pages/workbench/RetrievalQualityDashboard.vue'),
        meta: { title: '检索质量看板', menu: 'workbench' },
      },
      {
        path: '/workbench/memory-management',
        name: 'MemoryManagement',
        component: () => import('@/pages/workbench/MemoryManagement.vue'),
        meta: { title: '长期记忆管理', menu: 'workbench' },
      },
      // RAG 配置
      {
        path: '/configuration/embedding-configs',
        name: 'EmbeddingConfigManage',
        component: () => import('@/pages/configuration/EmbeddingConfigManage.vue'),
        meta: { title: 'Embedding 配置', menu: 'configuration' },
      },
      {
        path: '/configuration/vector-databases',
        name: 'VectorDatabaseManage',
        component: () => import('@/pages/configuration/VectorConfigManage.vue'),
        meta: { title: 'Vector 配置', menu: 'configuration' },
      },
      {
        path: '/configuration/rerank-configs',
        name: 'RerankConfigManage',
        component: () => import('@/pages/configuration/RerankConfigManage.vue'),
        meta: { title: 'Rerank 配置', menu: 'configuration' },
      },
      {
        path: '/configuration/llm-configs',
        name: 'LLMConfigManage',
        component: () => import('@/pages/configuration/LLMConfigManage.vue'),
        meta: { title: 'LLM 配置', menu: 'configuration' },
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
        component: () => import('@/pages/configuration/QAConfigDefault.vue'),
        meta: { title: '知识问答配置', menu: 'configuration' },
      },
      {
        path: '/configuration/web-search-configs',
        name: 'WebSearchConfigManage',
        component: () => import('@/pages/configuration/WebSearchConfigManage.vue'),
        meta: { title: 'Web Search 配置', menu: 'configuration' },
      },
      // 评估子系统
      {
        path: '/evaluation/runs',
        name: 'EvalRunHistory',
        component: () => import('@/pages/evaluation/EvalRunHistory.vue'),
        meta: { title: '评测任务', menu: 'evaluation' },
      },
      {
        path: '/evaluation/eval-sets',
        name: 'EvalSetsManage',
        component: () => import('@/pages/evaluation/EvalSetsManage.vue'),
        meta: { title: '评测数据集', menu: 'evaluation' },
      },
      {
        path: '/evaluation/analysis',
        name: 'EvalAnalysis',
        component: () => import('@/pages/evaluation/EvalAnalysis.vue'),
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
