<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import { errorMessage } from '../../api/client'
import { getMyFeedback, upsertMyFeedback } from '../../api/feedback'
import { getReport, listRounds, listSessions } from '../../api/sessions'
import ArchivePanel from '../../components/business/ArchivePanel.vue'
import { FEEDBACK_CATEGORIES, FEEDBACK_STATUS, RATING_LABEL, fmtTime } from '../../config/feedback'

const route = useRoute()
const sessionId = Number(route.params.id)

const report = ref(null)
const previous = ref(null)
const rounds = ref([])
const loading = ref(true)
const message = ref('')

const total = computed(() => report.value?.total_score ?? 0)
const delta = computed(() => {
  if (!report.value || previous.value === null) return null
  return report.value.total_score - previous.value
})

const actionLabels = {
  followup: '追问当前考察点',
  switch: '切换考察点',
  retrieve: '检索题库',
  finish: '建议结束',
}
const toolLabels = {
  search_question_bank: '题库检索',
  get_question_answer: '查阅题库参考',
  get_user_weak_dimensions: '查询历史薄弱维度',
}
const decisionSteps = computed(() => {
  const steps = rounds.value
    .filter((round) => round.agent_decision)
    .map((round) => ({ ...round.agent_decision, label: `第 ${round.seq} 题` }))
  if (report.value?.agent_finish) {
    steps.push({ ...report.value.agent_finish, label: '收尾' })
  }
  return steps
})

function scoreOf(round) {
  const hit = (round.scores || []).find((s) => s.dimension === round.dimension)
  return hit ? hit.score : null
}

async function load() {
  loading.value = true
  try {
    const [{ data: rep }, { data: list }, { data: sessions }] = await Promise.all([
      getReport(sessionId),
      listRounds(sessionId),
      listSessions({ limit: 20 }),
    ])
    report.value = rep
    rounds.value = list.filter((r) => r.answer_text)

    // 上一场有报告的分数，用于「较上次」
    const idx = sessions.findIndex((s) => s.id === sessionId)
    const older = idx >= 0 ? sessions.slice(idx + 1) : sessions
    const prev = older.find((s) => s.total_score !== null && s.status === 'finished')
    previous.value = prev ? prev.total_score : null
  } catch (error) {
    message.value = errorMessage(error, '报告加载失败')
  } finally {
    loading.value = false
  }
}

// ---- 本场反馈：未提交时填写，待处理时可修改，管理员处理后只读 ----
const feedback = ref(null)
const fbEditing = ref(false)
const fbSaving = ref(false)
const fbError = ref('')
const fbNotice = ref('')
const fbForm = reactive({ rating: 5, category: '系统体验', content: '' })

function stars(n) {
  return '★'.repeat(n) + '☆'.repeat(5 - n)
}

async function loadFeedback() {
  try {
    const { data } = await getMyFeedback(sessionId)
    feedback.value = data || null
  } catch (error) {
    // 反馈接口异常不该把整份报告挡掉，只在本卡片内提示
    fbError.value = errorMessage(error, '反馈加载失败')
  }
}

function startEdit() {
  if (!feedback.value) return
  fbForm.rating = feedback.value.rating
  fbForm.category = feedback.value.category
  fbForm.content = feedback.value.content
  fbError.value = ''
  fbNotice.value = ''
  fbEditing.value = true
}

async function submitFeedback() {
  if (fbSaving.value) return
  if (!fbForm.content.trim()) {
    fbError.value = '请填写具体说明'
    return
  }
  fbSaving.value = true
  fbError.value = ''
  try {
    const { data } = await upsertMyFeedback(sessionId, {
      rating: fbForm.rating,
      category: fbForm.category,
      content: fbForm.content.trim(),
    })
    feedback.value = data
    fbEditing.value = false
    fbNotice.value = '感谢反馈，已提交至管理后台'
    fbForm.content = ''
  } catch (error) {
    fbError.value = errorMessage(error, '反馈提交失败')
  } finally {
    fbSaving.value = false
  }
}

onMounted(() => {
  load()
  loadFeedback()
})
</script>

