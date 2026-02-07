import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import './styles/style.css'
import routes from './router'

const router = createRouter({
  history: createWebHistory(),
  routes,
})

const publicPaths = ['/login', '/register']
const userAllowedPaths = ['/function/document-retrieval']
const guestAllowedPaths = ['/function/document-retrieval']

router.beforeEach((to, _from, next) => {
  const token = localStorage.getItem('access_token')
  if (publicPaths.includes(to.path)) {
    if (token) {
      next('/function/document-retrieval')
    } else {
      next()
    }
    return
  }

  if (!token) {
    if (guestAllowedPaths.includes(to.path)) {
      next()
    } else {
      next('/login')
    }
    return
  }

  const userInfoRaw = localStorage.getItem('user_info')
  if (userInfoRaw) {
    try {
      const userInfo = JSON.parse(userInfoRaw)
      if (userInfo?.role === 'user' && !userAllowedPaths.includes(to.path)) {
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
app.use(router)
app.mount('#app')
