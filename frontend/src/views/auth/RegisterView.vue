<script setup>
import { reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import { register } from '../../api/auth'
import { errorMessage } from '../../api/client'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const form = reactive({ username: '', email: '', password: '' })
const errors = reactive({ username: '', email: '', password: '' })
const submitting = ref(false)
const message = ref('')

function validate() {
  const name = form.username.trim()
  errors.username = !name
    ? '请输入用户名'
    : /^[a-zA-Z0-9_]{3,50}$/.test(name)
      ? ''
      : '3-50 位，只能包含字母、数字和下划线'

  errors.password = form.password.length >= 6 ? '' : '密码至少 6 位'

  const mail = form.email.trim()
  errors.email = !mail || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(mail) ? '' : '邮箱格式不正确'

  return !errors.username && !errors.password && !errors.email
}

async function submit() {
  if (submitting.value) return
  message.value = ''
  if (!validate()) return

  submitting.value = true
  try {
    await register({
      username: form.username.trim(),
      email: form.email.trim() || null,
      password: form.password,
    })
    await auth.login(form.username.trim(), form.password)
    router.replace(auth.homePath())
  } catch (error) {
    message.value = errorMessage(error, '注册失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

</script>

<template>
  <div class="card">
    <nav class="auth-links" aria-label="账号入口">
      <RouterLink to="/login">登录</RouterLink>
      <span aria-current="page">注册</span>
    </nav>
    <h2 class="title">创建账号</h2>
    <p class="sub">注册后即可开始 AI 模拟面试</p>

    <form class="form" @submit.prevent="submit">
      <label class="field">
        <span class="label">用户名</span>
        <input
          v-model="form.username"
          class="input"
          :class="{ bad: errors.username }"
          placeholder="字母、数字或下划线，3-50 位"
          autocomplete="username"
        />
        <span v-if="errors.username" class="err">{{ errors.username }}</span>
      </label>

      <label class="field">
        <span class="label">邮箱（可选）</span>
        <input
          v-model="form.email"
          class="input"
          :class="{ bad: errors.email }"
          type="email"
          placeholder="用于找回账号"
          autocomplete="email"
        />
        <span v-if="errors.email" class="err">{{ errors.email }}</span>
      </label>

      <label class="field">
        <span class="label">密码</span>
        <input
          v-model="form.password"
          class="input"
          :class="{ bad: errors.password }"
          type="password"
          placeholder="至少 6 位"
          autocomplete="new-password"
        />
        <span v-if="errors.password" class="err">{{ errors.password }}</span>
      </label>

      <p v-if="message" class="alert" role="alert">{{ message }}</p>

      <button class="primary" type="submit" :disabled="submitting">
        {{ submitting ? '注册中…' : '注册并登录' }}
      </button>
    </form>

    <p class="foot">
      已有账号？<RouterLink class="link" to="/login">去登录</RouterLink>
    </p>
  </div>
</template>

<style scoped src="../../styles/auth-card.css"></style>
