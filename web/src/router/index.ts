import MainLayout from '@/components/layouts/MainLayout.vue'
import { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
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
        path: '/pipeline/graph-build',
        name: 'GraphBuild',
        component: () => import('@/pages/data-hub/pipeline/GraphBuild.vue'),
        meta: { title: '图谱构建', menu: 'pipeline' },
      },
      {
        path: '/pipeline/graph-explore',
        name: 'GraphExplore',
        component: () => import('@/pages/data-hub/pipeline/GraphExplore.vue'),
        meta: { title: '图谱浏览', menu: 'pipeline' },
      },
      {
        path: '/pipeline/graph-schema',
        name: 'GraphSchemaManage',
        component: () => import('@/pages/data-hub/pipeline/GraphSchemaManage.vue'),
        meta: { title: '图谱词表', menu: 'pipeline' },
      },
      {
        path: '/pipeline/vector-store',
        redirect: '/pipeline/collection-func',
      },
      {
        path: '/pipeline/collection-func',
        name: 'CollectionFunc',
        component: () => import('@/pages/data-hub/pipeline/CollectionFunc.vue'),
        meta: { title: '集合管理', menu: 'pipeline' },
      },
      { path: '/resource/loaded-documents', redirect: '/pipeline/document-load' },
      { path: '/resource/chunked-documents', redirect: '/pipeline/document-chunk' },
      { path: '/resource/embedded-documents', redirect: '/pipeline/document-embed' },
      { path: '/resource/vector-stores', redirect: '/pipeline/vector-store' },
      { path: '/resource/collections', redirect: '/pipeline/collection-func' },
      {
        path: '/workbench/qna',
        name: 'KnowledgeChat',
        component: () => import('@/pages/workbench/KnowledgeChat.vue'),
        meta: { title: '知识问答', menu: 'workbench' },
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
