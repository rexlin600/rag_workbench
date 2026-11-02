import { render, screen, waitFor } from '@testing-library/react'
import { RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppProviders } from '@/app/providers'

/**
 * 回归：数据路由初次水合遇懒加载路由时，命中路由必须提供 hydrateFallbackElement，
 * 否则 react-router 告警 "No `HydrateFallback` element provided to render during
 * initial hydration" 并在 chunk 就绪前渲染空白。
 */
// jsdom 的 AbortSignal 不被 Node undici 认可，react-router 初始化的导航 Request
// 会抛 "Expected signal to be an instance of AbortSignal" 并中断水合。测试环境剥掉
// signal（放弃可中止性即可）；仅本文件生效，不进全局 setup。
const NativeRequest = globalThis.Request
vi.stubGlobal(
  'Request',
  function (input: RequestInfo | URL, init?: RequestInit) {
    if (init && 'signal' in init) {
      const { signal: _signal, ...rest } = init
      return new NativeRequest(input, rest as RequestInit)
    }
    return new NativeRequest(input, init)
  } as unknown as typeof Request,
)

// router 单例创建时读取 window.location，先落到 /system/task-models（懒加载页）再动态 import，
// 避开 index 重定向；创建时机在上方补丁之后，保证 initialize 不被 signal 校验打断。
window.history.replaceState(null, '', '/system/task-models')
const { router } = await import('@/app/router')

describe('router 水合回退', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('初次水合不产生 HydrateFallback 告警', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    render(
      <AppProviders>
        <RouterProvider router={router} />
      </AppProviders>,
    )

    // 懒加载 chunk 就绪后水合完成，占位被任务模型页替换
    await waitFor(() => expect(router.state.initialized).toBe(true), { timeout: 10000 })
    await waitFor(() => {
      expect(screen.queryByText('加载中…')).not.toBeInTheDocument()
    })
    expect(screen.getAllByText('任务模型').length).toBeGreaterThan(0)

    expect(warn).not.toHaveBeenCalledWith(expect.stringContaining('HydrateFallback'))
  }, 20000)
})
