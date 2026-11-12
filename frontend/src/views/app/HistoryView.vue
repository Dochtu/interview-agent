<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '../../api/client'
import { listMyFeedback } from '../../api/feedback'
import { deleteSession, listSessions } from '../../api/sessions'

const router = useRouter()
const rows = ref([])
const feedbackIds = ref(new Set())
const loading = ref(true)
const message = ref('')
const confirmId = ref(null)
const deleting = ref(false)

const finished = computed(() => rows.value.filter((r) => r.status === 'finished' && r.total_score !== null))

const trend = computed(() => {
  const recent = finished.value.slice(0, 3).reverse()
  if (recent.length < 2) return ''
  const scores = recent.map((r) => r.total_score)
  const delta = scores[scores.length - 1] - scores[0]
  const dir = delta > 0 ? '提升' : delta < 0 ? '下降' : '持平'
  return `近 ${scores.length} 场总分 ${scores.join(' → ')}，整体${dir}${delta ? ` ${Math.abs(delta)} 分` : ''}。`
})

function statusText(status) {
  return status === 'finished' ? '已完成' : status === 'ongoing' ? '进行中' : '已中止'
}

function statusClass(status) {
  return status === 'finished' ? 'done' : status === 'ongoing' ? 'run' : 'stop'
}

function fmtDate(value) {
  if (!value) return '—'
  const s = String(value).replace('T', ' ')
  return s.slice(5, 16)
}

function open(row) {
  router.push(row.status === 'finished' ? `/app/report/${row.id}` : `/app/interview/${row.id}`)
}

// 删除是不可恢复操作，先就地二次确认，再发请求
async function remove(row) {
  if (deleting.value) return
  deleting.value = true
  message.value = ''
  try {
    await deleteSession(row.id)
    rows.value = rows.value.filter((r) => r.id !== row.id)
    const next = new Set(feedbackIds.value)
    next.delete(row.id)
    feedbackIds.value = next
    confirmId.value = null
  } catch (error) {
    message.value = errorMessage(error, '删除失败')
  } finally {
    deleting.value = false
  }
}

async function load() {
  loading.value = true
  message.value = ''
  try {
    const { data } = await listSessions({ limit: 50 })
    rows.value = data
    // 反馈状态是辅助信息，单独取；失败不该把历史列表一起挡掉
    try {
      const { data: mine } = await listMyFeedback({ limit: 100 })
      feedbackIds.value = new Set((mine || []).map((f) => f.session_id))
    } catch {
      feedbackIds.value = new Set()
    }
  } catch (error) {
    message.value = errorMessage(error, '加载历史记录失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <header class="head">
      <span class="title">历史记录</span>
      <span class="count num">共 {{ rows.length }} 场</span>
    </header>

    <p v-if="message" class="alert">{{ message }}</p>

    <section class="panel">
      <div v-if="loading" class="loading">加载中…</div>

      <template v-else>
        <div v-for="row in rows" :key="row.id" class="row">
          <button class="row-main" @click="open(row)">
            <div class="info">
              <span class="job">{{ row.job_title }}</span>
              <span class="meta num">
                {{ fmtDate(row.created_at) }} · 完成 {{ row.round_count }} 轮
                <span v-if="feedbackIds.has(row.id)" class="fb-mark">已反馈</span>
              </span>
            </div>
            <span class="status" :class="statusClass(row.status)">
              {{ statusText(row.status) }}
            </span>
            <span class="score num">
              {{ row.total_score ?? '—' }}
            </span>
          </button>

          <div class="row-actions">
            <button v-if="confirmId !== row.id" class="del" @click.stop="confirmId = row.id">
              删除
            </button>
            <template v-else>
              <button class="del confirm" :disabled="deleting" @click.stop="remove(row)">
                {{ deleting ? '删除中…' : '确认删除' }}
              </button>
              <button class="cancel" :disabled="deleting" @click.stop="confirmId = null">
                取消
              </button>
            </template>
          </div>
        </div>

        <p v-if="!rows.length" class="empty">还没有面试记录，去开始一场吧</p>
      </template>
    </section>

    <p v-if="trend" class="trend">
      <span class="trend-label">趋势</span>
      {{ trend }}
    </p>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 14px;
}

.title {
  font-size: 16px;
  font-weight: 600;
  color: var(--ink);
}

.count {
  font-size: 11px;
  color: var(--ink-40);
}

.alert {
  margin-bottom: 12px;
  padding: 8px 10px;
  font-size: 11px;
  color: var(--danger);
  background: rgba(154, 68, 72, .07);
  border-radius: var(--r-input);
}

.panel {
  padding: 6px;
  border-radius: var(--r-card);
  background: rgba(255, 255, 255, .86);
  border: 1px solid rgba(255, 255, 255, .92);
  backdrop-filter: blur(14px);
  box-shadow: var(--shadow-card);
}

.loading {
  padding: 40px 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-58);
}

.row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-right: 10px;
  border-radius: var(--r-panel);
  transition: background .15s;
}

.row + .row {
  border-top: 1px solid var(--line);
}

.row:hover {
  background: var(--lilac-surface);
}

/* 整行可点进入详情；删除按钮是它的兄弟节点，避免按钮嵌套 */
.row-main {
  flex: 1;
  min-width: 0;
  display: grid;
  grid-template-columns: 1fr 80px 56px;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border-radius: var(--r-panel);
  text-align: left;
}

.row-actions {
  flex: none;
  display: flex;
  align-items: center;
  gap: 6px;
}

.del {
  height: 22px;
  padding: 0 9px;
  font-size: 10px;
  color: var(--ink-40);
  border-radius: var(--r-pill);
  transition: color .15s, background .15s;
}

.del:hover:not(:disabled) {
  color: var(--danger);
  background: var(--danger-wash);
}

.del.confirm {
  color: #fff;
  background: var(--danger);
}

.del:disabled {
  opacity: .5;
  cursor: not-allowed;
}

.cancel {
  height: 22px;
  padding: 0 8px;
  font-size: 10px;
  color: var(--ink-40);
}

.cancel:hover:not(:disabled) {
  color: var(--ink-72);
}

.info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.job {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink);
}

.meta {
  font-size: 10px;
  color: var(--ink-40);
}

.fb-mark {
  margin-left: 6px;
  padding: 1px 7px;
  font-size: 10px;
  color: var(--accent);
  background: var(--accent-wash);
  border-radius: var(--r-pill);
}

.status {
  justify-self: start;
  padding: 3px 9px;
  font-size: 10px;
  border-radius: var(--r-pill);
}

.status.done {
  color: var(--accent);
  background: var(--accent-wash);
}

.status.run {
  color: var(--warn);
  background: var(--warn-wash);
}

.status.stop {
  color: var(--danger);
  background: var(--danger-wash);
}

.score {
  font-size: 14px;
  font-weight: 500;
  color: var(--ink);
  text-align: right;
}

.empty {
  padding: 40px 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-40);
}

.trend {
  margin-top: 14px;
  padding: 12px 16px;
  font-size: 11px;
  line-height: 1.7;
  color: var(--ink-58);
  background: rgba(255, 255, 255, .7);
  border-radius: var(--r-panel);
}

.trend-label {
  margin-right: 8px;
  color: var(--ink-40);
}
</style>
