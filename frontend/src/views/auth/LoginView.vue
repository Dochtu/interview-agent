<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { backend, errorMessage } from '../../api/client'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

/**
 * 登录页分两个路口：
 *   candidate -> 面试应用
 *   admin     -> 管理控制台
 * 直接访问 /admin/* 被守卫弹回来时 redirect 带着 /admin，自动落到管理员这一边。
 * 其余情况记住上次选的身份，管理员退出再登录不用重新点。
 */
const IDENTITY_KEY = 'login:identity'
const identity = ref(
  String(route.query.redirect || '').startsWith('/admin')
    ? 'admin'
    : localStorage.getItem(IDENTITY_KEY) === 'admin'
      ? 'admin'
      : 'candidate',
)
const asAdmin = computed(() => identity.value === 'admin')

const form = reactive({ username: '', password: '', remember: true })
const errors = reactive({ username: '', password: '' })
const submitting = ref(false)
const message = ref('') // 登录失败的红色提示
const notice = ref('') // 身份对不上的暖色提示

const currentName = computed(() => auth.user?.username || '')
const backendDown = computed(() => backend.state === 'down')
const wrongRole = computed(
  () => asAdmin.value && Boolean(currentName.value) && auth.role !== 'admin',
)

function pick(id) {
  if (identity.value === id) return
  identity.value = id
  localStorage.setItem(IDENTITY_KEY, id)
  message.value = ''
  notice.value = ''
  errors.username = ''
  errors.password = ''
}

function validate() {
  errors.username = form.username.trim() ? '' : '请输入用户名'
  errors.password = form.password ? '' : '请输入密码'
  return !errors.username && !errors.password
}

async function submit() {
  if (submitting.value) return
  message.value = ''
  notice.value = ''
  if (!validate()) return

  submitting.value = true
  try {
    await auth.login(form.username.trim(), form.password)

    // 选了管理员，但账号不是管理员：停在这里说清楚，
    // 不要跳过去再被守卫静默送回应用端（那看起来像"路由坏了"）
    if (asAdmin.value && auth.role !== 'admin') {
      notice.value = `账号「${form.username.trim()}」不是管理员，进不了控制台。请换管理员账号，或切换到「求职者」。`
      return
    }

    // 回跳地址必须和所选身份同向，否则按身份去各自的首页
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    const prefix = asAdmin.value ? '/admin' : '/app'
    const target = redirect.startsWith(prefix)
      ? redirect
      : asAdmin.value
        ? '/admin/overview'
        : '/app/start'

    router.replace(target)
  } catch (error) {
    message.value = errorMessage(error, '登录失败，请检查用户名和密码')
  } finally {
    submitting.value = false
  }
}

// 已登录状态进来时补一次用户信息，用于显示「当前登录的是谁」
onMounted(async () => {
  if (auth.isLoggedIn && !auth.user) {
    try {
      await auth.fetchMe()
    } catch {
      // 令牌失效就当没登录，不影响填表
    }
  }
})

function goRegister() {
  router.push('/register')
}
</script>

<template>
  <div class="card">
    <!-- 两个路口：先选身份，再登录 -->
    <div class="roles" role="group" aria-label="登录身份">
      <button
        type="button"
        class="role"
        :class="{ active: !asAdmin }"
        :aria-pressed="!asAdmin"
        @click="pick('candidate')"
      >
        <span class="role-name">求职者</span>
        <span class="role-desc">练习面试</span>
      </button>

      <button
        type="button"
        class="role"
        :class="{ active: asAdmin }"
        :aria-pressed="asAdmin"
        @click="pick('admin')"
      >
        <span class="role-name">管理员</span>
        <span class="role-desc">进入控制台</span>
      </button>
    </div>

    <h2 class="title">{{ asAdmin ? '管理员登录' : '欢迎回来' }}</h2>
    <p class="sub">
      {{ asAdmin ? '登录后进入控制台，查看统计、题库与反馈' : '登录后继续上一次的面试练习' }}
    </p>

    <!-- 已经登录但身份不对，先把话说明白；提交失败时用下面那条更具体的提示 -->
    <p v-if="wrongRole && !notice" class="notice">
      当前登录的是「{{ currentName }}」，候选人账号进不了控制台。
      <button type="button" class="notice-link" @click="router.push('/app/start')">
        去应用端
      </button>
    </p>

    <form class="form" @submit.prevent="submit">
      <label class="field">
        <span class="label">用户名</span>
        <input
          v-model="form.username"
          class="input"
          :class="{ bad: errors.username }"
          :placeholder="asAdmin ? '请输入管理员用户名' : '请输入用户名'"
          autocomplete="username"
        />
        <span v-if="errors.username" class="err">{{ errors.username }}</span>
      </label>

      <label class="field">
        <span class="label">密码</span>
        <div class="with-eye">
          <input
            v-model="form.password"
            class="input"
            :class="{ bad: errors.password }"
            type="password"
            placeholder="请输入密码"
            autocomplete="current-password"
          />
          <span class="eye" aria-hidden="true">◉</span>
        </div>
        <span v-if="errors.password" class="err">{{ errors.password }}</span>
      </label>

      <div class="row">
        <label class="check">
          <input v-model="form.remember" type="checkbox" />
          <span>记住我</span>
        </label>
        <a class="link" href="#" @click.prevent>忘记密码？</a>
      </div>

      <p v-if="backendDown" class="offline">
        后端服务未连接，暂时无法登录。请启动后端，再点页面顶部的「重试连接」。
      </p>
      <p v-if="message" class="alert">{{ message }}</p>
      <p v-if="notice" class="notice">{{ notice }}</p>

      <button class="primary" type="submit" :disabled="submitting">
        {{ submitting ? '登录中…' : asAdmin ? '进入控制台' : '登录' }}
      </button>
    </form>

    <p v-if="!asAdmin" class="foot">
      还没有账号？<button class="link" type="button" @click="goRegister">立即注册</button>
    </p>
    <p v-else class="foot">管理员账号由系统分配，不开放注册</p>
  </div>
