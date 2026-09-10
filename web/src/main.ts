import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import './styles/style.css'
import routes from './router'
import { config } from 'md-editor-v3'

// Configure md-editor-v3 globally for MdPreview usage in RAG answer rendering.
// html: true allows pre-processed citation <span> tags to pass through markdown-it.
// breaks: true preserves single newlines from model output (matches old marked behaviour).
// Note: sanitize is a per-component prop on MdPreview, not a valid global config key —
// each MarkdownPreview instance passes its own DOMPurify sanitizer directly.
config({
  markdownItConfig(md: any) {
    // html: true allows pre-processed citation <span> tags to pass through markdown-it.
    // breaks: true preserves single newlines from model output (matches old marked behaviour).
    md.set({ html: true, breaks: true })

    // Native markdown-it plugin for RAG citations ([doc:1], doc:1, [mem])
    // This is more robust than string replacement as it respects markdown syntax (e.g. avoids code blocks).
    md.inline.ruler.after('escape', 'citation', (state: any, silent: boolean) => {
      const remaining = state.src.slice(state.pos)
      const match = remaining.match(
        /^\[doc:(\d+)\]|^doc:(\d+)\b|^【doc:(\d+)】|^［doc:(\d+)］|^\[mem\]|^【mem】/i
      )
      if (!match) return false

      if (!silent) {
        const fullMatch = match[0]
        const isMem = fullMatch.toLowerCase() === '[mem]' || fullMatch === '【mem】'

        if (isMem) {
          const token = state.push('citation_mem_open', 'span', 1)
          token.attrs = [
            ['class', 'citation-mem'],
            ['data-citation', 'mem'],
            ['role', 'button'],
            ['title', '查看记忆来源'],
          ]
          const textToken = state.push('text', '', 0)
          textToken.content = '[mem]'
          state.push('citation_mem_close', 'span', -1)
        } else {
          const index = match[1] || match[2] || match[3] || match[4]
          const token = state.push('citation_anchor_open', 'span', 1)
          token.attrs = [
            ['class', 'citation-anchor'],
            ['data-index', index],
            ['role', 'button'],
            ['title', `查看原文 #${index}`],
          ]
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

// To enable Mermaid diagram rendering, install the mermaid package and uncomment:
// import Mermaid from 'mermaid'
// config({ mermaid: Mermaid })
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
      next('/workbench/qna')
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
    // No role metadata — treat as regular user and deny privileged routes
    if (!USER_ALLOWED_PATHS.includes(to.path)) {
      next('/workbench/qna')
      return
    }
    next()
    return
  }

  if (currentUser.role === 'user' && !USER_ALLOWED_PATHS.includes(to.path)) {
    next('/workbench/qna')
    return
  }

  next()
})

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(router)
app.mount('#app')
