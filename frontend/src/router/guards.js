import { useAuthStore } from '../stores/auth'

/**
 * 守卫只做三件事：
 * 1. 公开页直接放行
 * 2. 没登录回登录页，并记住原本想去的地址
 * 3. 登录了但角色不匹配，重定向到各自首页
 */
export function setupGuards(router) {
  router.beforeEach(async (to) => {
    const auth = useAuthStore()

    if (to.meta.public) return true

    if (!auth.isLoggedIn) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }

    // 刷新页面后 user 是空的，先补一次
    if (!auth.user) {
      try {
        await auth.fetchMe()
      } catch {
        auth.logout()
        return { name: 'login' }
      }
    }

    const roles = to.meta.roles
    if (roles && !roles.includes(auth.role)) {
      return auth.homePath()
    }

    return true
  })
}
