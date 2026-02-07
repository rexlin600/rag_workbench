<template>
  <div class="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-50 via-white to-slate-100">
    <div class="w-full max-w-md px-6">
      <div class="bg-white border border-slate-200 shadow-xl rounded-2xl p-8">
        <div class="flex items-center justify-center mb-6">
          <div class="w-12 h-12 rounded-xl bg-slate-900 text-white flex items-center justify-center text-lg font-semibold">
            R
          </div>
        </div>
        <h1 class="text-2xl font-semibold text-slate-900 text-center">欢迎回来</h1>
        <p class="text-sm text-slate-500 text-center mt-1">登录后继续使用知识问答</p>

        <form class="mt-6 space-y-4" @submit.prevent="handleLogin">
          <div>
            <label class="block text-xs text-slate-500 mb-1">邮箱</label>
            <input
              v-model="form.email"
              type="email"
              class="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
              placeholder="name@example.com"
              required
            />
          </div>
          <div>
            <label class="block text-xs text-slate-500 mb-1">密码</label>
            <input
              v-model="form.password"
              type="password"
              class="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
              placeholder="请输入密码"
              required
            />
          </div>

          <div class="flex items-center justify-between text-xs text-slate-500">
            <label class="inline-flex items-center gap-2">
              <input
                v-model="rememberEmail"
                type="checkbox"
                class="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-900"
              />
              记住账号
            </label>
          </div>

          <div v-if="error" class="text-xs text-red-600">{{ error }}</div>

          <button
            type="submit"
            class="w-full py-2.5 rounded-lg bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 transition-colors"
            :disabled="loading"
          >
            {{ loading ? '登录中...' : '登录' }}
          </button>
        </form>

        <div class="mt-6 text-center text-xs text-slate-500">
          还没有账号？
          <router-link to="/register" class="text-slate-900 font-medium hover:underline">注册</router-link>
        </div>
      </div>
      <p class="text-center text-xs text-slate-400 mt-4">RAG Workbench</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { login } from '@/services/authApi'

const router = useRouter()
const loading = ref(false)
const error = ref('')
const rememberEmail = ref(true)

const form = reactive({
  email: '',
  password: '',
})

onMounted(() => {
  const savedEmail = localStorage.getItem('last_login_email')
  if (savedEmail) {
    form.email = savedEmail
    rememberEmail.value = true
  }
})

const handleLogin = async () => {
  error.value = ''
  loading.value = true
  try {
    const res = await login({ email: form.email, password: form.password })
    localStorage.setItem('access_token', res.access_token)
    localStorage.setItem('user_info', JSON.stringify(res.user))
    if (rememberEmail.value) {
      localStorage.setItem('last_login_email', form.email)
    } else {
      localStorage.removeItem('last_login_email')
    }
    await router.replace('/function/document-retrieval')
  } catch (e: any) {
    const detail = e?.response?.data?.detail
    if (Array.isArray(detail) && detail.length > 0) {
      error.value = detail[0]?.msg || '登录失败，请检查账号或密码'
    } else {
      error.value = detail || '登录失败，请检查账号或密码'
    }
  } finally {
    loading.value = false
  }
}
</script>
