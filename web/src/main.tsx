import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'
import { AppProviders } from '@/app/providers'
import { router } from '@/app/router'
import '@/styles/globals.css'

// 不用 <StrictMode>：开发态双挂载（mount → 卸载 → 重挂载）会让 TanStack Query
// 在观察者短暂归零时 abort 在途请求，表现为刷新后每个接口请求两次、首次 (canceled)。
createRoot(document.getElementById('root')!).render(
  <AppProviders>
    <RouterProvider router={router} />
  </AppProviders>,
)
