<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import * as adminApi from '../../api/admin'
import { errorMessage } from '../../api/client'
import BaseButton from '../../components/base/BaseButton.vue'
import BaseField from '../../components/base/BaseField.vue'
import GlassPanel from '../../components/base/GlassPanel.vue'
import PageHeader from '../../components/base/PageHeader.vue'
import ScoreBar from '../../components/base/ScoreBar.vue'
import StatusTag from '../../components/base/StatusTag.vue'
import { DIMENSIONS } from '../../config/dimensions'
import { FEEDBACK_STATUS, RATING_LABEL, fmtTime } from '../../config/feedback'

const route = useRoute()
const router = useRouter()
const sessionId = Number(route.params.id)

const detail = ref(null)
const loading = ref(true)
const message = ref('')
const notice = ref('')
const contextOpen = ref(false)

const editOpen = ref(false)
const editingRound = ref(null)
const editForm = reactive({ scores: {}, comment: '' })
const saving = ref(false)
const formError = ref('')

const deleteOpen = ref(false)
const deleting = ref(false)

const rounds = computed(() => detail.value?.rounds || [])
const report = computed(() => detail.value?.report || null)
const feedback = computed(() => detail.value?.feedback || null)
const analysis = computed(() => detail.value?.analysis || null)
const profile = computed(() => analysis.value?.profile || null)

function statusText(s) {
  return s === 'finished' ? '已完成' : s === 'ongoing' ? '进行中' : '已中止'
}

function statusTone(s) {
  return s === 'finished' ? 'done' : s === 'ongoing' ? 'progress' : 'error'
}

function mainScore(round) {
  const hit = (round.scores || []).find((s) => s.dimension === round.dimension)
  return hit ? hit.score : null
}

function stars(n) {
  return '★'.repeat(n) + '☆'.repeat(5 - n)
}

function listText(value) {
  return Array.isArray(value) && value.length ? value.join('、') : '—'
}

async function load() {
  loading.value = true
  message.value = ''
  try {
    const { data } = await adminApi.sessionDetail(sessionId)
    detail.value = data
  } catch (error) {
    message.value = errorMessage(error, '会话过程加载失败')
  } finally {
    loading.value = false
  }
}

// ---- 修正单轮评分与评语 ----
function openEdit(round) {
  editingRound.value = round
  const map = {}
  for (const d of DIMENSIONS) {
    const hit = (round.scores || []).find((s) => s.dimension === d)
    map[d] = hit ? hit.score : 0
  }
  editForm.scores = map
  editForm.comment = round.comment || ''
  formError.value = ''
  editOpen.value = true
}

function closeEdit() {
  if (saving.value) return
  editOpen.value = false
  editingRound.value = null
}

async function saveEdit() {
  if (saving.value || !editingRound.value) return

  const scores = []
  for (const d of DIMENSIONS) {
    const raw = editForm.scores[d]
    if (raw === '' || raw === null || raw === undefined) continue
    const n = Number(raw)
    if (!Number.isInteger(n) || n < 0 || n > 100) {
      formError.value = `${d} 的分数需为 0–100 的整数`
      return
    }
    scores.push({ dimension: d, score: n })
  }
  if (!scores.length) {
    formError.value = '至少保留一个维度的评分'
    return
  }

  saving.value = true
  formError.value = ''
  try {
    const { data } = await adminApi.updateRound(sessionId, editingRound.value.round_id, {
      scores,
      comment: editForm.comment,
    })
    editOpen.value = false
    editingRound.value = null
    notice.value = data.report
      ? `已保存，报告总分重算为 ${data.report.total_score}`
      : '评分与评语已保存'
    await load()
    setTimeout(() => { notice.value = '' }, 4000)
  } catch (error) {
    formError.value = errorMessage(error, '保存失败')
  } finally {
    saving.value = false
  }
}

