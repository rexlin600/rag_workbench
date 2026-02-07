<template>
  <div class="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-50 via-white to-slate-100">
    <div class="w-full max-w-md px-6">
      <div class="bg-white border border-slate-200 shadow-xl rounded-2xl p-8">
        <div class="flex items-center justify-center mb-6">
          <div class="w-12 h-12 rounded-xl bg-slate-900 text-white flex items-center justify-center text-lg font-semibold">
            R
          </div>
        </div>
        <h1 class="text-2xl font-semibold text-slate-900 text-center">创建账号</h1>
        <p class="text-sm text-slate-500 text-center mt-1">注册后立即使用知识问答</p>

        <form class="mt-6 space-y-4" @submit.prevent="handleRegister">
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
              placeholder="至少 6 位"
              required
            />
          </div>

          <div v-if="error" class="text-xs text-red-600">{{ error }}</div>

          <button
            type="submit"
            class="w-full py-2.5 rounded-lg bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 transition-colors"
            :disabled="loading"
          >
            {{ loading ? '注册中...' : '注册' }}
          </button>
        </form>

        <div class="mt-6 text-center text-xs text-slate-500">
          已有账号？
          <router-link to="/login" class="text-slate-900 font-medium hover:underline">登录</router-link>
        </div>
      </div>
      <p class="text-center text-xs text-slate-400 mt-4">RAG Workbench</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { register } from '@/services/authApi'

const router = useRouter()
const loading = ref(false)
const error = ref('')

const form = reactive({
  email: '',
  password: '',
})

const handleRegister = async () => {
  error.value = ''
  loading.value = true
  try {
    const res = await register({ email: form.email, password: form.password })
    localStorage.setItem('access_token', res.access_token)
    localStorage.setItem('user_info', JSON.stringify(res.user))
    await router.replace('/function/document-retrieval')
  } catch (e: any) {
    const detail = e?.response?.data?.detail
    if (Array.isArray(detail) && detail.length > 0) {
      error.value = detail[0]?.msg || '注册失败，请稍后重试'
    } else {
      error.value = detail || '注册失败，请稍后重试'
    }
  } finally {
    loading.value = false
  }
}
</script>
