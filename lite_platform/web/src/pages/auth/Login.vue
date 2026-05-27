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
        <div class="text-[11px] tracking-widest text-gray-500 uppercase mb-3">可视化检索增强生成工作台</div>
        <h1 class="text-[38px] font-semibold leading-tight tracking-tight">
          从文档到答案的<br />每一步都可调试
        </h1>
        <p class="text-sm text-gray-400 leading-relaxed mt-5 max-w-[440px]">
          可插拔的加载器、切块器、嵌入模型、向量库、LLM 与 Rerank，支持持续扩展的文档格式、检索组件与模型能力，并可平滑演进到多模态等更高级场景。
        </p>

        <!-- Pipeline steps -->
        <div class="flex items-center mt-8">
          <template v-for="(step, i) in pipelineSteps" :key="i">
            <div
              class="px-2.5 py-1 rounded-full text-[11px] font-mono border"
              :class="i === 2 ? 'bg-gray-800 border-gray-600 text-gray-300' : 'border-gray-700 text-gray-400'"
            >
              {{ step }}
            </div>
            <div v-if="i < pipelineSteps.length - 1" class="w-3 h-px bg-gray-700"></div>
          </template>
        </div>
      </div>

      <!-- Bottom: Footer -->
      <div class="flex items-center justify-between text-gray-500 text-xs">
        <div>v2.0.0 · MIT License</div>
        <div class="flex gap-3">
          <a class="text-gray-400 hover:text-gray-300 cursor-pointer">文档</a>
          <a class="text-gray-400 hover:text-gray-300 cursor-pointer">GitHub</a>
        </div>
      </div>
    </div>

    <!-- Right form panel -->
    <div class="flex-1 min-h-screen flex items-center justify-center bg-white">
      <form class="w-[360px]" @submit.prevent="handleLogin">
        <h2 class="text-2xl font-semibold text-gray-900">欢迎回来</h2>
        <p class="text-sm text-gray-500 mt-1.5">登录后继续使用知识问答</p>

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
            <div class="flex items-center justify-between mb-1.5">
              <span class="text-xs text-gray-500">密码</span>
              <a class="text-xs text-gray-400 cursor-pointer hover:text-gray-500">忘记密码？</a>
            </div>
            <div class="relative">
              <input
                v-model="form.password"
                :type="showPassword ? 'text' : 'password'"
                class="w-full rounded-lg border border-gray-300 px-3 py-2.5 pr-10 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900 focus:border-transparent"
                placeholder="请输入密码"
                required
              />
              <button
                type="button"
                class="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                @click="showPassword = !showPassword"
                tabindex="-1"
              >
                <!-- Eye open -->
                <svg v-if="!showPassword" xmlns="http://www.w3.org/2000/svg" class="w-[18px] h-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
                <!-- Eye closed -->
                <svg v-else xmlns="http://www.w3.org/2000/svg" class="w-[18px] h-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/><path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/></svg>
              </button>
            </div>
          </div>

          <label class="flex items-center gap-2 cursor-pointer">
            <input
              v-model="rememberEmail"
              type="checkbox"
              class="h-4 w-4 rounded border-gray-300 text-gray-900 focus:ring-gray-900"
            />
            <span class="text-sm text-gray-700">记住账号</span>
          </label>

          <div v-if="error" class="text-xs text-red-600">{{ error }}</div>

          <button
            type="submit"
            class="w-full py-2.5 rounded-lg bg-gray-900 text-white text-sm font-medium hover:bg-gray-800 transition-colors mt-2"
            :disabled="loading"
          >
            {{ loading ? '登录中...' : '登录' }}
          </button>
        </div>

        <div class="mt-6 text-center text-xs text-gray-500">
          还没有账号？
          <router-link to="/register" class="text-gray-900 font-medium hover:underline">注册</router-link>
        </div>

        <div class="border-t border-gray-200 my-7"></div>

        <div class="flex items-center justify-center gap-2 text-[11px] text-gray-400">
          <span class="px-1.5 py-0.5 rounded border border-gray-200 text-[10px] font-mono">↵</span>
          <span>登录</span>
          <span class="mx-1">·</span>
          <span class="px-1.5 py-0.5 rounded border border-gray-200 text-[10px] font-mono">⌘K</span>
          <span>命令面板</span>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const loading = ref(false)
const error = ref('')
const showPassword = ref(false)
const rememberEmail = ref(true)

const pipelineSteps = ['加载', '切块', '嵌入', '存储', '检索']

const form = reactive({
  email: '',
  password: '',
})

const redirectTarget = computed(() => {
  const redirect = route.query.redirect
  return typeof redirect === 'string' && redirect.startsWith('/') && !redirect.startsWith('//') ? redirect : '/chat/document-retrieval'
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
    await userStore.login({ email: form.email, password: form.password })
    if (rememberEmail.value) {
      localStorage.setItem('last_login_email', form.email)
    } else {
      localStorage.removeItem('last_login_email')
    }
    await router.replace(redirectTarget.value)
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
