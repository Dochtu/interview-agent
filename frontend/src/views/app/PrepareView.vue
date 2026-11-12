<script setup>
import { onMounted, reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { errorMessage } from '../../api/client'
import { analyzeSession, getSession, updateSessionInputs } from '../../api/sessions'

const route = useRoute()
const router = useRouter()
const sessionId = Number(route.params.id)

const session = ref(null)
const analysis = ref(null)
const loading = ref(true)
const busy = ref(false)
const message = ref('')
const warn = ref(typeof route.query.warn === 'string' ? route.query.warn : '')

// 补填表单回显会话里已有的 JD / 简历要点，避免二次编辑把原文覆盖掉
const form = reactive({ jd_text: '', resume_text: '' })
const editing = ref(false)

async function load(force = false) {
  if (busy.value) return
  loading.value = !analysis.value
  busy.value = true
  message.value = ''
  try {
    const { data: detail } = await getSession(sessionId)
    session.value = detail
    form.jd_text = detail.jd_text || ''
    form.resume_text = detail.resume_text || ''

    // 已经进行中 / 已结束的会话不该停在准备页，直接送回它该去的页面
    if (detail.status === 'finished') {
      router.replace(`/app/report/${sessionId}`)
      return
    }
    if (detail.round_count > 0) {
      router.replace(`/app/interview/${sessionId}`)
      return
    }

    const { data } = await analyzeSession(sessionId, force ? { force: true } : {})
    analysis.value = data
  } catch (error) {
    message.value = errorMessage(error, '准入分析失败')
  } finally {
    loading.value = false
    busy.value = false
  }
}

async function reanalyze() {
  await load(true)
}

async function saveInputs() {
  if (busy.value) return
  const patch = {}
  const oldJd = session.value?.jd_text || ''
  const oldResume = session.value?.resume_text || ''
  if (form.jd_text.trim() !== oldJd) patch.jd_text = form.jd_text.trim() || null
  if (form.resume_text.trim() !== oldResume) patch.resume_text = form.resume_text.trim() || null
  if (!Object.keys(patch).length) {
    message.value = '内容没有变化，无需重新分析'
    return
  }

  busy.value = true
  message.value = ''
  try {
    await updateSessionInputs(sessionId, patch)
    editing.value = false
    // 后端已清空 analysis 缓存，这里会重新走一次结构化解析（流程图里的回边）
    busy.value = false
    await load()
  } catch (error) {
    message.value = errorMessage(error, '保存失败')
    busy.value = false
  }
}

function cancelEdit() {
  editing.value = false
  form.jd_text = session.value?.jd_text || ''
  form.resume_text = session.value?.resume_text || ''
  message.value = ''
}

function enter() {
  router.push(`/app/interview/${sessionId}`)
}

onMounted(() => load())
</script>

<template>
  <section class="panel">
    <header class="head">
      <div>
        <p class="eyebrow">模拟面试 · 准备阶段</p>
        <h1>面试前准备</h1>
        <p class="sub">
          {{ analysis?.job_title || session?.job_title || '加载中…' }}
          · 查看岗位匹配提示，按需补充信息
        </p>
      </div>
    </header>

    <p v-if="warn" class="notice">{{ warn }}</p>

    <div v-if="loading" class="loading" role="status">正在解析岗位要求与简历，请稍候…</div>

    <div v-else-if="message && !analysis" class="empty">
      <p>{{ message }}</p>
      <button class="ghost" @click="load(true)">重试</button>
    </div>

    <template v-else-if="analysis">
      <section class="verdict" :class="{ no: !analysis.passed }" aria-labelledby="match-heading">
        <div class="verdict-body">
          <p class="match-label">岗位匹配</p>
          <h2 id="match-heading">
            {{ !analysis.passed ? '与岗位要求存在差距'
              : analysis.degraded || analysis.missing.length ? '部分信息待确认' : '岗位信息已整理' }}
          </h2>
          <p class="note">{{ analysis.note || '系统未给出额外说明' }}</p>
          <p v-if="!analysis.passed" class="note">可直接继续模拟练习，也可以先补充信息。</p>

          <template v-if="!analysis.passed">
            <ul v-if="analysis.unmatched.length" class="tag-list warn-list">
              <li v-for="(item, i) in analysis.unmatched" :key="i">{{ item }}</li>
            </ul>
            <p v-if="analysis.suggested_roles.length" class="suggest">
              更匹配的岗位方向：
              <span v-for="(role, i) in analysis.suggested_roles" :key="i" class="role">{{ role }}</span>
            </p>
          </template>
        </div>
        <div class="verdict-actions">
          <button class="primary" :disabled="busy || editing" @click="enter">
            {{ analysis.passed ? '进入面试 →' : '继续练习 →' }}
          </button>
          <p v-if="editing" class="note">请先保存或取消补充</p>
        </div>
      </section>

      <details class="analysis-details">
        <summary>查看岗位要求与候选人画像</summary>
        <div class="grid">
          <article class="card">
            <h3>硬性要求 <span class="count">{{ analysis.hard_requirements.length }}</span></h3>
            <ul v-if="analysis.hard_requirements.length" class="req">
              <li v-for="(item, i) in analysis.hard_requirements" :key="i">{{ item }}</li>
            </ul>
            <p v-else class="muted">JD 中没有明确的客观门槛</p>
          </article>

          <article class="card">
            <h3>加分要求 <span class="count">{{ analysis.soft_requirements.length }}</span></h3>
            <ul v-if="analysis.soft_requirements.length" class="req soft">
              <li v-for="(item, i) in analysis.soft_requirements" :key="i">{{ item }}</li>
            </ul>
            <p v-else class="muted">未识别到「优先 / 加分」类描述</p>
          </article>
        </div>

        <!-- 环节 2：候选人画像 -->
        <article class="card profile">
          <h3>候选人画像</h3>
          <div class="profile-grid">
            <div class="kv">
              <span class="k">工作年限</span>
              <span class="v">{{ analysis.profile.years || '未提及' }}</span>
            </div>
            <div class="kv">
              <span class="k">技能栈</span>
              <span class="tags">
                <span v-for="(s, i) in analysis.profile.skills" :key="i" class="pill">{{ s }}</span>
                <em v-if="!analysis.profile.skills.length" class="muted">未识别</em>
              </span>
            </div>
            <div class="kv">
              <span class="k">项目领域</span>
              <span class="tags">
                <span v-for="(s, i) in analysis.profile.domains" :key="i" class="pill">{{ s }}</span>
                <em v-if="!analysis.profile.domains.length" class="muted">未识别</em>
              </span>
            </div>
            <div class="kv">
              <span class="k">待重点考察</span>
              <span class="tags">
                <span v-for="(s, i) in analysis.profile.weak_dimensions" :key="i" class="pill warn-pill">{{ s }}</span>
                <em v-if="!analysis.profile.weak_dimensions.length" class="muted">无</em>
              </span>
            </div>
          </div>
          <ul v-if="analysis.profile.highlights.length" class="highlights">
            <li v-for="(s, i) in analysis.profile.highlights" :key="i">{{ s }}</li>
          </ul>
        </article>
      </details>

      <article class="card missing">
        <header class="missing-head">
          <div>
            <h3>信息完整性</h3>
            <p v-if="analysis.missing.length" class="muted">还有 {{ analysis.missing.length }} 项建议补充，补齐后出题会更贴合你的经历</p>
            <p v-else class="muted">信息已足够，可直接开始面试</p>
          </div>
          <button v-if="!editing" class="ghost small" @click="editing = true">补充信息</button>
        </header>

        <ul v-if="analysis.missing.length" class="missing-list">
          <li v-for="(item, i) in analysis.missing" :key="i">{{ item }}</li>
        </ul>

        <div v-if="editing" class="editor">
          <label class="field">
            <span class="label">JD 描述</span>
            <textarea v-model="form.jd_text" class="input area" rows="5" maxlength="8000"
              placeholder="粘贴岗位职责、技术栈与硬性门槛" />
          </label>
          <label class="field">
            <span class="label">候选人项目细节</span>
            <textarea v-model="form.resume_text" class="input area" rows="5" maxlength="8000"
              placeholder="技能栈、项目经历、年限、成果等" />
          </label>
          <div class="editor-foot">
            <span class="tip">保存后会清空解析缓存并重新分析</span>
            <button class="ghost small" :disabled="busy" @click="cancelEdit">取消</button>
            <button class="primary small" :disabled="busy" @click="saveInputs">
              {{ busy ? '重新分析中…' : '保存并重新分析' }}
            </button>
          </div>
        </div>
      </article>

      <p v-if="message" class="alert" role="alert">{{ message }}</p>

      <div v-if="analysis.degraded || busy" class="meta">
        <span v-if="analysis.degraded" class="chip warn-chip">暂时只能提供基础分析</span>
        <span v-if="busy" class="chip" role="status">正在重新分析…</span>
      </div>

      <footer class="foot">
        <RouterLink to="/app/start" class="ghost">返回修改岗位</RouterLink>
        <button class="ghost" :disabled="busy || editing" @click="reanalyze">
          {{ busy ? '分析中…' : '重新分析' }}
        </button>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.panel {
  padding: clamp(16px, 4vw, 32px);
  border-radius: 16px;
  background: var(--grad-panel);
  border: 1px solid rgba(255, 255, 255, .7);
  box-shadow: var(--shadow-panel);
}

.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 22px;
}

