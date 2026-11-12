<script setup>
import { computed, onMounted, reactive, ref } from 'vue'

import * as adminApi from '../../api/admin'
import { errorMessage } from '../../api/client'
import BaseButton from '../../components/base/BaseButton.vue'
import BaseField from '../../components/base/BaseField.vue'
import DataTable from '../../components/base/DataTable.vue'
import GlassPanel from '../../components/base/GlassPanel.vue'
import PageHeader from '../../components/base/PageHeader.vue'
import StatusTag from '../../components/base/StatusTag.vue'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()

const rows = ref([])
const loading = ref(true)
const message = ref('')
const notice = ref('')

const roleFilter = ref('')
const activeFilter = ref('')
const keyword = ref('')

const dialogOpen = ref(false)
const editing = ref(null)          // null = 新建
const saving = ref(false)
const formError = ref('')

const form = reactive({
  username: '',
  email: '',
  password: '',
  role: 'candidate',
  is_active: true,
})

const isSelf = computed(() => Boolean(editing.value && editing.value.id === auth.user?.id))
const editingUser = computed(() => Boolean(editing.value))

const columns = [
  { key: 'id', title: 'ID', width: '52px' },
  { key: 'username', title: '用户名' },
  { key: 'email', title: '邮箱' },
  { key: 'role', title: '角色', width: '84px' },
  { key: 'is_active', title: '状态', width: '76px' },
  { key: 'sessions', title: '场次', width: '64px', align: 'right' },
  { key: 'avg_total', title: '均分', width: '64px', align: 'right' },
  { key: 'feedback_count', title: '反馈', width: '64px', align: 'right' },
  { key: 'created_at', title: '注册时间', width: '130px' },
  { key: 'actions', title: '', width: '64px', align: 'right' },
]

const roleTabs = [
  { key: '', label: '全部' },
  { key: 'candidate', label: '候选人' },
  { key: 'admin', label: '管理员' },
]

function fmt(value) {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 16)
}

async function load() {
  loading.value = true
  message.value = ''
  try {
    const params = { limit: 100 }
    if (roleFilter.value) params.role = roleFilter.value
    if (activeFilter.value) params.is_active = activeFilter.value === 'active'
    if (keyword.value.trim()) params.keyword = keyword.value.trim()
    const { data } = await adminApi.users(params)
    rows.value = data
  } catch (error) {
    message.value = errorMessage(error, '用户列表加载失败')
  } finally {
    loading.value = false
  }
}

function changeRole(key) {
  roleFilter.value = key
  load()
}

function resetForm() {
  form.username = ''
  form.email = ''
  form.password = ''
  form.role = 'candidate'
  form.is_active = true
  formError.value = ''
}

function openCreate() {
  editing.value = null
  resetForm()
  dialogOpen.value = true
}

function openEdit(row) {
  editing.value = { ...row }
  form.username = row.username
  form.email = row.email || ''
  form.password = ''
  form.role = row.role
  form.is_active = row.is_active
  formError.value = ''
  dialogOpen.value = true
}

function closeDialog() {
  if (saving.value) return
  dialogOpen.value = false
  editing.value = null
}

const USERNAME_RE = /^[a-zA-Z0-9_]+$/
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

function validate() {
  if (!form.username.trim()) return '请输入用户名'
  if (!USERNAME_RE.test(form.username.trim())) return '用户名只能包含字母、数字和下划线'
  if (form.username.trim().length < 3) return '用户名至少 3 个字符'
  if (form.email.trim() && !EMAIL_RE.test(form.email.trim())) return '邮箱格式不正确'
  if (!editingUser.value && !form.password) return '新建账号必须设置初始密码'
  if (form.password && form.password.length < 6) return '密码至少 6 个字符'
  return ''
}

