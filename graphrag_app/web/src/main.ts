import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import './styles/style.css'
import routes from './router'
import { config } from 'md-editor-v3'

config({
  markdownItConfig(md: any) {
    md.set({ html: true, breaks: true })

    md.inline.ruler.after('escape', 'citation', (state: any, silent: boolean) => {
      const remaining = state.src.slice(state.pos)
      const match = remaining.match(/^\[doc:(\d+)\]|^doc:(\d+)\b|^\[mem\]/i)
      if (!match) return false

      if (!silent) {
        const fullMatch = match[0]
        const p1 = match[1]
        const p2 = match[2]

        if (fullMatch.toLowerCase() === '[mem]') {
          const token = state.push('citation_mem_open', 'span', 1)
          token.attrs = [['class', 'citation-mem']]
          const textToken = state.push('text', '', 0)
          textToken.content = '[mem]'
          state.push('citation_mem_close', 'span', -1)
        } else {
          const index = p1 || p2
          const token = state.push('citation_anchor_open', 'span', 1)
          token.attrs = [['class', 'citation-anchor'], ['data-index', index]]
          const textToken = state.push('text', '', 0)
          textToken.content = `[${index}]`
          state.push('citation_anchor_close', 'span', -1)
        }
      }
      state.pos += match[0].length
      return true
    })
  },
})

import { PUBLIC_PATHS, USER_ALLOWED_PATHS, GUEST_ALLOWED_PATHS } from './router/authPaths'

import { useUserStore } from './stores/user'

const router = createRouter({
  history: createWebHistory(),
  routes,
})

let isSessionVerified = false

router.beforeEach(async (to, _from, next) => {
  const userStore = useUserStore()
  
  // 仅在首次加载且有 token 时校验一次 session 有效性
  if (!isSessionVerified && userStore.token) {
    await userStore.verifySession()
    isSessionVerified = true
  }

  const token = userStore.token
  if (PUBLIC_PATHS.includes(to.path)) {
    if (token) {
      next('/chat/rag-flow')
    } else {
      next()
    }
    return
  }

  if (!token) {
    if (GUEST_ALLOWED_PATHS.includes(to.path)) {
      next()
    } else {
      next({
        path: '/login',
        query: { redirect: to.fullPath },
      })
    }
    return
  }

  const currentUser = userStore.currentUser
  if (!currentUser) {
    if (!USER_ALLOWED_PATHS.includes(to.path)) {
      next('/chat/document-retrieval')
      return
    }
    next()
    return
  }

  if (currentUser.role === 'user' && !USER_ALLOWED_PATHS.includes(to.path)) {
    next('/chat/document-retrieval')
    return
  }

  next()
})

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(router)
app.mount('#app')