<template>
  <div class="layout">
    <div class="col">
      <div v-if="loading" class="loading">正在加载报告…</div>

      <section v-else-if="message" class="panel">
        <p class="empty">{{ message }}</p>
        <div class="center">
          <RouterLink to="/app/history" class="ghost">返回历史记录</RouterLink>
        </div>
      </section>

      <template v-else-if="report">
      <!-- 分数卡 -->
      <section class="panel score-panel">
        <header class="panel-head">
          <h1>面试报告 · {{ report.job_title }}</h1>
          <RouterLink to="/app/start" class="ghost">再面一场</RouterLink>
        </header>

        <div class="score-row">
          <div class="score-main">
            <span class="big num">{{ total }}</span>
            <span class="unit">总分 / 100</span>
          </div>
          <div class="score-side">
            <span class="delta">
              {{ delta === null ? '首场面试' : (delta >= 0 ? `较上次 +${delta}` : `较上次 ${delta}`) }}
            </span>
            <span class="rounds num">已答 {{ rounds.length }} 轮</span>
          </div>
        </div>

        <section class="next-practice" aria-labelledby="next-practice-heading">
          <h2 id="next-practice-heading">下次优先练什么</h2>
          <p class="suggestion">{{ report.suggestion || '本场暂无练习建议，可以先查看逐题反馈。' }}</p>
        </section>

        <div class="dims">
          <div v-for="d in report.dimension_scores" :key="d.dimension" class="dim">
            <span class="dim-label">{{ d.dimension }}</span>
            <div class="track">
              <div class="fill" :style="{ width: `${Math.min(100, d.avg)}%` }" />
            </div>
            <span class="dim-score num">{{ d.avg }}</span>
          </div>
        </div>
      </section>

      <section v-if="report.agent_plan?.targets?.length || decisionSteps.length" class="panel" aria-labelledby="agent-path-heading">
        <header class="panel-head">
          <h2 id="agent-path-heading">Agent 面试路径</h2>
          <span class="trace-meta">{{ decisionSteps.length }} 步决策</span>
        </header>
        <ul v-if="report.agent_plan?.targets?.length" class="plan-targets" aria-label="开场考察计划">
          <li v-for="target in report.agent_plan.targets" :key="target.dimension">
            <span>{{ target.dimension }}</span>
            <strong>{{ target.topic }}</strong>
          </li>
        </ul>
        <details v-if="decisionSteps.length" class="trace" open>
          <summary>查看决策与执行记录</summary>
          <ol>
            <li v-for="step in decisionSteps" :key="step.label">
              <p class="trace-step">
                <span>{{ step.label }}</span>
                <strong>{{ !step.source_seq && step.action === 'switch' ? '开始考察' : actionLabels[step.action] }}</strong>
                <span>{{ step.topic }}</span>
              </p>
              <p class="trace-focus">{{ step.focus }}</p>
              <p v-if="step.evidence" class="trace-meta">第 {{ step.source_seq }} 题原句「{{ step.evidence }}」</p>
              <ul v-if="step.tools?.length" class="trace-tools" aria-label="工具执行结果">
                <li v-for="(tool, index) in step.tools" :key="index">
                  {{ toolLabels[tool.name] || '工具' }} · {{ tool.status === 'error' ? '失败' : '已执行' }}
                </li>
              </ul>
              <p v-if="step.mode === 'fallback'" class="trace-meta">规则兜底</p>
            </li>
          </ol>
        </details>
      </section>

      <!-- 逐题复盘 -->
      <section class="panel review-panel">
        <header class="panel-head">
          <h2>逐题复盘</h2>
        </header>

        <article v-for="r in rounds" :key="r.round_id" class="review">
          <div class="review-head">
            <span class="no num">第 {{ String(r.seq).padStart(2, '0') }} 题</span>
            <span class="dim-tag">{{ r.dimension }}</span>
            <span v-if="r.is_followup" class="dim-tag followup">追问</span>
            <span v-if="scoreOf(r) !== null" class="review-score num">{{ scoreOf(r) }}</span>
          </div>
          <p class="q">{{ r.question_text }}</p>
          <div v-if="r.evidence && Object.keys(r.evidence).length" class="evidences">
            <p v-for="(text, dim) in r.evidence" :key="dim" class="evidence">
              <span class="ev-dim">{{ dim }}</span>
              <span class="ev-text">「{{ text }}」</span>
            </p>
          </div>
          <p v-if="r.comment" class="comment">{{ r.comment }}</p>
          <details v-if="r.reference_points?.length" class="comment">
            <summary>参考要点</summary>
            <ul>
              <li v-for="(point, index) in r.reference_points" :key="index">{{ point }}</li>
            </ul>
          </details>
        </article>
      </section>

      <!-- 优势短板 -->
      <div class="grid">
        <section class="panel">
          <p class="label">优势</p>
          <ul class="list good">
            <li v-for="(s, i) in report.strengths" :key="i">{{ s }}</li>
            <li v-if="!report.strengths?.length" class="muted">暂无</li>
          </ul>
        </section>

        <section class="panel">
          <p class="label">短板</p>
          <ul class="list weak">
            <li v-for="(s, i) in report.weaknesses" :key="i">{{ s }}</li>
            <li v-if="!report.weaknesses?.length" class="muted">暂无</li>
          </ul>
        </section>
      </div>

      <!-- 面试后主观反馈：提交到管理端反馈模块 -->
      <section class="panel">
        <header class="fb-head">
          <h2>本次面试反馈</h2>
          <span
            v-if="feedback"
            class="fb-status"
            :class="`fb-${feedback.status}`"
          >
            {{ (FEEDBACK_STATUS[feedback.status] || {}).label || feedback.status }}
          </span>
        </header>

        <div v-if="feedback && !fbEditing" class="fb-view">
          <p class="fb-stars">
            <span class="stars">{{ stars(feedback.rating) }}</span>
            <span>{{ RATING_LABEL[feedback.rating] }}</span>
            <em>{{ feedback.category }}</em>
          </p>
          <p class="fb-content">{{ feedback.content }}</p>
          <p v-if="feedback.admin_note" class="fb-note">
            <b>管理员回复</b>{{ feedback.admin_note }}
          </p>
          <p class="fb-time">提交于 {{ fmtTime(feedback.created_at) }}</p>
          <button v-if="feedback.editable" class="ghost" @click="startEdit">修改反馈</button>
          <p v-else class="fb-lock">反馈已进入处理流程，原文不可再修改</p>
        </div>

        <div v-else class="fb-form">
          <p class="fb-tip">你的评价会同步到管理后台，用于改进题库与面试体验。</p>

          <div class="fb-rate">
            <button
              v-for="n in 5"
              :key="n"
              type="button"
              class="star"
              :class="{ on: n <= fbForm.rating }"
              :aria-label="`${n} 星`"
              @click="fbForm.rating = n"
            >
              {{ n <= fbForm.rating ? '★' : '☆' }}
            </button>
            <span class="rate-label">{{ RATING_LABEL[fbForm.rating] }}</span>
          </div>

          <label class="fb-field">
            <span>反馈类型</span>
            <select v-model="fbForm.category">
              <option v-for="c in FEEDBACK_CATEGORIES" :key="c" :value="c">{{ c }}</option>
            </select>
          </label>

          <label class="fb-field">
            <span>具体说明</span>
            <textarea
              v-model="fbForm.content"
              rows="3"
              maxlength="1000"
              placeholder="例如：题目难度、追问是否合适、评分是否公允、页面体验…"
            />
          </label>

          <p v-if="fbError" class="fb-error">{{ fbError }}</p>
          <p v-if="fbNotice" class="fb-notice">{{ fbNotice }}</p>

          <div class="fb-actions">
            <button v-if="fbEditing" class="ghost" type="button" @click="fbEditing = false">取消</button>
            <button class="fb-submit" type="button" :disabled="fbSaving" @click="submitFeedback">
              {{ fbSaving ? '提交中…' : (feedback ? '保存修改' : '提交反馈') }}
            </button>
          </div>
        </div>
      </section>
      </template>
    </div>

    <!-- 右侧档案栏：随时对照往期总结 -->
    <ArchivePanel :current-id="sessionId" />
  </div>
