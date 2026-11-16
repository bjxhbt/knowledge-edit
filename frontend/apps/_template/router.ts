import { createRouter, createWebHistory } from 'vue-router'

// 薄壳路由表：壳自带最小路由，勿 import 主壳 src/router 的单例（其路由守卫与
// 模块开关面向全量应用）。需要登录态时参考主壳守卫（waitBootstrapAuth + sso/iam/cos
// 分支 + 权限点校验，见 src/router/index.ts）按需拷贝适合本壳的部分。
const router = createRouter({
  history: createWebHistory(import.meta.env.VITE_BASE || '/'),
  routes: [
    {
      path: '/',
      name: 'template-home',
      component: () => import('./Home.vue'),
      // 模板演示页免登录；改为 true 时需自带登录页或接入 sso/iam（参考主壳守卫）
      meta: { requiresAuth: false },
    },
  ],
})

export default router