.eyebrow {
  font-size: 12px;
  letter-spacing: .12em;
  color: var(--accent);
}

h1 {
  margin-top: 6px;
  font-size: 24px;
  font-weight: 600;
  line-height: 1.3;
  overflow-wrap: anywhere;
  color: var(--ink);
}

.sub {
  margin-top: 7px;
  font-size: 14px;
  color: var(--ink-72);
  line-height: 1.6;
}

.ghost, .primary {
  min-height: 44px;
  padding: 0 16px;
  font-size: 13px;
  color: var(--ink-72);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-btn);
  text-decoration: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  transition: background .15s, color .15s, opacity .15s;
}

.ghost:hover:not(:disabled) {
  background: #fff;
  color: var(--ink);
}

.small {
  height: 30px;
  padding: 0 12px;
  font-size: 10px;
}

.primary {
  color: #fff;
  background: var(--action);
  border-color: transparent;
}

.primary:hover:not(:disabled) { opacity: .88; }
.ghost:disabled, .primary:disabled { opacity: .5; cursor: not-allowed; }

.notice, .alert {
  margin-bottom: 16px;
  padding: 9px 12px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--warn);
  background: var(--warn-wash);
  border-radius: var(--r-input);
}

.alert { color: var(--danger); background: var(--danger-wash); }