// ---- 删除整场记录 ----
async function doDelete() {
  if (deleting.value) return
  deleting.value = true
  try {
    await adminApi.deleteSession(sessionId)
    router.replace('/admin/sessions')
  } catch (error) {
    deleteOpen.value = false
    message.value = errorMessage(error, '删除失败')
  } finally {
    deleting.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader title="会话过程" :subtitle="`会话 #${sessionId} 的完整回放与记录修正`">
      <template #actions>
        <RouterLink to="/admin/sessions" class="btn-pill back">返回列表</RouterLink>
        <button class="btn-pill" @click="load">刷新</button>
        <button class="btn-pill danger" @click="deleteOpen = true">删除记录</button>
      </template>
    </PageHeader>

    <p v-if="notice" class="notice">{{ notice }}</p>
    <p v-if="message" class="alert">{{ message }}</p>
    <div v-if="loading" class="loading">正在加载会话过程…</div>

    <template v-else-if="detail">
      <!-- 概览 -->
      <GlassPanel padding="20px 22px" class="summary">
        <div class="sum-head">
          <div>
            <h2>#{{ detail.id }} · {{ detail.job_title }}</h2>
            <p class="sub">
              候选人 {{ detail.user.username }}
              <span v-if="detail.user.email">（{{ detail.user.email }}）</span>
              · 创建于 {{ fmtTime(detail.created_at) }}
            </p>
          </div>
          <StatusTag :tone="statusTone(detail.status)">{{ statusText(detail.status) }}</StatusTag>
        </div>

        <div class="metrics">
          <div class="metric"><span class="k">出题轮次</span><span class="v num">{{ detail.round_count }}</span></div>
          <div class="metric"><span class="k">已作答</span><span class="v num">{{ detail.answered_count }}</span></div>
          <div class="metric"><span class="k">目标覆盖度</span><span class="v num">{{ detail.target_coverage }}%</span></div>
          <div class="metric"><span class="k">总分</span><span class="v num accent">{{ report?.total_score ?? '—' }}</span></div>
          <div class="metric"><span class="k">结束时间</span><span class="v num small">{{ fmtTime(detail.ended_at) }}</span></div>
          <div class="metric"><span class="k">候选人反馈</span><span class="v small">{{ feedback ? `${feedback.rating} 星` : '未提交' }}</span></div>
        </div>
      </GlassPanel>

      <!-- 上下文：默认折叠，含简历等敏感信息 -->
      <GlassPanel padding="0" class="context">
        <button class="ctx-toggle" type="button" @click="contextOpen = !contextOpen">
          <span>会话上下文 · 岗位描述 / 候选人简历 / 准入分析</span>
          <span class="toggle-hint">{{ contextOpen ? '收起' : '展开' }}</span>
        </button>

        <div v-if="contextOpen" class="ctx-body">
          <div class="ctx-grid">
            <section>
              <p class="ctx-label">岗位描述 JD</p>
              <p class="ctx-text">{{ detail.jd_text || '未填写' }}</p>
            </section>
            <section>
              <p class="ctx-label">候选人简历</p>
              <p class="ctx-text">{{ detail.resume_text || '未填写' }}</p>
            </section>
          </div>

          <section v-if="analysis" class="analysis">
            <div class="analysis-head">
              <p class="ctx-label">阶段一 · 准入解析</p>
              <StatusTag :tone="analysis.passed ? 'done' : 'error'">
                {{ analysis.passed ? '达标放行' : '未达标' }}
              </StatusTag>
              <StatusTag v-if="analysis._degraded" tone="warn">规则降级</StatusTag>
            </div>
            <p v-if="analysis.note" class="ctx-note">{{ analysis.note }}</p>
            <div class="analysis-grid">
              <div><span class="k">硬性要求</span><p>{{ listText(analysis.hard_requirements) }}</p></div>
              <div><span class="k">软性要求</span><p>{{ listText(analysis.soft_requirements) }}</p></div>
              <div><span class="k">未匹配项</span><p>{{ listText(analysis.unmatched) }}</p></div>
              <div><span class="k">建议岗位</span><p>{{ listText(analysis.suggested_roles) }}</p></div>
            </div>
            <div v-if="profile" class="profile">
              <span class="k">候选人画像</span>
              <p>
                经验 {{ profile.years || '未提及' }}；技能 {{ listText(profile.skills) }}；
                领域 {{ listText(profile.domains) }}；薄弱维度 {{ listText(profile.weak_dimensions) }}
              </p>
              <p v-if="profile.highlights?.length">亮点：{{ profile.highlights.join('；') }}</p>
            </div>
          </section>
          <p v-else class="ctx-empty">该场面试没有准入解析缓存（可能在阶段一之前创建）。</p>
        </div>
      </GlassPanel>

      <!-- 过程时间线 -->
      <div class="timeline">
        <div class="node">
          <span class="dot start" />
          <div class="node-label">会话创建 · {{ fmtTime(detail.started_at || detail.created_at) }}</div>
        </div>

        <article v-for="r in rounds" :key="r.round_id" class="node">
          <span class="dot" :class="{ active: r.answer_text }" />
          <div class="node-body">
            <GlassPanel padding="18px 20px">
              <header class="round-head">
                <span class="seq num">第 {{ String(r.seq).padStart(2, '0') }} 轮</span>
                <span class="dim-tag">{{ r.dimension }}</span>
                <StatusTag v-if="r.is_followup" tone="warn">
                  追问 L{{ r.followup_depth }}
                </StatusTag>
                <StatusTag v-if="!r.answer_text" tone="progress">待作答</StatusTag>
                <span v-if="mainScore(r) !== null" class="round-score num">{{ mainScore(r) }}</span>
                <button class="round-edit" @click="openEdit(r)">编辑评分</button>
                <span class="round-time num">{{ fmtTime(r.created_at) }}</span>
              </header>

              <p class="q">{{ r.question_text }}</p>

              <div v-if="r.reference_points?.length" class="points">
                <span class="mini-label">出题参考要点</span>
                <span v-for="(p, i) in r.reference_points" :key="i" class="chip">{{ p }}</span>
              </div>

              <div v-if="r.answer_text" class="block answer">
                <span class="mini-label">候选人作答</span>
                <p>{{ r.answer_text }}</p>
              </div>
              <p v-else class="pending-note">该轮尚未作答，后续评分与评语未产生。</p>

              <div v-if="r.scores?.length" class="scores">
                <span class="mini-label">维度评分</span>
                <span v-for="s in r.scores" :key="s.dimension" class="score-chip">
                  {{ s.dimension }} <b class="num">{{ s.score }}</b>
                </span>
              </div>

              <p v-if="r.comment" class="comment"><span class="mini-label">模型评语</span>{{ r.comment }}</p>

              <div v-if="r.evidence && Object.keys(r.evidence).length" class="evidence">
                <span class="mini-label">评分证据句</span>
                <p v-for="(text, dim) in r.evidence" :key="dim">
                  <span class="ev-dim">{{ dim }}</span>「{{ text }}」
                </p>
              </div>

              <p v-if="r.followup_reason" class="followup">
                <span class="mini-label">追问依据</span>{{ r.followup_reason }}
              </p>
              <p v-else-if="r.need_followup" class="followup">
                <span class="mini-label">追问依据</span>本轮判定需要追问。
              </p>
            </GlassPanel>
          </div>
        </article>

        <div class="node">
          <span class="dot" :class="{ active: detail.finish_should }" />
          <div class="node-body">
            <GlassPanel padding="14px 18px" class="plain">
              <p class="plain-title">终止判定</p>
              <p class="plain-text">
                {{ detail.finish_should ? `已达终止条件：${detail.finish_reason}` : '按当前规则尚未触发终止条件' }}
                <span v-if="detail.status === 'finished'"> · 候选人已主动结束并生成报告</span>
              </p>
            </GlassPanel>
          </div>
        </div>

        <div v-if="report" class="node">
          <span class="dot active" />
          <div class="node-body">
            <GlassPanel padding="20px" class="report-card">
              <header class="report-head">
                <p class="plain-title">最终报告 · {{ fmtTime(report.created_at) }}</p>
                <span class="total num">{{ report.total_score }}<em>/100</em></span>
              </header>

              <div class="bars">
                <ScoreBar
                  v-for="d in report.dimension_scores"
                  :key="d.dimension"
                  :label="d.dimension"
                  :value="d.avg"
                />
              </div>

              <div class="report-grid">
                <div><span class="mini-label">优势</span><p>{{ listText(report.strengths) }}</p></div>
                <div><span class="mini-label">短板</span><p>{{ listText(report.weaknesses) }}</p></div>
              </div>
              <p class="suggestion"><span class="mini-label">提升建议</span>{{ report.suggestion || '暂无' }}</p>
            </GlassPanel>
          </div>
        </div>

        <div v-if="feedback" class="node">
          <span class="dot active" />
          <div class="node-body">
            <GlassPanel padding="18px 20px" class="feedback-card">
              <header class="report-head">
                <p class="plain-title">候选人反馈 · {{ fmtTime(feedback.created_at) }}</p>
                <StatusTag :tone="(FEEDBACK_STATUS[feedback.status] || {}).tone || 'progress'">
                  {{ (FEEDBACK_STATUS[feedback.status] || {}).label || feedback.status }}
                </StatusTag>
              </header>
              <p class="rating"><span class="stars">{{ stars(feedback.rating) }}</span>
                <span class="rating-label">{{ RATING_LABEL[feedback.rating] }}</span>
                <span class="cat">{{ feedback.category }}</span>
              </p>
              <p class="fb-content">{{ feedback.content }}</p>
              <p v-if="feedback.admin_note" class="admin-note">
                <span class="mini-label">管理员备注</span>{{ feedback.admin_note }}
              </p>
            </GlassPanel>
          </div>
        </div>

        <p v-if="!rounds.length && !report" class="no-rounds">
          该场面试还没有产生任何轮次记录。
        </p>
      </div>
    </template>

    <!-- 修正评分与评语 -->
    <div v-if="editOpen && editingRound" class="overlay" @click.self="closeEdit">
      <div class="dialog" role="dialog" aria-modal="true">
        <header class="dialog-head">
          <h2>修正第 {{ String(editingRound.seq).padStart(2, '0') }} 轮评分</h2>
          <button class="close" type="button" aria-label="关闭" @click="closeEdit">×</button>
        </header>

        <div class="dialog-body">
          <p class="dialog-q">{{ editingRound.question_text }}</p>

          <div class="score-inputs">
            <label v-for="d in DIMENSIONS" :key="d" class="score-field">
              <span>{{ d }}</span>
              <input
                v-model.number="editForm.scores[d]"
                type="number"
                min="0"
                max="100"
                step="1"
              />
            </label>
          </div>

          <BaseField
            v-model="editForm.comment"
            label="模型评语"
            textarea
            :rows="4"
            :maxlength="2000"
            placeholder="对该轮回答的评价与依据"
            hint="保存后按当前评分重算报告总分；优势/短板/建议由模型基于原评分生成，不会自动重写。"
          />

          <p v-if="formError" class="form-error">{{ formError }}</p>
        </div>

        <footer class="dialog-foot">
          <BaseButton size="sm" variant="ghost" :disabled="saving" @click="closeEdit">取消</BaseButton>
          <BaseButton size="sm" variant="solid" :loading="saving" @click="saveEdit">保存并重算</BaseButton>
        </footer>
      </div>
    </div>

    <!-- 删除确认 -->
    <div v-if="deleteOpen && detail" class="overlay" @click.self="deleteOpen = false">
      <div class="dialog" role="dialog" aria-modal="true">
        <header class="dialog-head">
          <h2>删除会话 #{{ detail.id }}</h2>
          <button class="close" type="button" aria-label="关闭" @click="deleteOpen = false">×</button>
        </header>

        <div class="dialog-body">
          <p class="danger-text">此操作不可恢复。</p>
          <p class="dialog-desc">
            将永久删除该场面试的 {{ detail.rounds.length }} 轮问答、
            {{ detail.report ? '1 份报告' : '0 份报告' }}、{{ detail.feedback ? '1 条候选人反馈' : '0 条反馈' }}。
          </p>
          <p class="dialog-desc muted">
            关联的评分记录会一并清除；该候选人的其余面试记录不受影响。
          </p>
        </div>

        <footer class="dialog-foot">
          <BaseButton size="sm" variant="ghost" :disabled="deleting" @click="deleteOpen = false">取消</BaseButton>
          <BaseButton size="sm" variant="solid" :loading="deleting" @click="doDelete">确认删除</BaseButton>
        </footer>
      </div>
    </div>
  </div>
</template>

<style scoped>
.back {
  display: inline-flex;
  align-items: center;
}

.alert {
  margin-bottom: 14px;
  padding: 8px 10px;
  font-size: 12px;
  color: var(--danger);
  background: rgba(154, 68, 72, .08);
  border-radius: var(--r-input);
}

.loading {
  padding: 60px 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-58);
}

.summary {
  margin-bottom: 14px;
}

.sum-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.sum-head h2 {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}

.sub {
  margin-top: 6px;
  font-size: 11px;
  color: var(--ink-40);
}

.metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 12px;
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.metric .k {
  font-size: 11px;
  color: var(--ink-40);
}

.metric .v {
  font-size: 18px;
  font-weight: 600;
  color: var(--ink);
}

.metric .v.accent {
  color: var(--accent);
}

.metric .v.small {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink-72);
}

