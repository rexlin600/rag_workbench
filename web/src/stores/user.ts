import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as authApi from '@/services/auth/authApi'
import { createLogger } from '@/utils/logger'
import { useQASessionStore } from '@/stores/qaSessionStore'

const logger = createLogger('userStore')

export interface User {
  id: number
  username: string
  email?: string | null
  role: string
  nickname?: string | null
}

export const useUserStore = defineStore('user', () => {
  const currentUser = ref<User | null>(null)
  const token = ref<string | null>(localStorage.getItem('access_token'))

  // Initialize from localStorage
  const userInfoRaw = localStorage.getItem('user_info')
  if (userInfoRaw) {
    try {
      const info = JSON.parse(userInfoRaw)
      currentUser.value = {
        id: info.id,
        username: info.account, // Mapping account to username for UI consistency
        email: info.email,
        role: info.role,
        nickname: info.nickname
      }
    } catch {
      token.value = null
      localStorage.removeItem('user_info')
      localStorage.removeItem('access_token')
    }
  }

  const isSystem = computed(() => currentUser.value?.role === 'system' || currentUser.value?.role === 'admin')
  const isAuthenticated = computed(() => !!token.value)

  async function login(data: authApi.LoginRequest) {
    const res = await authApi.login(data)
    token.value = res.access_token
    localStorage.setItem('access_token', res.access_token)
    
    const user = {
      id: res.user.id,
      username: res.user.account,
      email: res.user.email,
      role: res.user.role,
      nickname: res.user.nickname
    }
    currentUser.value = user
    localStorage.setItem('user_info', JSON.stringify(res.user))
    return res
  }

  async function register(data: authApi.RegisterRequest) {
    const res = await authApi.register(data)
    token.value = res.access_token
    localStorage.setItem('access_token', res.access_token)
    
    const user = {
      id: res.user.id,
      username: res.user.account,
      email: res.user.email,
      role: res.user.role,
      nickname: res.user.nickname
    }
    currentUser.value = user
    localStorage.setItem('user_info', JSON.stringify(res.user))
    return res
  }

  async function logout() {
    try {
      await authApi.logout()
    } catch (e) {
      logger.error('Logout failed', e)
    } finally {
      token.value = null
      currentUser.value = null
      localStorage.removeItem('access_token')
      localStorage.removeItem('user_info')
      useQASessionStore().clearHeaderCache()
    }
  }

  async function verifySession() {
    if (!token.value) return false
    try {
      const userInfo = await authApi.getProfile()
      const user = {
        id: userInfo.id,
        username: userInfo.account,
        email: userInfo.email,
        role: userInfo.role,
        nickname: userInfo.nickname
      }
      currentUser.value = user
      localStorage.setItem('user_info', JSON.stringify(userInfo))
      return true
    } catch (e) {
      token.value = null
      currentUser.value = null
      localStorage.removeItem('access_token')
      localStorage.removeItem('user_info')
      useQASessionStore().clearHeaderCache()
      return false
    }
  }

  return {
    currentUser,
    token,
    isSystem,
    isAuthenticated,
    login,
    register,
    logout,
    verifySession
  }
})