</template>

<style scoped>
/* 左：报告正文；右：档案栏 */
.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 16px;
  align-items: start;
}

.col {
  min-width: 0;
}

@media (max-width: 1100px) {
  .layout {
    grid-template-columns: minmax(0, 1fr);
  }
}

.loading {
  padding: 60px 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-58);
}

.panel {
  padding: clamp(16px, 3vw, 22px) clamp(16px, 3vw, 24px);
  margin-bottom: 14px;
  border-radius: var(--r-card);
  background: rgba(255, 255, 255, .86);
  border: 1px solid rgba(255, 255, 255, .92);
  backdrop-filter: blur(14px);
  box-shadow: var(--shadow-card);
}

.score-panel {
  background: var(--grad-panel);
  border-color: rgba(255, 255, 255, .78);
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}

h1 {
  font-size: 22px;
  font-weight: 600;
  line-height: 1.3;
  color: var(--ink);
  overflow-wrap: anywhere;
}

h2 {
  font-size: 16px;
  font-weight: 600;
  color: var(--ink);
}

.ghost {
  display: inline-flex;
  align-items: center;
  min-height: 40px;
  flex-shrink: 0;
  padding: 5px 12px;
  font-size: 13px;
  color: var(--ink-72);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-btn);
}

.ghost:hover {
  color: var(--ink);
  border-color: var(--ink-40);
}

