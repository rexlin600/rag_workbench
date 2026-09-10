/**
 * Axios 客户端配置
 */
import axios, { type AxiosRequestConfig } from 'axios'
import { useToast } from '@/composables/useToast'
import { createLogger } from '@/utils/logger'

const logger = createLogger('axios')

export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8080'

const toast = useToast()

function redirectToLogin() {
  const pathname = window.location.pathname
  if (pathname === '/login' || pathname === '/register') {
    window.location.href = '/login'
    return
  }
  const currentPath = `${pathname}${window.location.search}`
  window.location.href = `/login?redirect=${encodeURIComponent(currentPath)}`
}

// 创建原始 axios 实例
const rawApi = axios.create({
  baseURL: API_BASE_URL,
  timeout: 300000, // 5分钟超时
})

// 请求拦截器 - 自动附加 Token
rawApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器 - 直接返回 data
rawApi.interceptors.response.use(
  (response) => {
    const newToken = response.headers?.['x-access-token']
    if (newToken) {
      localStorage.setItem('access_token', newToken)
    }
    return response.data
  },
  (error) => {
    // 即使在错误情况下，如果后端返回了新 token，也需要更新，否则 30s 后旧 token 会失效
    const newToken = error.response?.headers?.['x-access-token']
    if (newToken) {
      localStorage.setItem('access_token', newToken)
    }

    if (error?.response?.status === 401 || error?.response?.status === 403) {
      const path = window.location.pathname
      if (path !== '/login' && path !== '/register') {
        const tokenInRequest = error.config.headers?.Authorization?.split(' ')[1]
        const currentToken = localStorage.getItem('access_token')

        // 只有当报错的 Token 确实是当前存储的 Token 时，才执行清空逻辑
        // 否则说明 Token 可能已经被其他标签页更新了，不应删除有效的 Token
        if (tokenInRequest !== currentToken && currentToken) {
          logger.warn('[鉴权] 检测到 Token 已更新，跳过自动登出')
          return Promise.reject(error)
        }

        localStorage.removeItem('access_token')
        localStorage.removeItem('user_info')
        
        const detail = error?.response?.data?.detail
        let msg = '您的登录会话已过期，请重新登录'
        
        const messageMap: Record<string, string> = {
          'Missing token': '登录令牌缺失，请重新登录',
          'Invalid token': '登录凭证无效，请重新登录',
          'Token expired': '您的登录会话已过期，请重新登录',
          'User not found': '账号信息异常，请重新登录',
          'Forbidden': '抱歉，您没有权限访问该资源',
          'Signature verification failed.': '安全签名校验失败，请重新登录'
        }

        if (error.response.status === 403) {
          msg = '抱歉，您没有权限访问该资源'
        } else if (detail && messageMap[detail]) {
          msg = messageMap[detail]
        } else if (detail) {
          msg = `身份校验失败: ${detail}`
        }

        toast.error(msg)
        
        // 延迟跳转，让用户看清提示
        setTimeout(() => {
          redirectToLogin()
        }, 1500)
      }
    }
    return Promise.reject(error)
  }
)

// 创建类型安全的 API 客户端
// 响应拦截器已经解包了 AxiosResponse，所以直接返回数据类型
const api = rawApi as Omit<typeof rawApi, 'get' | 'post' | 'put' | 'patch' | 'delete'> & {
  get<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  put<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  patch<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  delete<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
}

export default api
