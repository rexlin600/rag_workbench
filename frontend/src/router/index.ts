import MainLayout from '@/components/layouts/MainLayout.vue'
import { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: MainLayout,
    redirect: '/function-debug/document-load',
    children: [
      // 功能调试
      {
        path: '/function-debug/document-load',
        name: 'DocumentLoad',
        component: () => import('@/views/function-debug/DocumentLoad.vue'),
        meta: { title: '文档加载', menu: 'function-debug' },
      },
      {
        path: '/function-debug/document-chunk',
        name: 'DocumentChunk',
        component: () => import('@/views/function-debug/DocumentChunk.vue'),
        meta: { title: '文档切块', menu: 'function-debug' },
      },
      {
        path: '/function-debug/document-parse',
        name: 'DocumentParse',
        component: () => import('@/views/function-debug/DocumentParse.vue'),
        meta: { title: '文档解析', menu: 'function-debug' },
      },
      {
        path: '/function-debug/document-embed',
        name: 'DocumentEmbed',
        component: () => import('@/views/function-debug/DocumentEmbed.vue'),
        meta: { title: '文档嵌入', menu: 'function-debug' },
      },
      {
        path: '/function-debug/vector-store',
        name: 'VectorStore',
        component: () => import('@/views/function-debug/VectorStore.vue'),
        meta: { title: '向量存储', menu: 'function-debug' },
      },
      {
        path: '/function-debug/document-retrieval',
        name: 'DocumentRetrieval',
        component: () => import('@/views/function-debug/DocumentRetrieval.vue'),
        meta: { title: '文档检索', menu: 'function-debug' },
      },
      // 资源管理
      {
        path: '/resource/loaded-documents',
        name: 'LoadedDocuments',
        component: () => import('@/views/resource/LoadedDocuments.vue'),
        meta: { title: '加载文档管理', menu: 'resource' },
      },
      {
        path: '/resource/chunked-documents',
        name: 'ChunkedDocuments',
        component: () => import('@/views/resource/ChunkedDocuments.vue'),
        meta: { title: '切片文档管理', menu: 'resource' },
      },
      {
        path: '/resource/embedded-documents',
        name: 'EmbeddedDocuments',
        component: () => import('@/views/resource/EmbeddedDocuments.vue'),
        meta: { title: '嵌入文档管理', menu: 'resource' },
      },
      {
        path: '/resource/vector-stores',
        name: 'VectorStores',
        component: () => import('@/views/resource/VectorStores.vue'),
        meta: { title: '向量存储管理', menu: 'resource' },
      },
      // 配置管理
      {
        path: '/config/file-types',
        name: 'FileTypes',
        component: () => import('@/views/config/FileTypes.vue'),
        meta: { title: '文档类型管理', menu: 'config' },
      },
      {
        path: '/config/loaders',
        name: 'Loaders',
        component: () => import('@/views/config/Loaders.vue'),
        meta: { title: '加载器管理', menu: 'config' },
      },
      {
        path: '/config/chunking-strategies',
        name: 'ChunkingStrategies',
        component: () => import('@/views/config/ChunkingStrategies.vue'),
        meta: { title: '切片策略管理', menu: 'config' },
      },
      {
        path: '/config/embedding-models',
        name: 'EmbeddingModels',
        component: () => import('@/views/config/EmbeddingModels.vue'),
        meta: { title: '嵌入模型管理', menu: 'config' },
      },
      {
        path: '/config/rerank-models',
        name: 'RerankModels',
        component: () => import('@/views/config/RerankModels.vue'),
        meta: { title: 'Rerank模型管理', menu: 'config' },
      },
      {
        path: '/config/vector-databases',
        name: 'VectorDatabases',
        component: () => import('@/views/config/VectorDatabases.vue'),
        meta: { title: '向量数据库管理', menu: 'config' },
      },
      {
        path: '/config/llms',
        name: 'LLMs',
        component: () => import('@/views/config/LLMs.vue'),
        meta: { title: 'LLM管理', menu: 'config' },
      },
    ],
  },
]

export default routes
