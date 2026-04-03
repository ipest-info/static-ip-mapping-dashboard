import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('../views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      component: () => import('../views/DashboardView.vue'),
    },
    {
      path: '/proxies',
      component: () => import('../views/ProxyPoolView.vue'),
    },
    {
      path: '/mappings',
      component: () => import('../views/MappingView.vue'),
    },
  ],
})

router.beforeEach((to, _from, next) => {
  const authStore = useAuthStore()
  if (to.meta.public || authStore.isLoggedIn()) {
    next()
  } else {
    next('/login')
  }
})

export default router
