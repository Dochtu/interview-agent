<script setup>
import { onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'

import * as adminApi from '../../api/admin'
import { errorMessage } from '../../api/client'
import BaseButton from '../../components/base/BaseButton.vue'
import BaseField from '../../components/base/BaseField.vue'
import DataTable from '../../components/base/DataTable.vue'
import GlassPanel from '../../components/base/GlassPanel.vue'
import PageHeader from '../../components/base/PageHeader.vue'
import StatusTag from '../../components/base/StatusTag.vue'
import {
  FEEDBACK_CATEGORIES,
  FEEDBACK_STATUS,
  RATING_LABEL,
  fmtTime,
} from '../../config/feedback'

const stats = ref(null)
const rows = ref([])
const loading = ref(true)
const message = ref('')
const notice = ref('')

const statusFilter = ref('')
const ratingFilter = ref('')
const categoryFilter = ref('')
const keyword = ref('')

const dialogOpen = ref(false)
const current = ref(null)
const saving = ref(false)
const formError = ref('')
const confirmDelete = ref(false)
const form = reactive({ status: 'pending', admin_note: '' })

const columns = [
  { key: 'id', title: 'ID', width: '56px' },
  { key: 'username', title: '候选人' },
  { key: 'job_title', title: '岗位' },
  { key: 'rating', title: '评分', width: '90px' },
  { key: 'category', title: '分类', width: '100px' },
  { key: 'content', title: '反馈内容' },
  { key: 'status', title: '状态', width: '84px' },
  { key: 'created_at', title: '提交时间', width: '130px' },
  { key: 'actions', title: '', width: '64px', align: 'right' },
]

const statusTabs = [
  { key: '', label: '全部' },
  { key: 'pending', label: '待处理' },
  { key: 'reviewed', label: '处理中' },
  { key: 'resolved', label: '已解决' },
]

function stars(n) {
  return '★'.repeat(n) + '☆'.repeat(5 - n)
}

function statusLabel(s) {
  return (FEEDBACK_STATUS[s] || {}).label || s
}

function statusTone(s) {
  return (FEEDBACK_STATUS[s] || {}).tone || 'progress'
}

function short(text, n = 42) {
  if (!text) return '—'
  return text.length > n ? `${text.slice(0, n)}…` : text
}

function maxRatingCount() {
  const list = stats.value?.rating_distribution || []
  return Math.max(1, ...list.map((x) => x.count))
}

function buildParams() {
  const params = { limit: 100 }
  if (statusFilter.value) params.status = statusFilter.value
  if (ratingFilter.value) params.rating = Number(ratingFilter.value)
  if (categoryFilter.value) params.category = categoryFilter.value
  if (keyword.value.trim()) params.keyword = keyword.value.trim()
  return params
}

// 首屏：统计与列表一起取。任一失败都要把错误显示出来，
// 否则接口异常时页面只剩一排「—」，看不出是没数据还是没连上。
async function load() {
  loading.value = true
  message.value = ''
  try {
    const [s, l] = await Promise.all([
      adminApi.feedbackStats(),
      adminApi.feedbackList(buildParams()),
    ])
    stats.value = s.data
    rows.value = l.data
  } catch (error) {
    message.value = errorMessage(error, '反馈数据加载失败')
  } finally {
    loading.value = false
  }
}

// 筛选变化只重取列表：统计是全局口径，不随筛选变化
async function loadList() {
  loading.value = true
  message.value = ''
  try {
    const { data } = await adminApi.feedbackList(buildParams())
    rows.value = data
  } catch (error) {
    message.value = errorMessage(error, '反馈列表加载失败')
  } finally {
    loading.value = false
  }
}

function changeStatus(key) {
  statusFilter.value = key
  loadList()
}

function flash(text) {
  notice.value = text
  setTimeout(() => { notice.value = '' }, 3000)
}

function openDetail(row) {
  current.value = { ...row }
  form.status = row.status
  form.admin_note = row.admin_note || ''
  formError.value = ''
  confirmDelete.value = false
  dialogOpen.value = true
}

function closeDialog() {
  if (saving.value) return
  dialogOpen.value = false
  current.value = null
}

async function save() {
  if (saving.value || !current.value) return
  saving.value = true
  formError.value = ''
  try {
    await adminApi.patchFeedback(current.value.id, {
      status: form.status,
      admin_note: form.admin_note,
    })
    dialogOpen.value = false
    flash('反馈处理结果已保存')
    await load()
  } catch (error) {
    formError.value = errorMessage(error, '保存失败')
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (saving.value || !current.value) return
  if (!confirmDelete.value) {
    confirmDelete.value = true
    return
  }
  saving.value = true
  formError.value = ''
  try {
    await adminApi.deleteFeedback(current.value.id)
    dialogOpen.value = false
    flash('反馈已删除')
    await load()
  } catch (error) {
    formError.value = errorMessage(error, '删除失败')
  } finally {
    saving.value = false
    confirmDelete.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader title="反馈" subtitle="候选人面试后的主观反馈汇总与处理。">
      <template #actions>
        <button class="btn-pill" @click="load">刷新</button>
      </template>
    </PageHeader>

    <p v-if="notice" class="notice">{{ notice }}</p>
    <p v-if="message" class="alert">{{ message }}</p>

    <!-- 统计 -->
    <div class="cards">
      <GlassPanel padding="18px 20px">
        <p class="label">反馈总量</p>
        <p class="value num">{{ stats?.total ?? '—' }}</p>
        <p class="foot">近 7 天新增 {{ stats?.recent_7d ?? '—' }} 条</p>
      </GlassPanel>
      <GlassPanel padding="18px 20px">
        <p class="label">待处理</p>
        <p class="value num warn">{{ stats?.pending ?? '—' }}</p>
        <p class="foot">处理中 {{ stats?.reviewed ?? '—' }} 条</p>
      </GlassPanel>
      <GlassPanel padding="18px 20px">
        <p class="label">平均评分</p>
        <p class="value num accent">{{ stats?.avg_rating ?? '—' }}<em>/5</em></p>
        <p class="foot">样本 {{ stats?.avg_rating_samples ?? 0 }} 条</p>
      </GlassPanel>
      <GlassPanel padding="18px 20px">
        <p class="label">解决率</p>
        <p class="value num">{{ stats?.resolve_rate ?? '—' }}<em>%</em></p>
        <p class="foot">已解决 {{ stats?.resolved ?? '—' }} 条</p>
      </GlassPanel>
    </div>

    <div class="grid">
      <GlassPanel padding="20px">
        <h2 class="panel-title">评分分布</h2>
        <div v-if="stats?.total" class="dist">
          <div v-for="item in [...(stats.rating_distribution || [])].reverse()" :key="item.rating" class="dist-row">
            <span class="dist-label">{{ item.rating }} 星</span>
            <div class="track"><div class="fill" :style="{ width: `${item.count / maxRatingCount() * 100}%` }" /></div>
            <span class="dist-count num">{{ item.count }}</span>
          </div>
        </div>
        <p v-else class="empty">暂无反馈数据</p>
      </GlassPanel>

      <GlassPanel padding="20px">
        <h2 class="panel-title">问题分类</h2>
        <div v-if="stats?.total" class="cats">
          <div v-for="c in stats.category_distribution" :key="c.category" class="cat-row">
            <span>{{ c.category }}</span>
            <b class="num">{{ c.count }}</b>
          </div>
        </div>
        <p v-else class="empty">暂无反馈数据</p>
      </GlassPanel>
    </div>

    <!-- 筛选 -->
    <div class="toolbar">
      <div class="tabs">
        <button
          v-for="t in statusTabs"
          :key="t.key"
          class="tab"
          :class="{ active: statusFilter === t.key }"
          @click="changeStatus(t.key)"
        >
          {{ t.label }}
        </button>
      </div>
      <div class="right">
        <select v-model="ratingFilter" class="select" @change="loadList">
          <option value="">全部评分</option>
          <option v-for="n in [5, 4, 3, 2, 1]" :key="n" :value="n">{{ n }} 星</option>
        </select>
        <select v-model="categoryFilter" class="select" @change="loadList">
          <option value="">全部分类</option>
          <option v-for="c in FEEDBACK_CATEGORIES" :key="c" :value="c">{{ c }}</option>
        </select>
        <form class="search" @submit.prevent="loadList">
          <input v-model="keyword" placeholder="搜索内容 / 候选人" aria-label="搜索反馈" />
          <button type="submit" class="btn-pill">搜索</button>
        </form>
      </div>
    </div>

    <GlassPanel padding="10px 16px" class="tall">
      <div class="scroll">
        <DataTable
          :columns="columns"
          :rows="rows"
          :loading="loading"
          :empty="!loading && rows.length === 0"
          empty-text="暂无反馈"
        >
          <template #cell-rating="{ row }">
            <span class="stars">{{ stars(row.rating) }}</span>
          </template>

          <template #cell-content="{ row }">
            <span class="content" :title="row.content">{{ short(row.content) }}</span>
          </template>

          <template #cell-status="{ row }">
            <StatusTag :tone="statusTone(row.status)">{{ statusLabel(row.status) }}</StatusTag>
          </template>

          <template #cell-created_at="{ row }">
            <span class="num">{{ fmtTime(row.created_at) }}</span>
          </template>

          <template #cell-actions="{ row }">
            <button class="link" @click="openDetail(row)">处理</button>
          </template>
        </DataTable>
      </div>
      <p class="count">当前筛选 {{ rows.length }} 条</p>
    </GlassPanel>

    <!-- 处理弹窗 -->
    <div v-if="dialogOpen && current" class="overlay" @click.self="closeDialog">
      <div class="dialog" role="dialog" aria-modal="true">
        <header class="dialog-head">
          <h2>反馈 #{{ current.id }}</h2>
          <button class="close" type="button" aria-label="关闭" @click="closeDialog">×</button>
        </header>

        <div class="dialog-body">
          <div class="meta">
            <div><span>候选人</span><b>{{ current.username || '—' }}</b></div>
            <div><span>岗位</span><b>{{ current.job_title || '—' }}</b></div>
            <div><span>面试总分</span><b class="num">{{ current.total_score ?? '—' }}</b></div>
            <div><span>提交时间</span><b class="num">{{ fmtTime(current.created_at) }}</b></div>
          </div>

          <div class="orig">
            <div class="orig-head">
              <span class="stars big">{{ stars(current.rating) }}</span>
              <span class="rating-label">{{ RATING_LABEL[current.rating] }}</span>
              <span class="chip">{{ current.category }}</span>
              <StatusTag :tone="statusTone(current.status)">{{ statusLabel(current.status) }}</StatusTag>
            </div>
            <p class="orig-content">{{ current.content }}</p>
            <p class="orig-foot">候选人原文（不可修改）</p>
          </div>

          <p v-if="current.handler_name" class="handler">
            上次处理：{{ current.handler_name }} · {{ fmtTime(current.handled_at) }}
          </p>

          <label class="field">
            <span class="label">处理状态</span>
            <select v-model="form.status" class="select wide">
              <option value="pending">待处理</option>
              <option value="reviewed">处理中</option>
              <option value="resolved">已解决</option>
            </select>
          </label>

          <BaseField
            v-model="form.admin_note"
            label="管理员备注"
            textarea
            :rows="3"
            :maxlength="1000"
            placeholder="记录核实结论、跟进动作等；候选人可在自己的报告页看到"
          />

          <RouterLink :to="`/admin/sessions/${current.session_id}`" class="to-session">
            查看该场面试过程 →
          </RouterLink>

          <p v-if="formError" class="form-error">{{ formError }}</p>
        </div>

        <footer class="dialog-foot">
          <BaseButton
            size="sm"
            variant="ghost"
            class="danger"
            :loading="saving && confirmDelete"
            @click="remove"
          >
            {{ confirmDelete ? '确认删除' : '删除' }}
          </BaseButton>
          <span class="spacer" />
          <BaseButton size="sm" variant="ghost" :disabled="saving" @click="closeDialog">取消</BaseButton>
          <BaseButton size="sm" variant="solid" :loading="saving && !confirmDelete" @click="save">保存</BaseButton>
        </footer>
      </div>
    </div>
  </div>
</template>

<style scoped>
.notice,
.alert {
  margin-bottom: 14px;
  padding: 8px 10px;
  font-size: 12px;
  border-radius: var(--r-input);
}

.notice { color: var(--accent); background: var(--accent-wash); }
.alert { color: var(--danger); background: rgba(154, 68, 72, .08); }

.cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}

.label { font-size: 11px; color: var(--ink-40); }

.value {
  margin-top: 8px;
  font-size: 26px;
  font-weight: 600;
  color: var(--ink);
}

.value.accent { color: var(--accent); }
.value.warn { color: var(--warn); }

.value em {
  margin-left: 3px;
  font-size: 12px;
  font-style: normal;
  font-weight: 400;
  color: var(--ink-40);
}

.foot { margin-top: 6px; font-size: 11px; color: var(--ink-40); }

.grid {
  display: grid;
  grid-template-columns: 1.3fr 1fr;
  gap: 12px;
  margin-bottom: 18px;
}

@media (max-width: 860px) {
  .grid { grid-template-columns: 1fr; }
}

.panel-title { font-size: 12px; font-weight: 600; color: var(--ink); margin-bottom: 16px; }

.dist { display: flex; flex-direction: column; gap: 10px; }

.dist-row {
  display: grid;
  grid-template-columns: 40px 1fr 30px;
  align-items: center;
  gap: 10px;
}

.dist-label, .dist-count { font-size: 11px; color: var(--ink-58); }
.dist-count { text-align: right; }

.track { height: 7px; border-radius: 999px; background: rgba(42, 36, 56, .07); overflow: hidden; }
.fill { height: 100%; border-radius: 999px; background: var(--accent-soft); }

.cats { display: flex; flex-direction: column; gap: 9px; }
.cat-row { display: flex; justify-content: space-between; font-size: 12px; color: var(--ink-72); }
.cat-row b { color: var(--accent); }
.empty { font-size: 11px; color: var(--ink-40); }

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.tabs, .right { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

.tab {
  padding: 5px 12px;
  font-size: 12px;
  color: var(--ink-58);
  border-radius: 999px;
  transition: background .15s, color .15s;
}

.tab:hover { color: var(--ink); background: rgba(255, 255, 255, .55); }
.tab.active { color: var(--accent); background: var(--accent-wash); }

.search { display: flex; align-items: center; gap: 6px; }

.search input, .select {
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
.search input:focus, .select:focus { border-color: var(--accent); background: #fff; }
.search input::placeholder { color: var(--ink-40); }

.tall { min-height: 260px; }
.scroll { overflow-x: auto; }

.stars { font-size: 12px; letter-spacing: 1px; color: var(--accent); white-space: nowrap; }
.stars.big { font-size: 15px; letter-spacing: 2px; }
.content { font-size: 12px; color: var(--ink-72); }
.link { font-size: 11px; color: var(--accent); }
.link:hover { text-decoration: underline; }
.count { padding: 10px 12px 4px; font-size: 11px; color: var(--ink-40); }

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
  max-width: 520px;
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

.dialog-head h2 { font-size: 13px; font-weight: 600; color: var(--ink); }
.close { font-size: 18px; line-height: 1; color: var(--ink-40); }
.close:hover { color: var(--ink); }

.dialog-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
  max-height: 68vh;
  overflow-y: auto;
}

.meta {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  padding: 12px 14px;
  background: rgba(42, 36, 56, .03);
  border-radius: var(--r-input);
}

.meta div { display: flex; flex-direction: column; gap: 3px; }
.meta span { font-size: 10px; color: var(--ink-40); }
.meta b { font-size: 12px; font-weight: 500; color: var(--ink-72); }

.orig { padding: 14px; border: 1px solid var(--line); border-radius: var(--r-input); }
.orig-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.rating-label { font-size: 12px; color: var(--ink-72); }
.chip { padding: 2px 8px; font-size: 10px; color: var(--ink-58); background: rgba(42, 36, 56, .06); border-radius: 999px; }
.orig-content { margin-top: 10px; font-size: 12px; line-height: 1.8; color: var(--ink); white-space: pre-wrap; }
.orig-foot { margin-top: 8px; font-size: 10px; color: var(--ink-40); }
.handler { font-size: 11px; color: var(--ink-40); }

.field { display: flex; flex-direction: column; gap: 6px; }
.label { font-size: 12px; color: var(--ink-58); }

.select.wide {
  width: 100%;
  height: 36px;
  padding: 0 10px;
  font-size: 13px;
  border-radius: var(--r-input);
}

.to-session { font-size: 11px; color: var(--accent); }
.to-session:hover { text-decoration: underline; }

.form-error {
  padding: 8px 10px;
  font-size: 11px;
  color: var(--danger);
  background: var(--danger-wash);
  border-radius: var(--r-input);
}

.dialog-foot { display: flex; align-items: center; gap: 8px; padding: 14px 20px; border-top: 1px solid var(--line); }
.spacer { flex: 1; }
.dialog-foot .danger { color: var(--danger); }
</style>
