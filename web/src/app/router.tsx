import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/app/layout/AppShell'
import { ErrorBoundary } from '@/app/layout/ErrorBoundary'
import { RequireWorkerFeature } from '@/app/layout/RequireWorkerFeature'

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

/** 路由表（方案 A §2/§3）：懒加载域级 chunk + 错误边界包裹。
 * 阶段 3（产物登记退役）：/pipeline/documents/:id 与 /pipeline/documents/:id/trace
 * 两条旧链路由删除（文档加工统一走 /pipeline/kb/:id 工作台）；
 * 服务拓扑页（/system）已下线，路由与实现一并移除。 */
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
      { path: 'system/qa-presets', lazy: () => import('@/features/workbench/pages/PresetsPage') },
      // 旧路径兼容：agent-presets 为预设页更名前路径，已重定向至问答预设
      { path: 'system/agent-presets', element: <Navigate to="/system/qa-presets" replace /> },
      { path: 'system/task-models', lazy: () => import('@/features/system/pages/LlmRolesPage') },
      { path: 'system/providers', lazy: () => import('@/features/system/pages/ProvidersPage') },
      { path: 'workbench/presets', element: <Navigate to="/system/qa-presets" replace /> },
      { path: 'system/llm-roles', element: <Navigate to="/system/task-models" replace /> },
      { path: 'credentials', lazy: () => import('@/features/credentials/pages/CredentialsVaultPage') },
      { path: 'prompts', lazy: () => import('@/features/model-management/pages/PromptsManagePage') },
      { path: 'models', lazy: () => import('@/features/model-management/pages/ModelsPage') },
      { path: 'data', lazy: () => import('@/features/data-extension/pages/DataExtensionPage') },
      // 旧「模型管理」三页 / 「数据与扩展」两页已合并为 /models 与 /data（深链重定向，kind 随参迁移）
      // R5：凭据库自 /models 拆分为独立页，旧 Tab 深链一并迁移；
      // R6：提示词模板拆分为独立页 /prompts（/models 页不再保留一级页签）
      { path: 'models/credentials', element: <Navigate to="/credentials" replace /> },
      { path: 'models/configs/:kind', element: <Navigate to="/models" replace /> },
      { path: 'models/prompts', element: <Navigate to="/prompts" replace /> },
      { path: 'data/storages/:kind', element: <Navigate to="/data?tab=storages" replace /> },
      { path: 'data/engines/:kind', element: <Navigate to="/data?tab=engines" replace /> },
      // 旧「模型配置」六 Tab 中的存储/搜索 Tab 迁移后的兼容跳转
      { path: 'models/configs/vector', element: <Navigate to="/data?tab=storages" replace /> },
      { path: 'models/configs/graph', element: <Navigate to="/data?tab=storages" replace /> },
      { path: 'models/configs/web-search', element: <Navigate to="/data?tab=engines" replace /> },
      { path: 'models/configs/file', element: <Navigate to="/data?tab=storages" replace /> },
      { path: 'models/configs/parsing', element: <Navigate to="/data?tab=engines" replace /> },
      { path: 'pipeline/libraries', lazy: () => import('@/features/pipeline/pages/KnowledgeBasePage') },
      { path: 'pipeline/libraries/:id', lazy: () => import('@/features/pipeline/pages/KnowledgeBasePage') },
      { path: 'pipeline/kb/:id', lazy: () => import('@/features/pipeline/pages/KnowledgeBaseWorkbenchPage') },
      { path: 'graph/explore', lazy: () => import('@/features/graph/pages/GraphExplorePage') },
      { path: 'graph/schema/:libraryId', lazy: () => import('@/features/graph/pages/GraphExplorePage') },
      // 评测域整组依赖 eval worker：未运行时导航隐藏 + 深链重定向（RequireWorkerFeature）
      {
        path: 'eval',
        element: <RequireWorkerFeature feature="eval_worker" />,
        children: [
          { path: 'runs', lazy: () => import('@/features/evaluation/pages/RunsPage') },
          { path: 'runs/:id', lazy: () => import('@/features/evaluation/pages/AnalysisPage') },
          { path: 'analysis', lazy: () => import('@/features/evaluation/pages/AnalysisIndexPage') },
          { path: 'datasets', lazy: () => import('@/features/evaluation/pages/DatasetsPage') },
        ],
      },
    ],
  },
  { path: '*', hydrateFallbackElement: routeFallback, lazy: () => import('@/features/NotFoundPage') },
])