.score-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
}

.score-main {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.big {
  font-size: clamp(42px, 6vw, 54px);
  font-weight: 500;
  line-height: 1;
  letter-spacing: -.02em;
  color: var(--ink);
}

.unit {
  font-size: 11px;
  color: var(--ink-58);
}

.score-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
}

.delta {
  font-size: 11px;
  color: var(--accent);
  background: rgba(255, 255, 255, .7);
  padding: 4px 10px;
  border-radius: var(--r-pill);
}

.rounds {
  font-size: 10px;
  color: var(--ink-58);
}

.dims {
  margin-top: 22px;
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.dim {
  display: grid;
  grid-template-columns: 76px 1fr 40px;
  align-items: center;
  gap: 12px;
}

.dim-label {
  font-size: 11px;
  color: var(--ink-72);
}

.track {
  height: 3px;
  border-radius: var(--r-pill);
  background: rgba(42, 36, 56, .10);
  overflow: hidden;
}

.fill {
  height: 100%;
  border-radius: var(--r-pill);
  background: var(--accent);
  transition: width .6s ease;
}

.dim-score {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink);
  text-align: right;
}

.review-panel {
  background: rgba(255, 255, 255, .9);
}

.review + .review {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}

.review-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.no {
  font-size: 10px;
  color: var(--ink-40);
  letter-spacing: .04em;
}

.dim-tag {
  font-size: 10px;
  color: var(--accent);
  background: var(--accent-wash);
  padding: 2px 8px;
  border-radius: var(--r-pill);
}

.review-score {
  margin-left: auto;
  font-size: 13px;
  font-weight: 600;
  color: var(--accent);
}

.q {
  font-size: 15px;
  color: var(--ink);
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.followup {
  color: var(--accent);
  background: rgba(110, 92, 158, .12);
}

.evidences {
  margin-top: 9px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.evidence {
  display: flex;
  gap: 8px;
  align-items: baseline;
  font-size: 11px;
  line-height: 1.65;
}

.ev-dim {
  flex: 0 0 auto;
  padding: 1px 6px;
  font-size: 10px;
  color: var(--ink-58);
  background: rgba(42, 36, 56, .06);
  border-radius: var(--r-pill);
}

.ev-text {
  color: var(--ink-72);
  overflow-wrap: anywhere;
}

.comment {
  margin-top: 8px;
  padding: 10px 12px;
  font-size: 11px;
  line-height: 1.75;
  color: var(--ink-58);
  background: var(--surface);
  border-radius: var(--r-input);
}

.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}

@media (max-width: 760px) {
  .grid {
    grid-template-columns: 1fr;
  }
}

.label {
  font-size: 11px;
  color: var(--ink-58);
}

.list {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.list li {
  position: relative;
  padding-left: 13px;
  font-size: 12px;
  line-height: 1.65;
  color: var(--ink-72);
}

.list li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 8px;
  width: 4px;
  height: 4px;
  border-radius: 50%;
}

.good li::before {
  background: var(--accent);
}

.weak li::before {
  background: var(--warn);
}

.muted {
  color: var(--ink-40);
}

.next-practice {
  margin-top: 18px;
  padding: 14px 16px;
  background: var(--surface-strong);
  border-radius: var(--r-btn);
}

.next-practice h2 {
  color: var(--accent);
}

.suggestion {
  margin-top: 4px;
  font-size: 14px;
  line-height: 1.65;
  color: var(--ink-72);
  overflow-wrap: anywhere;
}

.plan-targets {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.plan-targets li {
  display: grid;
  align-content: start;
  gap: 4px;
  padding: 12px;
  background: var(--page-bg);
  border-radius: var(--r-btn);
  overflow-wrap: anywhere;
}

.plan-targets span,
.trace-meta {
  font-size: 12px;
  color: var(--ink-72);
}

.plan-targets strong,
.trace summary {
  font-size: 14px;
}

.trace summary {
  padding: 8px 0;
  color: var(--accent);
  cursor: pointer;
}

.trace ol > li {
  padding: 12px 0;
  border-top: 1px solid var(--line);
  overflow-wrap: anywhere;
}

.trace-step {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  font-size: 13px;
}

.trace-focus {
  margin: 4px 0;
  color: var(--ink-72);
  font-size: 14px;
}

.trace-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
  font-size: 12px;
  color: var(--accent);
}

.trace-tools li {
  padding: 3px 8px;
  border-radius: var(--r-input);
  background: var(--accent-wash);
}

@media (max-width: 760px) {
  .plan-targets { grid-template-columns: minmax(0, 1fr); }
}

.empty {
  font-size: 12px;
  color: var(--ink-58);
  text-align: center;
}

.center {
  margin-top: 14px;
  display: flex;
  justify-content: center;
}

/* ---- 面试后反馈 ---- */
.fb-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}

