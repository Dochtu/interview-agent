<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '../../api/client'
import { getReport, listSessions } from '../../api/sessions'

const props = defineProps({
  // 当前正在看的这一场，从列表里排除，避免点到自己
  currentId: { type: Number, default: 0 },
  embedded: { type: Boolean, default: false },
})

const router = useRouter()
const STORE_KEY = 'interview:archive:collapsed'

const collapsed = ref(props.embedded || localStorage.getItem(STORE_KEY) === '1')
const rows = ref([])
const loading = ref(!props.embedded)
const loaded = ref(false)
const message = ref('')

// 展开的场次 id 与已拉取过的报告，避免重复请求
const expanded = ref(0)
const details = ref({})
const detailLoading = ref(0)

const list = computed(() => rows.value.filter((r) => r.id !== props.currentId))
const reportedCount = computed(
  () => list.value.filter((r) => r.status === 'finished' && r.total_score !== null).length,
)

function toggle() {
  collapsed.value = !collapsed.value
  if (props.embedded) {
    if (!collapsed.value && !loaded.value && !loading.value) load()
  } else {
    localStorage.setItem(STORE_KEY, collapsed.value ? '1' : '0')
  }
}

function fmtDate(value) {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(5, 16)
}

function statusText(status) {
  return status === 'finished' ? '已完成' : status === 'ongoing' ? '进行中' : '已中止'
}

function jump(row) {
  router.push(row.status === 'finished' ? `/app/report/${row.id}` : `/app/interview/${row.id}`)
}

async function toggleDetail(row) {
  if (expanded.value === row.id) {
    expanded.value = 0
    return
  }
  expanded.value = row.id
  if (details.value[row.id]) return

  detailLoading.value = row.id
  message.value = ''
  try {
    const { data } = await getReport(row.id)
    details.value = { ...details.value, [row.id]: data }
  } catch (error) {
    message.value = errorMessage(error, '总结加载失败')
    expanded.value = 0
  } finally {
    detailLoading.value = 0
  }
}

async function load() {
  loading.value = true
  message.value = ''
  try {
    const { data } = await listSessions({ limit: 30 })
    rows.value = data
    loaded.value = true
  } catch (error) {
    message.value = errorMessage(error, '档案加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (!props.embedded) load()
})
</script>

<template>
  <aside class="side" :class="{ off: collapsed, embedded }">
    <button class="bar" :aria-expanded="!collapsed"
      :title="collapsed ? '展开面试档案' : '收起面试档案'" @click="toggle">
      <span v-if="embedded" class="bar-title">往期档案</span>
      <span v-else :class="collapsed ? 'bar-text' : 'bar-title'">面试档案</span>
      <span class="bar-icon" aria-hidden="true">{{ embedded ? (collapsed ? '+' : '−') : (collapsed ? '‹' : '›') }}</span>
    </button>

    <div v-if="!collapsed" class="body">
      <p v-if="loading" class="muted">加载中…</p>
      <template v-else>
        <p class="count num">共 {{ list.length }} 场 · 报告 {{ reportedCount }} 份</p>

        <article v-for="row in list" :key="row.id" class="item">
          <div class="head">
            <button class="job" @click="jump(row)">{{ row.job_title }}</button>
            <span class="score num">{{ row.total_score ?? '—' }}</span>
          </div>

          <div class="meta">
            <span class="date num">{{ fmtDate(row.created_at) }} · {{ row.round_count }} 轮</span>
            <span class="st" :class="row.status">{{ statusText(row.status) }}</span>
            <button
              v-if="row.status === 'finished'"
              class="more"
              @click="toggleDetail(row)"
            >
              {{ expanded === row.id ? '收起总结' : '看总结' }}
            </button>
          </div>

          <div v-if="expanded === row.id" class="detail">
            <p v-if="detailLoading === row.id" class="muted">总结加载中…</p>

            <template v-else-if="details[row.id]">
              <p class="dl good">优势</p>
              <ul>
                <li v-for="(s, i) in details[row.id].strengths" :key="i">{{ s }}</li>
                <li v-if="!details[row.id].strengths?.length" class="muted">暂无</li>
              </ul>

              <p class="dl bad">短板</p>
              <ul>
                <li v-for="(s, i) in details[row.id].weaknesses" :key="i">{{ s }}</li>
                <li v-if="!details[row.id].weaknesses?.length" class="muted">暂无</li>
              </ul>

              <p v-if="details[row.id].suggestion" class="sug">
                {{ details[row.id].suggestion }}
              </p>
            </template>
          </div>
        </article>

        <p v-if="!list.length" class="muted empty">这是你的第一场，还没有往期记录</p>
      </template>

      <p v-if="message" class="alert">{{ message }}</p>
    </div>
  </aside>
</template>

<style scoped>
.side {
  width: 320px;
  flex: none;
  position: sticky;
  top: 12px;
  max-height: calc(100vh - 92px);
  display: flex;
  flex-direction: column;
  border-radius: var(--r-card);
  background: rgba(255, 255, 255, .88);
  border: 1px solid rgba(255, 255, 255, .95);
  box-shadow: var(--shadow-card);
  overflow: hidden;
}

.side.off {
  width: 40px;
}

/* 顶部条：展开时是标题，折叠时是竖排文字 */
.bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 12px 14px;
  font-size: 11px;
  font-weight: 500;
  color: var(--ink-72);
  border-bottom: 1px solid var(--line);
  flex: none;
}