.loading, .empty {
  padding: 48px 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-58);
}

.empty .ghost { margin-top: 14px; }

/* 判定卡 */
.verdict {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 20px;
  border-radius: var(--r-card);
  background: var(--surface-flat);
  border: 1px solid var(--line-strong);
  box-shadow: var(--shadow-card);
}

.verdict-body { flex: 1; min-width: 0; }

.match-label { margin-bottom: 4px; font-size: 12px; color: var(--accent); }
.verdict.no .match-label { color: var(--warn); }

h2 { font-size: 18px; font-weight: 650; color: var(--ink); }

.verdict-actions .primary {
  height: 40px;
  font-size: 13px;
}

.note {
  margin-top: 6px;
  font-size: 13px;
  color: var(--ink-72);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.analysis-details { margin-top: 16px; }

.analysis-details > summary {
  padding: 10px 0;
  border-bottom: 1px solid var(--line-strong);
  font-size: 14px;
  color: var(--ink-72);
  cursor: pointer;
}

.analysis-details > summary:focus-visible,
.primary:focus-visible,
.ghost:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.tag-list { margin-top: 12px; display: flex; flex-wrap: wrap; gap: 7px; }

.tag-list li {
  padding: 4px 10px;
  font-size: 10px;
  color: var(--danger);
  background: var(--danger-wash);
  border-radius: var(--r-pill);
}

.suggest {
  margin-top: 12px;
  font-size: 11px;
  color: var(--ink-72);
}

.role {
  display: inline-block;
  margin: 0 4px;
  padding: 3px 9px;
  font-size: 10px;
  color: var(--accent);
  background: var(--accent-wash);
  border-radius: var(--r-pill);
}

/* 通用小卡 */
.grid {
  margin-top: 16px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  /* 两列等宽等高、顶部对齐；卡片自身不许再有外边距 */
  align-items: stretch;
}

.grid > .card { margin: 0; }

.card {
  padding: 18px 20px;
  border-radius: var(--r-card);
  background: rgba(255, 255, 255, .78);
  border: 1px solid rgba(255, 255, 255, .9);
}

/* 间距只作用于 .panel 直接子元素的「全宽卡片」之间。
   不能用裸的 .card + .card：它会命中 grid 内的第二张卡，
   给它加 14px 上外边距，导致右卡下沉且比左卡矮 14px。 */
.panel > .card + .card, .grid + .card { margin-top: 14px; }

h3 {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
  display: flex;
  align-items: center;
  gap: 8px;
}

.count {
  padding: 1px 7px;
  font-size: 10px;
  font-weight: 500;
  color: var(--accent);
  background: var(--accent-wash);
  border-radius: var(--r-pill);
}

.req {
  margin-top: 12px;
  padding-left: 16px;
  list-style: disc;
}

.req li {
  font-size: 11px;
  line-height: 1.8;
  color: var(--ink-72);
}

/* 两卡列表符号统一为实心圆点；硬性 / 加分靠标题区分，避免左右视觉不对称 */

.muted { margin-top: 10px; font-size: 11px; color: var(--ink-40); font-style: normal; }

/* 画像 */
.profile-grid {
  margin-top: 14px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px 20px;
}

.kv { display: flex; flex-direction: column; gap: 6px; }

.k { font-size: 10px; color: var(--ink-40); }
.v { font-size: 12px; color: var(--ink); }

.tags { display: flex; flex-wrap: wrap; gap: 6px; }

.pill {
  padding: 3px 9px;
  font-size: 10px;
  color: var(--ink-72);
  background: rgba(255, 255, 255, .9);
  border: 1px solid var(--line);
  border-radius: var(--r-pill);
}

.warn-pill { color: var(--warn); background: var(--warn-wash); border-color: transparent; }

.highlights {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
  list-style: none;
}

.highlights li {
  font-size: 11px;
  line-height: 1.8;
  color: var(--ink-58);
}

.highlights li::before { content: '·'; margin-right: 8px; color: var(--accent); }

/* 补填 */
.missing-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.missing-list {
  margin-top: 10px;
  padding-left: 16px;
  list-style: disc;
}

.missing-list li { font-size: 11px; line-height: 1.8; color: var(--warn); }

.editor {
  margin-top: 16px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}

.field { display: flex; flex-direction: column; gap: 6px; }
.label { font-size: 10px; color: var(--ink-58); }

.input {
  width: 100%;
  padding: 10px 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink);
  background: rgba(255, 255, 255, .92);
  border: 1px solid rgba(255, 255, 255, .9);
  border-radius: var(--r-input);
  outline: none;
  resize: vertical;
  transition: border-color .15s, background .15s;
}

.input::placeholder { color: var(--ink-hint); }
.input:focus { background: #fff; border-color: rgba(110, 92, 158, .4); }

.editor-foot {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.tip { margin-right: auto; font-size: 10px; color: var(--ink-40); }

.meta { margin-top: 16px; display: flex; flex-wrap: wrap; gap: 8px; }

.chip {
  padding: 4px 10px;
  font-size: 10px;
  color: var(--ink-58);
  background: rgba(255, 255, 255, .6);
  border-radius: var(--r-pill);
}

.warn-chip { color: var(--warn); background: var(--warn-wash); }

.foot {
  margin-top: 22px;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}

@media (max-width: 760px) {
  .panel { padding: 22px 18px; }
  .grid, .profile-grid, .editor { grid-template-columns: 1fr; }
  .verdict { flex-wrap: wrap; }
  .verdict-body { flex-basis: 100%; }
}
</style>
