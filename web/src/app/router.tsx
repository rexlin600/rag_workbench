import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/app/layout/AppShell'
import { ErrorBoundary } from '@/app/layout/ErrorBoundary'

/** 初次水合 / 懒加载 chunk 就绪前的占位；缺失时 react-router 会告警并渲染空白。 */
const routeFallback = (
  <div
    style={{
      minHeight: '60vh',
      display: 'grid',
      placeItems: 'center',
      color: 'var(--muted-fg)',
      fontSize: 13,
    }}
  >
    加载中…
  </div>
)

/** 22 条路由（方案 A §2/§3）：懒加载域级 chunk + 错误边界包裹。 */
export const router = createBrowserRouter([
  {
    path: '/',
    hydrateFallbackElement: routeFallback,
    element: (
      <ErrorBoundary>
        <AppShell />
      </ErrorBoundary>
    ),
    children: [
      { index: true, element: <Navigate to="/workbench/chat" replace /> },
      { path: 'workbench/chat', lazy: () => import('@/features/workbench/pages/KnowledgeChatPage') },
      { path: 'workbench/chat/s/:sessionId', lazy: () => import('@/features/workbench/pages/KnowledgeChatPage') },
      { path: 'system/agent-presets', lazy: () => import('@/features/workbench/pages/PresetsPage') },
      { path: 'system/task-models', lazy: () => import('@/features/system/pages/LlmRolesPage') },
      { path: 'workbench/presets', element: <Navigate to="/system/agent-presets" replace /> },
      { path: 'system/llm-roles', element: <Navigate to="/system/task-models" replace /> },
      { path: 'models/configs/:kind', lazy: () => import('@/features/model-management/pages/ConfigsPage') },
      { path: 'models/credentials', lazy: () => import('@/features/model-management/pages/CredentialsPage') },
      { path: 'models/prompts', lazy: () => import('@/features/model-management/pages/PromptsPage') },
      // 数据与扩展：数据存储（向量/图/文件存储）与扩展引擎（解析/网络搜索）
      { path: 'data/storages/:kind', lazy: () => import('@/features/data-extension/pages/DataStoragesPage') },
      { path: 'data/engines/:kind', lazy: () => import('@/features/data-extension/pages/ExtensionEnginesPage') },
      // 旧「模型配置」六 Tab 中的存储/搜索 Tab 迁移后的兼容跳转
      { path: 'models/configs/vector', element: <Navigate to="/data/storages/vector" replace /> },
      { path: 'models/configs/graph', element: <Navigate to="/data/storages/graph" replace /> },
      { path: 'models/configs/web-search', element: <Navigate to="/data/engines/web-search" replace /> },
      { path: 'models/configs/file', element: <Navigate to="/data/storages/file" replace /> },
      { path: 'models/configs/parsing', element: <Navigate to="/data/engines/parsing" replace /> },
      { path: 'pipeline/libraries', lazy: () => import('@/features/pipeline/pages/KnowledgeBasePage') },
      { path: 'pipeline/libraries/:id', lazy: () => import('@/features/pipeline/pages/KnowledgeBasePage') },
      { path: 'pipeline/kb/:id', lazy: () => import('@/features/pipeline/pages/KnowledgeBaseWorkbenchPage') },
      { path: 'pipeline/documents/:id', lazy: () => import('@/features/pipeline/pages/DocumentDetailPage') },
      { path: 'pipeline/documents/:id/trace', lazy: () => import('@/features/pipeline/pages/RunsPage') },
      { path: 'graph/explore', lazy: () => import('@/features/graph/pages/GraphExplorePage') },
      { path: 'graph/schema/:libraryId', lazy: () => import('@/features/graph/pages/GraphExplorePage') },
      { path: 'eval/runs', lazy: () => import('@/features/evaluation/pages/RunsPage') },
      { path: 'eval/runs/:id', lazy: () => import('@/features/evaluation/pages/AnalysisPage') },
      { path: 'eval/analysis', lazy: () => import('@/features/evaluation/pages/AnalysisIndexPage') },
      { path: 'eval/datasets', lazy: () => import('@/features/evaluation/pages/DatasetsPage') },
      { path: 'system', lazy: () => import('@/features/system/pages/StatusPage') },
    ],
  },
  { path: '*', hydrateFallbackElement: routeFallback, lazy: () => import('@/features/NotFoundPage') },
])