.fb-status {
  padding: 3px 9px;
  font-size: 10px;
  color: var(--ink-58);
  background: rgba(42, 36, 56, .06);
  border-radius: var(--r-pill);
}

.fb-resolved { color: var(--accent); background: var(--accent-wash); }
.fb-reviewed { color: var(--warn); background: var(--warn-wash); }

.fb-stars {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  color: var(--ink-72);
}

.fb-stars .stars {
  font-size: 15px;
  letter-spacing: 2px;
  color: var(--accent);
}

.fb-stars em {
  padding: 2px 8px;
  font-size: 10px;
  font-style: normal;
  color: var(--ink-58);
  background: rgba(42, 36, 56, .06);
  border-radius: var(--r-pill);
}

.fb-content {
  margin-top: 12px;
  font-size: 12px;
  line-height: 1.8;
  white-space: pre-wrap;
  color: var(--ink-72);
}

.fb-note {
  margin-top: 12px;
  padding: 10px 12px;
  font-size: 11px;
  line-height: 1.7;
  color: var(--ink-58);
  background: var(--accent-wash);
  border-radius: var(--r-input);
}

.fb-note b {
  display: block;
  margin-bottom: 4px;
  font-weight: 500;
  color: var(--accent);
}

.fb-time,
.fb-lock,
.fb-tip {
  margin-top: 10px;
  font-size: 10px;
  color: var(--ink-40);
}

.fb-view .ghost {
  display: inline-block;
  margin-top: 12px;
}

.fb-rate {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 12px;
}

.star {
  font-size: 20px;
  line-height: 1;
  color: var(--ink-24);
  transition: color .12s, transform .12s;
}

.star:hover { transform: scale(1.12); }
.star.on { color: var(--accent); }

.rate-label {
  margin-left: 8px;
  font-size: 11px;
  color: var(--ink-58);
}

.fb-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 14px;
}

.fb-field > span {
  font-size: 11px;
  color: var(--ink-58);
}

.fb-field select,
.fb-field textarea {
  width: 100%;
  padding: 9px 10px;
  font-size: 12px;
  color: var(--ink);
  background: rgba(255, 255, 255, .72);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-input);
  outline: none;
}

.fb-field select { height: 34px; }
.fb-field textarea { line-height: 1.7; resize: vertical; }
.fb-field select:focus,
.fb-field textarea:focus { border-color: var(--accent); background: #fff; }
.fb-field textarea::placeholder { color: var(--ink-40); }

.fb-error,
.fb-notice {
  margin-top: 10px;
  padding: 8px 10px;
  font-size: 11px;
  border-radius: var(--r-input);
}

.fb-error { color: var(--danger); background: var(--danger-wash); }
.fb-notice { color: var(--accent); background: var(--accent-wash); }

.fb-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 14px;
}

.fb-submit {
  height: 30px;
  padding: 0 16px;
  font-size: 11px;
  color: #fff;
  background: var(--action);
  border-radius: var(--r-pill);
}

.fb-submit:hover:not(:disabled) { opacity: .86; }
.fb-submit:disabled { opacity: .45; cursor: not-allowed; }
</style>
