import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import './styles/style.css'
import routes from './router'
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
