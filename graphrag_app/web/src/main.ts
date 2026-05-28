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

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('access_token')
  if (PUBLIC_PATHS.includes(to.path)) {
    if (token) {
      next('/home')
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

  const userInfoRaw = localStorage.getItem('user_info')
  if (!userInfoRaw) {
    if (!USER_ALLOWED_PATHS.includes(to.path)) {
      next('/home')
      return
    }
    next()
    return
  }

  try {
    const userInfo = JSON.parse(userInfoRaw)
    if (userInfo?.role === 'user' && !USER_ALLOWED_PATHS.includes(to.path)) {
      next('/home')
      return
    }
  } catch {
    localStorage.removeItem('user_info')
    localStorage.removeItem('access_token')
    next({ path: '/login', query: { redirect: to.fullPath } })
    return
  }

  next()
})

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
