import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/app/layout/AppShell'
import { ErrorBoundary } from '@/app/layout/ErrorBoundary'

/** 21 条路由（方案 A §2/§3）：懒加载域级 chunk + 错误边界包裹。 */
export const router = createBrowserRouter([
  {
    path: '/',
    element: (
      <ErrorBoundary>
        <AppShell />
      </ErrorBoundary>
    ),
    children: [
      { index: true, element: <Navigate to="/workbench/chat" replace /> },
      { path: 'workbench/chat', lazy: () => import('@/features/workbench/pages/KnowledgeChatPage') },
      { path: 'workbench/chat/s/:sessionId', lazy: () => import('@/features/workbench/pages/KnowledgeChatPage') },
      { path: 'workbench/presets', lazy: () => import('@/features/workbench/pages/PresetsPage') },
      { path: 'system/llm-roles', lazy: () => import('@/features/system/pages/LlmRolesPage') },
      { path: 'models/configs/:kind', lazy: () => import('@/features/model-management/pages/ConfigsPage') },
      { path: 'models/credentials', lazy: () => import('@/features/model-management/pages/CredentialsPage') },
      { path: 'models/prompts', lazy: () => import('@/features/model-management/pages/PromptsPage') },
      { path: 'pipeline/libraries', lazy: () => import('@/features/pipeline/pages/KnowledgeBasePage') },
      { path: 'pipeline/libraries/:id', lazy: () => import('@/features/pipeline/pages/KnowledgeBasePage') },
      { path: 'pipeline/documents/:id', lazy: () => import('@/features/pipeline/pages/DocumentDetailPage') },
      { path: 'pipeline/documents/:id/trace', lazy: () => import('@/features/pipeline/pages/RunsPage') },
      { path: 'graph/explore', lazy: () => import('@/features/graph/pages/GraphExplorePage') },
      { path: 'graph/schema/:libraryId', lazy: () => import('@/features/graph/pages/GraphExplorePage') },
      { path: 'eval/runs', lazy: () => import('@/features/evaluation/pages/RunsPage') },
      { path: 'eval/runs/:id', lazy: () => import('@/features/evaluation/pages/AnalysisPage') },
      { path: 'eval/datasets', lazy: () => import('@/features/evaluation/pages/DatasetsPage') },
      { path: 'system', lazy: () => import('@/features/system/pages/StatusPage') },
    ],
  },
  { path: '*', lazy: () => import('@/features/NotFoundPage') },
])
