<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '../../api/client'
import {
  answerRound,
  clarifyRound,
  finishSession,
  getSession,
  listRounds,
  streamQuestion,
} from '../../api/sessions'
import ArchivePanel from '../../components/business/ArchivePanel.vue'
import ClarificationThread from '../../components/business/ClarificationThread.vue'
import InterviewerIdentity from '../../components/business/InterviewerIdentity.vue'
import { DIMENSIONS, DIMENSION_HINT } from '../../config/dimensions'

const route = useRoute()
const router = useRouter()
const sessionId = Number(route.params.id)
const requests = new AbortController()

const session = ref(null)
const rounds = ref([])
const current = ref(null)
const questionDraft = ref(null)
const clarifyingText = ref('')
const answer = ref('')
const lastScores = ref([])
const shouldFinish = ref(false)
const finishReason = ref('')

const loading = ref(true)
const action = ref('')
const busy = computed(() => Boolean(action.value))
const message = ref('')
const workHeading = ref(null)
const answerField = ref(null)

const clarificationPhrases = [
  /^(?:再|更)?(?:详细|具体|简单)?地?(?:讲解|解释|说明|讲讲|说说)(?:一下|一遍)?(?:(?:这(?:个|道)?|当前)?(?:题目|问题|题意|题)(?:的意思)?)?(?:吗|呢)?$/u,
  /^再?换(?:个|种|一种)(?:说法|角度)(?:问|说|解释)?(?:一下)?(?:吗|呢)?$/u,
  /^(?:把)?(?:(?:这(?:个|道)?|当前)?(?:问题|题目|题))?再?(?:拆解|拆开|拆分|拆成几个小问题)(?:一下|来问|问)?(?:吗|呢)?$/u,
  /^(?:这(?:道|个)?题|这(?:个)?问题|题目)(?:具体|主要|到底)?(?:是想问什么|想问什么|是问什么|是什么意思)(?:呢)?$/u,
  /^我?(?:没听懂|没看懂|没理解)(?:这(?:道|个)?题|这(?:个)?问题|题意)?$/u,
]

function isClarificationRequest(text) {
  const phrase = text
    .replace(/\s+/g, '')
    .replace(/[。！？!?]+$/u, '')
    .replace(/^我(?:没听懂|没看懂|没理解)[，,。]/u, '')
    .replace(/^你?(?:能不能|可不可以|能否|能|可以|请你?|麻烦你?)/u, '')
  return clarificationPhrases.some((pattern) => pattern.test(phrase))
}

const askingClarification = computed(() => isClarificationRequest(answer.value))

const MAX_ROUNDS = 8
const covered = computed(() => new Set(rounds.value.map((r) => r.dimension)).size)
const coverage = computed(() => Math.round((covered.value / DIMENSIONS.length) * 100))
const shownQuestion = computed(() => action.value === 'question' ? questionDraft.value : current.value)
const questionLead = computed(() => {
  const question = shownQuestion.value
  const previous = rounds.value.at(-1)
  if (!question || !previous) return ''
  if (question.is_followup) return '我想顺着你刚才的回答，再确认一个细节。'
  if (question.dimension !== previous.dimension) return '谢谢，我们换个角度聊聊。'
  return '好，我们接着聊下一题。'
})

async function focusWorkHeading() {
  await nextTick()
  workHeading.value?.focus({ preventScroll: true })
}

async function load() {
  loading.value = true
  message.value = ''
  try {
    const [{ data: detail }, { data: list }] = await Promise.all([
      getSession(sessionId),
      listRounds(sessionId),
    ])
    session.value = detail

    if (detail.status === 'finished') {
      router.replace(`/app/report/${sessionId}`)
      return
    }

    rounds.value = list.filter((r) => r.answer_text)
    const pending = list.find((r) => !r.answer_text)

    if (pending) {
      current.value = pending
    } else {
      await fetchNext()
    }
  } catch (error) {
    message.value = errorMessage(error, '加载面试失败')
  } finally {
    loading.value = false
    if (!requests.signal.aborted && (current.value || shouldFinish.value)) await focusWorkHeading()
  }
}