async function save() {
  if (saving.value) return
  formError.value = validate()
  if (formError.value) return

  const username = form.username.trim()
  const email = form.email.trim()
  let payload

  if (editingUser.value) {
    // 只提交变化的字段，避免无谓写库；密码留空表示不修改
    payload = {}
    if (username !== editing.value.username) payload.username = username
    if (email !== (editing.value.email || '')) payload.email = email
    if (form.role !== editing.value.role) payload.role = form.role
    if (form.is_active !== editing.value.is_active) payload.is_active = form.is_active
    if (form.password) payload.password = form.password
    if (!Object.keys(payload).length) {
      formError.value = '没有需要保存的修改'
      return
    }
  } else {
    payload = {
      username,
      email: email || null,
      password: form.password,
      role: form.role,
      is_active: form.is_active,
    }
  }

  saving.value = true
  formError.value = ''
  try {
    if (editingUser.value) await adminApi.updateUser(editing.value.id, payload)
    else await adminApi.createUser(payload)
    dialogOpen.value = false
    notice.value = editingUser.value ? '用户信息已保存' : '账号已创建'
    await load()
    setTimeout(() => { notice.value = '' }, 3000)
  } catch (error) {
    formError.value = errorMessage(error, '保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader title="用户" subtitle="维护候选人和管理员账号：资料、角色、启用状态与登录密码。">
      <template #actions>
        <button class="btn-pill" @click="load">刷新</button>
        <button class="btn-pill-solid" @click="openCreate">新建账号</button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="tabs">
        <button
          v-for="t in roleTabs"
          :key="t.key"
          class="tab"
          :class="{ active: roleFilter === t.key }"
          @click="changeRole(t.key)"
        >
          {{ t.label }}
        </button>
      </div>

      <div class="right">
        <select v-model="activeFilter" class="select" @change="load">
          <option value="">全部状态</option>
          <option value="active">已启用</option>
          <option value="inactive">已停用</option>
        </select>
        <form class="search" @submit.prevent="load">
          <input v-model="keyword" placeholder="搜索用户名 / 邮箱" aria-label="搜索用户" />
          <button type="submit" class="btn-pill">搜索</button>
        </form>
      </div>
    </div>

    <p v-if="notice" class="notice">{{ notice }}</p>
    <p v-if="message" class="alert">{{ message }}</p>

    <GlassPanel padding="10px 16px" class="tall">
      <div class="scroll">
        <DataTable
          :columns="columns"
          :rows="rows"
          :loading="loading"
          :empty="!loading && rows.length === 0"
          empty-text="暂无用户"
        >
          <template #cell-username="{ row }">
            <span>{{ row.username }}</span>
            <span v-if="row.id === auth.user?.id" class="self">当前账号</span>
          </template>

          <template #cell-email="{ row }">
            <span :class="row.email ? '' : 'muted'">{{ row.email || '—' }}</span>
          </template>

          <template #cell-role="{ row }">
            <StatusTag :tone="row.role === 'admin' ? 'done' : 'progress'">
              {{ row.role === 'admin' ? '管理员' : '候选人' }}
            </StatusTag>
          </template>

          <template #cell-is_active="{ row }">
            <StatusTag :tone="row.is_active ? 'done' : 'error'">
              {{ row.is_active ? '启用' : '停用' }}
            </StatusTag>
          </template>

          <template #cell-avg_total="{ row }">
            <span :class="row.avg_total === null ? 'muted' : 'score'">
              {{ row.avg_total ?? '—' }}
            </span>
          </template>

          <template #cell-created_at="{ row }">
            <span class="num">{{ fmt(row.created_at) }}</span>
          </template>

          <template #cell-actions="{ row }">
            <button class="link" @click="openEdit(row)">编辑</button>
          </template>
        </DataTable>
      </div>
    </GlassPanel>

    <!-- 新建 / 编辑弹窗 -->
    <div v-if="dialogOpen" class="overlay" @click.self="closeDialog">
      <div class="dialog" role="dialog" aria-modal="true">
        <header class="dialog-head">
          <h2>{{ editingUser ? `编辑用户 · ${editing.username}` : '新建账号' }}</h2>
          <button class="close" type="button" aria-label="关闭" @click="closeDialog">×</button>
        </header>

        <div class="dialog-body">
          <BaseField v-model="form.username" label="用户名" placeholder="字母、数字、下划线，3–50 位" />
          <BaseField v-model="form.email" label="邮箱" type="email" placeholder="选填，留空表示清空" />
          <BaseField
            v-model="form.password"
            label="登录密码"
            type="password"
            :placeholder="editingUser ? '留空表示不修改密码' : '至少 6 位'"
            :hint="editingUser ? '仅在需要重置密码时填写' : ''"
          />

          <label class="field">
            <span class="label">角色</span>
            <select v-model="form.role" class="select wide" :disabled="isSelf">
              <option value="candidate">候选人</option>
              <option value="admin">管理员</option>
            </select>
            <span v-if="isSelf" class="hint">不能修改当前登录账号的角色</span>
          </label>

          <label class="switch-row" :class="{ locked: isSelf }">
            <input v-model="form.is_active" type="checkbox" :disabled="isSelf" />
            <span>账号启用</span>
            <span v-if="isSelf" class="hint">不能停用当前登录账号</span>
          </label>

          <p v-if="formError" class="form-error">{{ formError }}</p>
        </div>

        <footer class="dialog-foot">
          <BaseButton variant="ghost" size="sm" :disabled="saving" @click="closeDialog">取消</BaseButton>
          <BaseButton variant="solid" size="sm" :loading="saving" @click="save">保存</BaseButton>
        </footer>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tall {
  min-height: 340px;
}

.scroll {
  overflow-x: auto;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.tabs,
.right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.tab {
  padding: 5px 12px;
  font-size: 12px;
  color: var(--ink-58);
  border-radius: 999px;
  transition: background .15s, color .15s;
}

.tab:hover {
  color: var(--ink);
  background: rgba(255, 255, 255, .55);
}

.tab.active {
  color: var(--accent);
  background: var(--accent-wash);
}

.search {
  display: flex;
  align-items: center;
  gap: 6px;
}

.search input,
.select {
  height: 28px;
  padding: 0 10px;
  font-size: 11px;
  color: var(--ink);
  background: rgba(255, 255, 255, .7);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-pill);
  outline: none;
}

.search input { width: 170px; }
.search input:focus,
.select:focus { border-color: var(--accent); background: #fff; }
.search input::placeholder { color: var(--ink-40); }

.select.wide {
  width: 100%;
  height: 36px;
  border-radius: var(--r-input);
  padding: 0 10px;
  font-size: 13px;
}

.select:disabled { opacity: .55; cursor: not-allowed; }

.notice,
.alert {
  margin-bottom: 14px;
  padding: 8px 10px;
  font-size: 12px;
  border-radius: var(--r-input);
}

.notice {
  color: var(--accent);
  background: var(--accent-wash);
}

.alert {
  color: var(--danger);
  background: rgba(154, 68, 72, .08);
}

.self {
  margin-left: 6px;
  font-size: 10px;
  color: var(--accent);
}

.link {
  font-size: 11px;
  color: var(--accent);
}

.link:hover { text-decoration: underline; }

.score { color: var(--accent); font-weight: 500; }
.muted { color: var(--ink-40); }

/* 弹窗 */
.overlay {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: rgba(42, 36, 56, .24);
  backdrop-filter: blur(3px);
}

.dialog {
  width: 100%;
  max-width: 420px;
  background: #fff;
  border-radius: var(--r-card);
  box-shadow: 0 24px 60px -24px rgba(42, 36, 56, .45);
  overflow: hidden;
}

.dialog-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid var(--line);
}

.dialog-head h2 {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
}

.close {
  font-size: 18px;
  line-height: 1;
  color: var(--ink-40);
}

.close:hover { color: var(--ink); }

.dialog-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
  max-height: 65vh;
  overflow-y: auto;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.label {
  font-size: 12px;
  color: var(--ink-58);
}

.hint {
  font-size: 11px;
  color: var(--ink-40);
}

.switch-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--ink-72);
}

.switch-row input {
  width: 15px;
  height: 15px;
  accent-color: var(--accent);
}

.switch-row.locked { opacity: .6; }

.form-error {
  padding: 8px 10px;
  font-size: 11px;
  color: var(--danger);
  background: var(--danger-wash);
  border-radius: var(--r-input);
}

.dialog-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 14px 20px;
  border-top: 1px solid var(--line);
}
</style>
