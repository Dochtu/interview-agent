<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import * as adminApi from '../../api/admin'
import { errorMessage } from '../../api/client'
import DataTable from '../../components/base/DataTable.vue'
import GlassPanel from '../../components/base/GlassPanel.vue'
import PageHeader from '../../components/base/PageHeader.vue'
import StatusTag from '../../components/base/StatusTag.vue'

const rows = ref([])
const loading = ref(true)
const message = ref('')
const filter = ref('')
const keyword = ref('')

const columns = [
  { key: 'id', title: 'ID', width: '60px' },
  { key: 'username', title: '候选人' },
  { key: 'job_title', title: '岗位' },
  { key: 'status', title: '状态', width: '100px' },
  { key: 'round_count', title: '轮次', width: '80px', align: 'right' },
  { key: 'total_score', title: '总分', width: '80px', align: 'right' },
  { key: 'has_feedback', title: '反馈', width: '80px' },
  { key: 'created_at', title: '时间', width: '150px' },
  { key: 'actions', title: '', width: '90px', align: 'right' },
]

const filters = [
  { key: '', label: '全部' },
  { key: 'ongoing', label: '进行中' },
  { key: 'finished', label: '已完成' },
]

function statusText(status) {
  return status === 'finished' ? '已完成' : status === 'ongoing' ? '进行中' : '已中止'
}

function statusTone(status) {
  return status === 'finished' ? 'done' : status === 'ongoing' ? 'progress' : 'error'
}

function fmt(value) {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 16)
}

async function load() {
  loading.value = true
  message.value = ''
  try {
    const params = { limit: 100 }
    if (filter.value) params.status = filter.value
    if (keyword.value.trim()) params.keyword = keyword.value.trim()
    const { data } = await adminApi.sessions(params)
    rows.value = data
  } catch (error) {
    message.value = errorMessage(error, '会话列表加载失败')
  } finally {
    loading.value = false
  }
}

function changeFilter(key) {
  filter.value = key
  load()
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader title="会话" subtitle="全部面试场次，可下钻查看完整问答过程。">
      <template #actions>
        <button class="btn-pill" @click="load">刷新</button>
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="tabs">
        <button
          v-for="f in filters"
          :key="f.key"
          class="tab"
          :class="{ active: filter === f.key }"
          @click="changeFilter(f.key)"
        >
          {{ f.label }}
        </button>
      </div>

      <form class="search" @submit.prevent="load">
        <input v-model="keyword" placeholder="搜索候选人 / 岗位" aria-label="搜索会话" />
        <button type="submit" class="btn-pill">搜索</button>
      </form>
    </div>

    <p v-if="message" class="alert">{{ message }}</p>

    <GlassPanel padding="10px 16px" class="tall">
      <DataTable
        :columns="columns"
        :rows="rows"
        :loading="loading"
        :empty="!loading && rows.length === 0"
        empty-text="暂无会话"
      >
        <template #cell-status="{ row }">
          <StatusTag :tone="statusTone(row.status)">{{ statusText(row.status) }}</StatusTag>
        </template>

        <template #cell-round_count="{ row }">
          <span class="num">{{ row.round_count }}</span>
          <span v-if="row.answered_count !== undefined" class="sub-num num">
            / 已答 {{ row.answered_count }}
          </span>
        </template>

        <template #cell-total_score="{ row }">
          <span :class="row.total_score === null ? 'muted' : 'score'">
            {{ row.total_score ?? '—' }}
          </span>
        </template>

        <template #cell-has_feedback="{ row }">
          <StatusTag :tone="row.has_feedback ? 'done' : 'progress'">
            {{ row.has_feedback ? '已反馈' : '未反馈' }}
          </StatusTag>
        </template>

        <template #cell-created_at="{ row }">
          <span class="num">{{ fmt(row.created_at) }}</span>
        </template>

        <template #cell-actions="{ row }">
          <RouterLink :to="`/admin/sessions/${row.id}`" class="link">查看过程</RouterLink>
        </template>
      </DataTable>
    </GlassPanel>
  </div>
</template>

<style scoped>
.tall {
  min-height: 340px;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.tabs {
  display: flex;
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

.search input {
  width: 190px;
  height: 28px;
  padding: 0 10px;
  font-size: 11px;
  color: var(--ink);
  background: rgba(255, 255, 255, .7);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-pill);
  outline: none;
}

.search input:focus {
  border-color: var(--accent);
  background: #fff;
}

.search input::placeholder {
  color: var(--ink-40);
}

.link {
  font-size: 11px;
  color: var(--accent);
}

.link:hover {
  text-decoration: underline;
}

.sub-num {
  margin-left: 4px;
  font-size: 10px;
  color: var(--ink-40);
}

.alert {
  margin-bottom: 14px;
  padding: 8px 10px;
  font-size: 12px;
  color: var(--danger);
  background: rgba(154, 68, 72, .08);
  border-radius: var(--r-input);
}

.score {
  color: var(--accent);
  font-weight: 500;
}

.muted {
  color: var(--ink-40);
}
</style>
