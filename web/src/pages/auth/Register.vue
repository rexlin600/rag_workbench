<template>
  <div class="flex min-h-screen">
    <!-- Left art panel -->
    <div class="w-[480px] min-h-screen bg-gray-900 text-white flex flex-col justify-between p-12">
      <!-- Top: Brand -->
      <div class="flex items-center gap-2.5">
        <div class="w-8 h-8 rounded-lg bg-white text-gray-900 flex items-center justify-center text-sm font-semibold">R</div>
        <div class="text-sm font-semibold">RAG Workbench</div>
      </div>

      <!-- Middle: Content -->
      <div>
        <h1 class="text-[38px] font-semibold leading-tight tracking-tight">
          创建你的第一个<br />知识库
        </h1>
        <p class="text-sm text-gray-400 leading-relaxed mt-5 max-w-[440px]">
          新账号默认会创建一个示例集合，让你 5 分钟跑通"加载 → 切块 → 嵌入 → 存储 → 检索 → 问答"全流程。
        </p>
      </div>

      <!-- Bottom: Footer -->
      <div class="text-gray-500 text-xs">
        v2.0.0 · MIT License
      </div>
    </div>

    <!-- Right form panel -->
    <div class="flex-1 min-h-screen flex items-center justify-center bg-white">
      <form class="w-[360px]" @submit.prevent="handleRegister">
        <h2 class="text-2xl font-semibold text-gray-900">创建账号</h2>
        <p class="text-sm text-gray-500 mt-1.5">30 秒完成注册</p>

        <div class="mt-7 space-y-4">
          <div>
            <div class="text-xs text-gray-500 mb-1.5">邮箱</div>
            <input
              v-model="form.email"
              type="email"
              class="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900 focus:border-transparent"
              placeholder="name@example.com"
              required
            />
          </div>
          <div>
            <div class="text-xs text-gray-500 mb-1.5">密码</div>
            <input
              v-model="form.password"
              type="password"
              class="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900 focus:border-transparent"
              placeholder="至少 6 位"
              required
            />
          </div>
          <div>
            <div class="text-xs text-gray-500 mb-1.5">确认密码</div>
            <input
              v-model="form.confirmPassword"
              type="password"
              class="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900 focus:border-transparent"
              placeholder="再次输入密码"
              required
            />
          </div>

          <div v-if="error" class="text-xs text-red-600">{{ error }}</div>

          <button
            type="submit"
            class="w-full py-2.5 rounded-lg bg-gray-900 text-white text-sm font-medium hover:bg-gray-800 transition-colors mt-2"
            :disabled="loading"
          >
            {{ loading ? '注册中...' : '注册' }}
          </button>
        </div>

        <div class="mt-6 text-center text-xs text-gray-500">
          已有账号？
          <router-link to="/login" class="text-gray-900 font-medium hover:underline">登录</router-link>
        </div>
      </form>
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
  confirmPassword: '',
})

const handleRegister = async () => {
  error.value = ''

  if (form.password !== form.confirmPassword) {
    error.value = '两次输入的密码不一致'
    return
  }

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
