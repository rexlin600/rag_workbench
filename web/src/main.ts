import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import './styles/style.css'
import routes from './router'
import { config } from 'md-editor-v3'
import DOMPurify from 'dompurify'

// Configure md-editor-v3 globally for MdPreview usage in RAG answer rendering.
// html: true allows pre-processed citation <span> tags to pass through markdown-it.
// sanitize replaces the default xss library with DOMPurify for consistent policy.
config({
  markdownItConfig(md: any) {
    md.set({ html: true })
  },
  sanitize(html: string): string {
    return DOMPurify.sanitize(html, {
      FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'link', 'meta'],
      FORBID_ATTR: ['style'],
    })
  },
})

// To enable Mermaid diagram rendering, install the mermaid package and uncomment:
// import Mermaid from 'mermaid'
// config({ mermaid: Mermaid })
import { PUBLIC_PATHS, USER_ALLOWED_PATHS, GUEST_ALLOWED_PATHS } from './router/authPaths'

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('access_token')
  if (PUBLIC_PATHS.includes(to.path)) {
    if (token) {
      next('/function/document-retrieval')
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
  if (userInfoRaw) {
    try {
      const userInfo = JSON.parse(userInfoRaw)
      if (userInfo?.role === 'user' && !USER_ALLOWED_PATHS.includes(to.path)) {
        next('/function/document-retrieval')
        return
      }
    } catch {
      localStorage.removeItem('user_info')
    }
  }

  next()
})

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