/* 上下文折叠 */
.context {
  margin-bottom: 20px;
  overflow: hidden;
}

.ctx-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 14px 20px;
  font-size: 12px;
  color: var(--ink-72);
  text-align: left;
}

.ctx-toggle:hover {
  color: var(--ink);
  background: rgba(255, 255, 255, .5);
}

.toggle-hint {
  color: var(--accent);
}

.ctx-body {
  padding: 0 20px 20px;
  border-top: 1px solid var(--line);
}

.ctx-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 16px;
}

@media (max-width: 900px) {
  .ctx-grid { grid-template-columns: 1fr; }
}

.ctx-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-58);
  margin-bottom: 8px;
}

.ctx-text {
  max-height: 180px;
  overflow: auto;
  padding: 10px 12px;
  font-size: 12px;
  line-height: 1.7;
  white-space: pre-wrap;
  color: var(--ink-72);
  background: rgba(42, 36, 56, .03);
  border-radius: var(--r-input);
}

.analysis {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}

.analysis-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.analysis-head .ctx-label { margin-bottom: 0; }

.ctx-note {
  margin-top: 8px;
  font-size: 11px;
  color: var(--ink-58);
}

.analysis-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-top: 12px;
}

.analysis-grid .k,
.profile .k {
  display: block;
  font-size: 11px;
  color: var(--ink-40);
  margin-bottom: 4px;
}