async function fetchNext() {
  if (busy.value || requests.signal.aborted) return
  action.value = 'question'
  message.value = ''
  questionDraft.value = null
  try {
    const data = await streamQuestion(sessionId, (draft) => {
      questionDraft.value = draft
    }, requests.signal)
    shouldFinish.value = Boolean(data.should_finish)
    finishReason.value = data.finish_reason || ''
    current.value = data
    answer.value = ''
    lastScores.value = []
  } catch (error) {
    if (requests.signal.aborted) return
    // 后端硬终止：不再出下一题，把用户引导到报告页
    if (error.response?.data?.detail?.code === 'INTERVIEW_LIMIT_REACHED') {
      shouldFinish.value = true
      finishReason.value = errorMessage(error, '已达到终止条件')
      current.value = null
    } else {
      message.value = error.isAxiosError ? errorMessage(error, '出题失败，请重试') : error.message
    }
  } finally {
    questionDraft.value = null
    action.value = ''
    if (!loading.value && !requests.signal.aborted && (current.value || shouldFinish.value)) {
      await focusWorkHeading()
    }
  }
}

async function askClarification() {
  if (busy.value || !current.value) return
  const question = current.value
  const history = question.clarifications || []
  const text = answer.value.trim() || (history.length ? '能再换个角度说明一下吗？' : '能再详细讲解一下问题吗？')
  if (text.length > 500) {
    message.value = '澄清提问请控制在 500 字以内'
    return
  }

  message.value = ''
  clarifyingText.value = text
  action.value = 'clarify'
  try {
    const { data } = await clarifyRound(sessionId, question.round_id, text, history.length, requests.signal)
    current.value = { ...question, clarifications: [...history, data] }
    answer.value = ''
  } catch (error) {
    if (!requests.signal.aborted) message.value = errorMessage(error, '暂时无法澄清，请重试')
  } finally {
    clarifyingText.value = ''
    action.value = ''
    await nextTick()
    if (!requests.signal.aborted) answerField.value?.focus({ preventScroll: true })
  }
}

async function submitAnswer() {
  if (busy.value || !current.value) return
  const text = answer.value.trim()
  if (!text) {
    message.value = '请先作答再提交'
    return
  }
  if (askingClarification.value) {
    await askClarification()
    return
  }

  let askNext = false
  action.value = 'answer'
  message.value = ''
  try {
    const { data } = await answerRound(sessionId, current.value.round_id, text)
    lastScores.value = data.scores || []
    shouldFinish.value = Boolean(data.should_finish)
    finishReason.value = data.finish_reason || ''

    rounds.value = [
      ...rounds.value,
      {
        round_id: current.value.round_id,
        seq: current.value.seq,
        dimension: current.value.dimension,
        question_text: current.value.question_text,
        clarifications: current.value.clarifications,
        answer_text: text,
        comment: data.comment || '',
        evidence: data.evidence || {},
        is_followup: Boolean(current.value.is_followup),
        followup_depth: current.value.followup_depth,
        scores: data.scores || [],
      },
    ]
    current.value = null
    answer.value = ''
    askNext = !shouldFinish.value
  } catch (error) {
    message.value = errorMessage(error, '提交失败，请重试')
  } finally {
    action.value = ''
  }
  if (askNext) await fetchNext()
  else if (shouldFinish.value && !requests.signal.aborted) await focusWorkHeading()
}

async function finishAndReport() {
  if (busy.value) return
  if (!rounds.value.length) {
    message.value = '至少回答一轮才能生成报告'
    return
  }
  action.value = 'finish'
  message.value = ''
  try {
    await finishSession(sessionId)
    router.push(`/app/report/${sessionId}`)
  } catch (error) {
    message.value = errorMessage(error, '生成报告失败')
  } finally {
    action.value = ''
  }
}