.side.off .bar {
  flex-direction: column;
  padding: 14px 0;
  border-bottom: none;
  gap: 10px;
}

.bar:hover {
  color: var(--ink);
  background: var(--surface);
}

.bar-text {
  writing-mode: vertical-rl;
  letter-spacing: .22em;
}

.bar-icon {
  font-size: 13px;
  color: var(--ink-40);
}

.body {
  padding: 10px 12px 14px;
  overflow-y: auto;
}

.count {
  margin: 2px 0 8px;
  font-size: 10px;
  color: var(--ink-40);
}

.item {
  padding: 9px 8px;
  border-radius: var(--r-panel);
  transition: background .15s;
}

.item + .item {
  border-top: 1px solid var(--line);
}

.item:hover {
  background: var(--surface);
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.job {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 500;
  color: var(--ink);
  text-align: left;
}

.job:hover {
  color: var(--accent);
}

.score {
  flex: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}

.meta {
  margin-top: 5px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 10px;
  color: var(--ink-40);
}

.st {
  padding: 1px 7px;
  border-radius: var(--r-pill);
}

.st.finished {
  color: var(--accent);
  background: var(--accent-wash);
}

.st.ongoing {
  color: var(--warn);
  background: var(--warn-wash);
}

.st.aborted {
  color: var(--danger);
  background: var(--danger-wash);
}

.more {
  margin-left: auto;
  font-size: 10px;
  color: var(--accent);
}

.more:hover {
  text-decoration: underline;
}

.detail {
  margin-top: 8px;
  padding: 9px 10px;
  border-radius: var(--r-input);
  background: var(--lilac-surface);
  border-left: 2px solid rgba(110, 92, 158, .28);
}

.dl {
  margin: 6px 0 3px;
  font-size: 10px;
  font-weight: 500;
}

.dl.good {
  color: #4E7A5C;
}

.dl.bad {
  color: var(--danger);
}

.detail ul {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.detail li {
  position: relative;
  padding-left: 10px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--ink-72);
}

.detail li::before {
  content: '';
  position: absolute;
  left: 2px;
  top: 8px;
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: var(--ink-40);
}

.sug {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed var(--line-strong);
  font-size: 11px;
  line-height: 1.7;
  color: var(--ink-58);
}

.muted {
  font-size: 11px;
  color: var(--ink-40);
}

.empty {
  padding: 24px 0;
  text-align: center;
}

.alert {
  margin-top: 8px;
  padding: 7px 9px;
  font-size: 11px;
  color: var(--danger);
  background: rgba(154, 68, 72, .07);
  border-radius: var(--r-input);
}

/* 窄屏放不下两列，档案栏落到底部并恢复展开宽度 */
@media (max-width: 1100px) {
  .side {
    width: auto;
    position: static;
    max-height: none;
  }

  .side.off {
    width: auto;
  }

  .side.off .bar {
    flex-direction: row;
    padding: 12px 14px;
  }

  .bar-text {
    writing-mode: horizontal-tb;
  }
}
.side.embedded {
  position: static;
  width: 100%;
  max-height: none;
  background: var(--surface-flat);
  border-color: var(--line-strong);
  box-shadow: none;
  transition: none;
}

.embedded .bar,
.embedded.off .bar {
  flex-direction: row;
  padding: 12px 18px;
  font-size: 13px;
}

.embedded .bar:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -3px;
}

.embedded .bar-icon {
  color: var(--accent);
}

.embedded .body {
  max-height: max(160px, calc(100vh - 360px));
}
</style>