</template>

<style scoped>
.card {
  width: 100%;
  max-width: 400px;
  padding: 22px 26px 24px;
  border-radius: 16px;
  background: rgba(255, 255, 255, .97);
  border: 1px solid #fff;
  backdrop-filter: blur(22px);
  box-shadow: 0 30px 64px -38px rgba(86, 64, 96, .42), 0 2px 8px -4px rgba(86, 64, 96, .10);
}

.roles {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 20px;
}

.role {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  padding: 9px 12px;
  text-align: left;
  border: 1px solid transparent;
  border-radius: 10px;
  transition: background .16s, border-color .16s, box-shadow .16s;
}

.role:hover { background: #f8f4f7; border-color: rgba(42, 36, 56, .10); }
.role-name { font-size: 12px; font-weight: 500; color: var(--ink-58); }
.role-desc { font-size: 10px; color: var(--ink-40); }
.role.active {
  background: #fff;
  border-color: rgba(110, 92, 158, .55);
  box-shadow: 0 0 0 3px rgba(110, 92, 158, .08);
}
.role.active .role-name { color: var(--ink); font-weight: 600; }
.role.active .role-desc { color: var(--focus); }

.title { font-size: 19px; font-weight: 600; }
.sub { margin-top: 6px; font-size: 12px; color: var(--ink-58); }
.form { margin-top: 22px; display: flex; flex-direction: column; gap: 16px; }
.label { display: block; margin-bottom: 7px; font-size: 12px; color: var(--ink-58); }

.input {
  width: 100%;
  height: 38px;
  padding: 0 12px;
  font-size: 13px;
  background: #f7f3f6;
  border: 1px solid rgba(42, 36, 56, .08);
  border-radius: var(--r-input);
  outline: none;
  transition: border-color .15s, background .15s, box-shadow .15s;
}

.input::placeholder { color: rgba(42, 36, 56, .46); }
.input:focus { background: #fff; border-color: rgba(110, 92, 158, .55); box-shadow: 0 0 0 3px rgba(110, 92, 158, .10); }
.input.bad { border-color: var(--danger); }
.with-eye { position: relative; }
.with-eye .input { padding-right: 28px; }
.eye { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); font-size: 11px; color: var(--ink-40); }
.err { display: block; margin-top: 5px; font-size: 11px; color: var(--danger); }

.row { display: flex; align-items: center; justify-content: space-between; margin-top: -2px; }
.check { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--ink-58); cursor: pointer; }
.check input { width: 13px; height: 13px; accent-color: var(--action); }
.link { padding: 0; font-size: 11px; color: var(--focus); cursor: pointer; }
.link:hover { text-decoration: underline; }
.notice { margin-top: 14px; padding: 9px 11px; font-size: 11px; line-height: 1.7; color: var(--warn); background: var(--warn-wash); border-radius: var(--r-input); }
.notice-link { font-size: 11px; color: var(--focus); text-decoration: underline; }
.alert { padding: 8px 10px; font-size: 12px; color: var(--danger); background: rgba(154, 68, 72, .07); border-radius: var(--r-input); line-height: 1.5; }

.primary {
  height: 42px;
  margin-top: 4px;
  font-size: 13px;
  font-weight: 500;
  color: #fff;
  background: var(--action);
  border-radius: var(--r-btn);
  transition: opacity .15s;
}

.primary:hover:not(:disabled) { opacity: .88; }
.primary:disabled { opacity: .55; cursor: not-allowed; }
.foot { margin-top: 18px; font-size: 11px; color: var(--ink-58); text-align: center; }

/* 断线提示与"账号密码错误"分开：一个讲环境，一个讲输入 */
.offline {
  margin-top: 14px;
  padding: 9px 11px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--danger);
  background: var(--danger-wash);
  border-left: 2px solid var(--danger);
  border-radius: var(--r-input);
}
</style>
