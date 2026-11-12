import { createRouter, createWebHistory } from 'vue-router'

import { adminNav } from '../config/navigation'
import { setupGuards } from './guards'

// Vite 需要在构建期静态枚举所有 import 目标，字符串拼接的 import() 无法被分析：
// 开发时靠 dev server 按需转换能跑通，但 build 出的 dist 不会包含这些页面，
// 上线后点管理端菜单就会找不到 chunk。import.meta.glob 让 Vite 显式看到全部组件，
// 每个仍是独立的懒加载 chunk，「加一行 adminNav = 多一个页面」的约定保持不变。
const adminViews = import.meta.glob('../views/admin/*.vue')

function resolveAdminView(view) {
  const hit = Object.entries(adminViews).find(([path]) => path.endsWith(`/${view}.vue`))
  if (!hit) {
    // 配置与文件名不一致时在启动阶段就暴露，而不是点进菜单才白屏
    throw new Error(`[router] 管理端页面缺失：src/views/admin/${view}.vue`)
  }
  return hit[1]
}

const routes = [
  { path: '/', redirect: '/login' },
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/auth/LoginView.vue'),
    meta: { layout: 'auth', public: true },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('../views/auth/RegisterView.vue'),
    meta: { layout: 'auth', public: true },
  },
  {
    path: '/app/start',
    name: 'app-start',
    component: () => import('../views/app/StartView.vue'),
    meta: { layout: 'app', roles: ['candidate', 'admin'] },
  },
  {
    path: '/app/history',
    name: 'app-history',
    component: () => import('../views/app/HistoryView.vue'),
    meta: { layout: 'app', roles: ['candidate', 'admin'] },
  },
  {
    // 阶段一：准入解析 / 信息补填，达标后才进入面试
    path: '/app/prepare/:id',
    name: 'app-prepare',
    component: () => import('../views/app/PrepareView.vue'),
    meta: { layout: 'app', roles: ['candidate', 'admin'] },
  },
  {
    path: '/app/interview/:id',
    name: 'app-interview',
    component: () => import('../views/app/InterviewView.vue'),
    // wide：对话区 + 右侧档案栏，需要更宽的容器
    meta: { layout: 'app', roles: ['candidate', 'admin'], wide: true },
  },
  {
    path: '/app/report/:id',
    name: 'app-report',
    component: () => import('../views/app/ReportView.vue'),
    meta: { layout: 'app', roles: ['candidate', 'admin'], wide: true },
  },

  // 管理端页面由配置生成：加一行导航 + 一个同名 .vue = 多一个可用页面
  ...adminNav.map((item) => ({
    path: item.path,
    name: item.name,
    component: resolveAdminView(item.view),
    meta: { layout: 'admin', roles: ['admin'] },
  })),

  // 会话回放是列表的下钻页，不进导航配置（不在菜单里多出一项）
  {
    path: '/admin/sessions/:id',
    name: 'admin-session-detail',
    component: () => import('../views/admin/SessionDetailView.vue'),
    meta: { layout: 'admin', roles: ['admin'] },
  },

  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('../views/NotFoundView.vue'),
    meta: { layout: 'auth', public: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

setupGuards(router)

export default router