.analysis-grid p,
.profile p {
  font-size: 12px;
  line-height: 1.6;
  color: var(--ink-72);
}

.profile {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--line);
}

.ctx-empty {
  margin-top: 14px;
  font-size: 11px;
  color: var(--ink-40);
}

/* 时间线 */
.timeline {
  position: relative;
  padding-left: 22px;
}

.timeline::before {
  content: '';
  position: absolute;
  left: 5px;
  top: 8px;
  bottom: 8px;
  width: 1px;
  background: var(--line-strong);
}

.node {
  position: relative;
  margin-bottom: 14px;
}

.dot {
  position: absolute;
  left: -22px;
  top: 14px;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: #fff;
  border: 2px solid var(--ink-24);
}

.dot.active {
  border-color: var(--accent);
  background: var(--accent-wash);
}

.dot.start {
  border-color: var(--ink-40);
}

.node-label {
  font-size: 11px;
  color: var(--ink-40);
  padding-top: 10px;
}

.round-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.seq {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
}

.dim-tag,
.chip,
.score-chip,
.cat,
.ev-dim {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 8px;
  font-size: 10px;
  color: var(--ink-58);
  background: rgba(42, 36, 56, .06);
  border-radius: 999px;
}

.round-score {
  font-size: 14px;
  font-weight: 600;
  color: var(--accent);
}