onMounted(load)
onBeforeUnmount(() => requests.abort())
</script>

<template>
  <div class="layout">
    <div class="main-column">
      <header class="page-heading">
        <div class="session-title">
          <p>模拟面试</p>
          <h1>{{ session?.job_title || '面试作答' }}</h1>
        </div>
        <InterviewerIdentity class="interviewer" />
      </header>

      <p v-if="session && !rounds.length && !shouldFinish" class="opening">
        你好，我们一题一题来。题目有不清楚的地方，可以先问我。
      </p>
      <p v-if="loading && action !== 'question' && !current" class="work loading" role="status">正在准备面试…</p>

      <template v-else>
        <section v-if="action === 'question' || current" class="work current"
          :aria-labelledby="current ? 'current-question' : undefined"
          :aria-label="current ? undefined : '面试官正在出题'">
          <div class="question-meta">
            <InterviewerIdentity compact />
            <p v-if="shownQuestion" class="tag">
              第 {{ shownQuestion.seq }} 题 · {{ shownQuestion.dimension }}
              <span v-if="shownQuestion.is_followup" class="badge">追问</span>
            </p>
          </div>
          <p v-if="questionLead" class="question-lead">{{ questionLead }}</p>

          <template v-if="action === 'question'">
            <h2 v-if="questionDraft?.question_text" aria-hidden="true" class="streaming">{{ questionDraft.question_text }}</h2>
            <p class="result-hint" :class="{ 'visually-hidden': questionDraft?.question_text }" role="status">
              面试官正在准备下一问…
            </p>
          </template>
          <template v-else>
            <h2 id="current-question" ref="workHeading" tabindex="-1">{{ current.question_text }}</h2>
            <ClarificationThread :entries="current.clarifications" :pending="clarifyingText" />

            <form class="composer" @submit.prevent="submitAnswer">
              <div class="answer-heading">
                <label for="interview-answer">你的回答或澄清提问</label>
                <p v-if="DIMENSION_HINT[current.dimension]" id="answer-hint" class="hint">
                  {{ DIMENSION_HINT[current.dimension] }}
                </p>
              </div>
              <textarea
                id="interview-answer"
                ref="answerField"
                v-model="answer"
                class="area"
                rows="5"
                maxlength="4000"
                :readonly="busy"
                :aria-describedby="DIMENSION_HINT[current.dimension] ? 'answer-hint' : undefined"
                placeholder="输入你的回答，或问「能再详细讲解一下问题吗？」"
              />
              <div class="composer-foot">
                <span class="count">{{ answer.length }} / 4000</span>
                <div class="composer-actions">
                  <button v-if="!askingClarification" class="ghost" type="button" :disabled="busy" @click="askClarification">
                    {{ answer.trim() ? '作为澄清提问' : '请拆解题目' }}
                  </button>
                  <button class="primary" :disabled="busy || !answer.trim()" type="submit">
                    <template v-if="action === 'answer'">阅读回答中…</template>
                    <template v-else-if="action === 'clarify'">澄清中…</template>
                    <template v-else-if="askingClarification">发送澄清提问</template>
                    <template v-else>提交回答</template>
                  </button>
                </div>
              </div>
            </form>
          </template>
        </section>

        <section v-else-if="lastScores.length || shouldFinish" class="work" aria-labelledby="turn-result">
          <InterviewerIdentity v-if="shouldFinish" compact />
          <h2 id="turn-result" ref="workHeading" tabindex="-1">
            {{ shouldFinish ? '今天的面试先到这里' : '本轮评分' }}
          </h2>
          <p v-if="shouldFinish" class="question-lead">谢谢你的回答。复盘里会有每题的表现和接下来可以练习的方向。</p>
          <div v-if="lastScores.length" class="scores result-scores">
            <span v-for="s in lastScores" :key="s.dimension" class="score">
              {{ s.dimension }} <b>{{ s.score }}</b>
            </span>
          </div>
          <p v-if="shouldFinish" class="result-hint">{{ finishReason }}。</p>
          <div class="actions">
            <button v-if="!shouldFinish" class="primary" :disabled="busy" @click="fetchNext">
              重试出题
            </button>
            <button v-else-if="rounds.length" class="primary" :disabled="busy" @click="finishAndReport">
              {{ action === 'finish' ? '生成报告中…' : '查看复盘报告' }}
            </button>
          </div>
        </section>

        <div v-if="message" class="alert" role="alert">
          <p>{{ message }}</p>
          <button v-if="!session" class="ghost" :disabled="busy" @click="load">重试加载</button>
          <button v-else-if="!current && !shouldFinish && !lastScores.length"
            class="ghost" :disabled="busy" @click="fetchNext">
            {{ action === 'question' ? '出题中…' : '重试出题' }}
          </button>
        </div>
        <details v-if="rounds.length" class="history">
          <summary>
            <span>本场问答与评分</span>
            <span class="count">已答 {{ rounds.length }} 题</span>
          </summary>
          <article v-for="r in rounds" :key="r.round_id" class="turn">
            <p class="tag">
              第 {{ r.seq }} 题 · {{ r.dimension }}
              <span v-if="r.is_followup" class="badge">追问{{ r.followup_depth ? ` 第 ${r.followup_depth} 层` : '' }}</span>
            </p>
            <h3>{{ r.question_text }}</h3>
            <ClarificationThread :entries="r.clarifications" />
            <p class="past-answer">{{ r.answer_text }}</p>
            <div v-if="r.scores?.length" class="scores">
              <span v-for="s in r.scores" :key="s.dimension" class="score">
                {{ s.dimension }} <b>{{ s.score }}</b>
              </span>
            </div>
          </article>
        </details>
      </template>
    </div>

    <div class="rail">
      <section class="progress-panel" aria-labelledby="interview-progress">
        <h2 id="interview-progress">本场进度</h2>
        <div class="progress-label">
          <span>已答题数</span>
          <strong>{{ rounds.length }} / {{ MAX_ROUNDS }}</strong>
        </div>
        <progress :value="rounds.length" :max="MAX_ROUNDS" aria-label="已答题数" />
        <p class="progress-label coverage">
          <span>考察维度覆盖</span>
          <strong>{{ covered }} / {{ DIMENSIONS.length }} · {{ coverage }}%</strong>
        </p>
        <button
          v-if="!shouldFinish"
          class="ghost"
          :disabled="loading || busy || !rounds.length"
          @click="finishAndReport"
        >
          {{ action === 'finish' ? '生成报告中…' : '结束并生成报告' }}
        </button>
      </section>
      <ArchivePanel :current-id="sessionId" embedded />
    </div>
  </div>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 16px;
  align-items: start;
}

