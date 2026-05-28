import axios, { type AxiosRequestConfig } from 'axios'

const PLATFORM_BASE_URL = import.meta.env.VITE_PLATFORM_URL || 'http://localhost:8081'

const rawPlatformApi = axios.create({
  baseURL: PLATFORM_BASE_URL,
  timeout: 30000,
})

rawPlatformApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

rawPlatformApi.interceptors.response.use(
  (response) => response.data,
  (error) => Promise.reject(error)
)

const platformApi = rawPlatformApi as Omit<typeof rawPlatformApi, 'get' | 'post' | 'put' | 'patch' | 'delete'> & {
  get<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  put<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  patch<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  delete<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
}

export default platformApi