.round-time {
  margin-left: auto;
  font-size: 10px;
  color: var(--ink-40);
}

.q {
  font-size: 13px;
  line-height: 1.7;
  color: var(--ink);
  font-weight: 500;
}

.mini-label {
  display: block;
  margin-bottom: 6px;
  font-size: 10px;
  color: var(--ink-40);
}

.points {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 12px;
}

.points .mini-label { margin-bottom: 0; }

.block {
  margin-top: 14px;
  padding: 12px 14px;
  border-radius: var(--r-input);
  background: rgba(110, 92, 158, .05);
  border-left: 2px solid var(--accent-soft);
}

.block p {
  font-size: 12px;
  line-height: 1.8;
  white-space: pre-wrap;
  color: var(--ink-72);
}

.pending-note {
  margin-top: 12px;
  font-size: 11px;
  color: var(--ink-40);
}

.scores {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 14px;
}

.scores .mini-label { margin-bottom: 0; }

.score-chip b {
  margin-left: 4px;
  color: var(--accent);
}

.comment,
.suggestion,
.followup,
.fb-content {
  margin-top: 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-72);
}

.evidence {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: var(--r-input);
  background: rgba(42, 36, 56, .03);
}

.evidence p {
  font-size: 11px;
  line-height: 1.8;
  color: var(--ink-58);
}