.main-column,
.rail {
  min-width: 0;
}

.main-column {
  padding: clamp(14px, 2vw, 22px);
  border: 1px solid rgba(255, 255, 255, .78);
  border-radius: 16px;
  background: var(--grad-panel);
  box-shadow: var(--shadow-panel);
}

.rail {
  display: grid;
  gap: 14px;
  position: sticky;
  top: 16px;
}

.page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.session-title { min-width: 0; }
.session-title p,
.tag {
  font-size: 13px;
  color: var(--accent);
}

.interviewer {
  flex: none;
  padding: 8px 12px 8px 8px;
  background: var(--surface);
  border: 1px solid var(--surface-strong);
  border-radius: var(--r-card);
}

.opening {
  margin: -2px 0 14px;
  color: var(--ink-72);
  font-size: 14px;
}

.question-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 12px;
}

.question-lead {
  margin-top: 10px;
  color: var(--ink-72);
  font-size: 14px;
}

.page-heading h1 {
  margin-top: 4px;
  font-size: 24px;
  font-weight: 600;
  line-height: 1.25;
  overflow-wrap: anywhere;
}

.work,
.progress-panel {
  padding: clamp(16px, 3vw, 24px);
  background: rgba(255, 255, 255, .86);
  border: 1px solid rgba(255, 255, 255, .92);
  border-radius: var(--r-card);
  box-shadow: var(--shadow-card);
}

