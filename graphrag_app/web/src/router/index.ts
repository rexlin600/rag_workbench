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
        path: '/chat/feedback-stats',
        name: 'FeedbackStats',
        component: () => import('@/pages/graph-rag/chat/FeedbackStats.vue'),
        meta: { title: '用户反馈分析', menu: 'chat' },
      },
      // graph-rag: RAG 配置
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
      // graph-rag: 评估分析
      {
        path: '/evaluation/eval-history',
        name: 'EvalHistory',
        component: () => import('@/pages/graph-rag/evaluation/EvalHistory.vue'),
        meta: { title: '评估历史', menu: 'evaluation' },
      },
      {
        path: '/evaluation/eval-sets',
        name: 'EvalSetManager',
        component: () => import('@/pages/graph-rag/evaluation/EvalSetManager.vue'),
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