.ev-dim {
  height: 18px;
  margin-right: 6px;
  font-size: 10px;
  color: var(--accent);
  background: var(--accent-wash);
}

.followup {
  color: var(--warn);
}

.plain-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
}

.plain-text {
  margin-top: 6px;
  font-size: 11px;
  color: var(--ink-58);
}

.report-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.total {
  font-size: 24px;
  font-weight: 600;
  color: var(--accent);
}

.total em {
  font-size: 11px;
  font-style: normal;
  font-weight: 400;
  color: var(--ink-40);
}

.bars {
  display: grid;
  gap: 12px;
}

.report-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}

@media (max-width: 700px) {
  .report-grid { grid-template-columns: 1fr; }
}

.report-grid p {
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-72);
}

.rating {
  display: flex;
  align-items: center;
  gap: 10px;
}

.stars {
  font-size: 15px;
  letter-spacing: 2px;
  color: var(--accent);
}

.rating-label {
  font-size: 12px;
  color: var(--ink-72);
}

.admin-note {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--line);
  font-size: 12px;
  color: var(--ink-58);
}

.no-rounds {
  padding: 20px 0;
  font-size: 12px;
  color: var(--ink-40);
}

/* ---- 记录修正 ---- */
.notice {
  margin-bottom: 14px;
  padding: 8px 10px;
  font-size: 12px;
  color: var(--accent);
  background: var(--accent-wash);
  border-radius: var(--r-input);
}

.btn-pill.danger {
  color: var(--danger);
  border-color: rgba(154, 68, 72, .3);
}

.btn-pill.danger:hover {
  color: #fff;
  background: var(--danger);
  border-color: var(--danger);
}

.round-edit {
  margin-left: auto;
  padding: 2px 8px;
  font-size: 10px;
  color: var(--accent);
  background: var(--accent-wash);
  border-radius: var(--r-pill);
}

.round-edit:hover {
  opacity: .8;
}

/* 编辑按钮接管右对齐，时间紧跟其后 */
.round-head .round-time {
  margin-left: 8px;
}

/* ---- 弹窗 ---- */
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
  max-width: 480px;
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

.close:hover {
  color: var(--ink);
}

.dialog-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
  max-height: 68vh;
  overflow-y: auto;
}

.dialog-q {
  padding: 10px 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-72);
  background: rgba(42, 36, 56, .03);
  border-radius: var(--r-input);
}

.score-inputs {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.score-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 11px;
  color: var(--ink-58);
}

.score-field input {
  height: 34px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--ink);
  background: rgba(255, 255, 255, .72);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-input);
  outline: none;
}

.score-field input:focus {
  border-color: var(--accent);
  background: #fff;
}

.form-error {
  padding: 8px 10px;
  font-size: 11px;
  color: var(--danger);
  background: var(--danger-wash);
  border-radius: var(--r-input);
}

.danger-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--danger);
}

.dialog-desc {
  font-size: 12px;
  line-height: 1.8;
  color: var(--ink-72);
}

.dialog-desc.muted {
  color: var(--ink-40);
}

.dialog-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 14px 20px;
  border-top: 1px solid var(--line);
}
</style>