.current {
  border-color: rgba(110, 92, 158, .26);
}

.work h2 {
  margin-top: 8px;
  font-size: 20px;
  font-weight: 600;
  line-height: 1.45;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.streaming::after {
  display: inline-block;
  width: 2px;
  height: 1em;
  margin-left: 4px;
  background: var(--accent);
  vertical-align: -.12em;
  content: '';
}

.loading {
  color: var(--ink-72);
}

.composer {
  margin-top: 24px;
}

.answer-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 16px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.answer-heading label {
  font-size: 14px;
  font-weight: 600;
}

.hint,
.count {
  font-size: 13px;
  color: var(--ink-72);
}

.area {
  display: block;
  width: 100%;
  min-height: 120px;
  padding: 12px 14px;
  color: var(--ink);
  background: var(--page-bg);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-input);
  font-size: 15px;
  line-height: 1.65;
  resize: vertical;
}

.area::placeholder {
  color: var(--ink-58);
}

.composer-foot,
.actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 14px;
}

.actions {
  justify-content: flex-end;
}

.composer-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.primary,
.ghost {
  min-height: 44px;
  padding: 0 16px;
  border-radius: var(--r-btn);
  font-size: 13px;
  font-weight: 550;
  white-space: nowrap;
}

.primary {
  color: var(--surface-flat);
  background: var(--action);
}

.ghost {
  color: var(--ink-72);
  border: 1px solid var(--line-strong);
}

.primary:hover:not(:disabled) {
  opacity: .88;
}

.ghost:hover:not(:disabled) {
  background: var(--accent-wash);
}

.primary:disabled,
.ghost:disabled {
  opacity: .5;
  cursor: not-allowed;
}

.work h2:focus-visible,
.area:focus-visible,
.primary:focus-visible,
.ghost:focus-visible,
.history summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.result-hint {
  margin-top: 12px;
  color: var(--ink-72);
  font-size: 14px;
}

.scores {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  margin-top: 10px;
  font-size: 13px;
}

.score b,
.progress-label strong,
.count {
  font-variant-numeric: tabular-nums;
}

.score b {
  margin-left: 3px;
  color: var(--accent);
}

.result-scores b {
  font-size: 18px;
}

.badge {
  display: inline-block;
  margin-left: 6px;
  padding: 1px 8px;
  border-radius: var(--r-pill);
  background: var(--accent-wash);
  font-size: 12px;
}

.alert {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
  padding: 10px 14px;
  color: var(--danger);
  background: var(--danger-wash);
  border-radius: var(--r-input);
  font-size: 14px;
}

.history {
  margin-top: 18px;
  padding: 0 16px;
  border-block: 1px solid var(--line-strong);
}

.history summary {
  padding: 12px 0;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.history summary .count {
  float: right;
  font-weight: 400;
}

.turn {
  padding: 16px 0;
  border-top: 1px solid var(--line);
}

.turn h3,
.past-answer {
  margin-top: 6px;
  font-size: 14px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.past-answer {
  color: var(--ink-72);
  white-space: pre-wrap;
}

.progress-panel {
  padding: 18px;
}

.progress-panel h2 {
  font-size: 16px;
}

.progress-label {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-top: 14px;
  color: var(--ink-72);
  font-size: 13px;
}

.progress-label strong {
  color: var(--accent);
}

.progress-panel progress {
  width: 100%;
  height: 8px;
  margin-top: 8px;
  accent-color: var(--accent);
}

.coverage {
  margin-top: 12px;
}

.progress-panel .ghost {
  width: 100%;
  margin-top: 18px;
}

@media (max-width: 900px) {
  .layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .rail {
    position: static;
  }
}
</style>
