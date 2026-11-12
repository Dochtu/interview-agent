import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as authApi from '../api/auth'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem('token') || '')
  const user = ref(null)

  const isLoggedIn = computed(() => Boolean(token.value))
  const role = computed(() => user.value?.role || '')
  const username = computed(() => user.value?.username || '')

  function setToken(value) {
    token.value = value
    if (value) localStorage.setItem('token', value)
    else localStorage.removeItem('token')
  }

  async function login(name, password) {
    const { data } = await authApi.login(name, password)
    setToken(data.access_token)
    const meResp = await authApi.me()
    user.value = meResp.data
    return user.value
  }

  // 刷新页面后只剩 token，用 /me 把用户信息补回来
  async function fetchMe() {
    if (!token.value) return null
    const { data } = await authApi.me()
    user.value = data
    return data
  }

  function logout() {
    setToken('')
    user.value = null
  }

  // 登录后该去哪：管理员进概览，候选人进开始页
  function homePath() {
    return role.value === 'admin' ? '/admin/overview' : '/app/start'
  }

  return { token, user, isLoggedIn, role, username, login, fetchMe, logout, homePath }
})
