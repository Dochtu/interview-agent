<script setup>
import { reactive, ref } from 'vue'

import * as adminApi from '../../api/admin'
import { errorMessage } from '../../api/client'
import BaseButton from '../../components/base/BaseButton.vue'
import BaseField from '../../components/base/BaseField.vue'
import DataTable from '../../components/base/DataTable.vue'
import GlassPanel from '../../components/base/GlassPanel.vue'
import PageHeader from '../../components/base/PageHeader.vue'
import StatusTag from '../../components/base/StatusTag.vue'
import { DIMENSIONS } from '../../config/dimensions'

const DIFFICULTY_LABEL = { easy: '简单', medium: '中等', hard: '困难' }

const rows = ref([])
const loading = ref(false)
const message = ref('')
const keyword = ref('')
const dimension = ref('')
const sourceFilter = ref('')
const creating = ref(false)
const showForm = ref(false)

const importOpen = ref(false)
const importFile = ref(null)
const fileInput = ref(null)
const importing = ref(false)
const importResult = ref(null)

const form = reactive({
  question_text: '',
  answer_text: '',
  dimension: '专业能力',
  difficulty: 'medium',
  reference_points: '',
})

const columns = [
  { key: 'id', title: 'ID', width: '70px' },
  { key: 'question_text', title: '题目' },
  { key: 'dimension', title: '维度', width: '100px' },
  { key: 'difficulty', title: '难度', width: '80px' },
  { key: 'source', title: '来源', width: '100px' },
  { key: 'actions', title: '', width: '80px', align: 'right' },
]

async function load() {
  loading.value = true
  message.value = ''
  try {
    const params = { limit: 30 }
    if (keyword.value.trim()) params.keyword = keyword.value.trim()
    if (dimension.value) params.dimension = dimension.value
    if (sourceFilter.value) params.source = sourceFilter.value
    const { data } = await adminApi.questions(params)
    rows.value = data
  } catch (error) {
    message.value = errorMessage(error, '题库加载失败')
  } finally {
    loading.value = false
  }
}

function onFileChange(event) {
  importFile.value = event.target.files?.[0] || null
  importResult.value = null
}

async function runImport() {
  if (importing.value) return
  if (!importFile.value) {
    message.value = '请先选择一个文件'
    return
  }

  importing.value = true
  importResult.value = null
  message.value = ''
  try {
    const form = new FormData()
    form.append('file', importFile.value)
    const { data } = await adminApi.importQuestions(form)
    importResult.value = data

    // 导入后自动切到「自建与导入」，否则新题会被 2078 条外部题淹没
    keyword.value = ''
    dimension.value = ''
    sourceFilter.value = 'admin'
    await load()

    importFile.value = null
    if (fileInput.value) fileInput.value.value = ''
  } catch (error) {
    message.value = errorMessage(error, '导入失败')
  } finally {
    importing.value = false
  }
}

async function downloadTemplate(fmt) {
  try {
    await adminApi.downloadQuestionTemplate(fmt)
  } catch (error) {
    message.value = errorMessage(error, '模板下载失败')
  }
}

function resetForm() {
  form.question_text = ''
  form.answer_text = ''
  form.dimension = '专业能力'
  form.difficulty = 'medium'
  form.reference_points = ''
}

async function create() {
  if (creating.value) return
  message.value = ''

  if (form.question_text.trim().length < 5) {
    message.value = '题干至少 5 个字'
    return
  }
  if (form.answer_text.trim().length < 10) {
    message.value = '参考答案至少 10 个字，评分时要用'
    return
  }

  creating.value = true
  try {
    const points = form.reference_points
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean)

    await adminApi.createQuestion({
      question_text: form.question_text.trim(),
      answer_text: form.answer_text.trim(),
      dimension: form.dimension,
      difficulty: form.difficulty,
      reference_points: points,
    })
    resetForm()
    showForm.value = false
    await load()
  } catch (error) {
    message.value = errorMessage(error, '新增失败')
  } finally {
    creating.value = false
  }
}

async function remove(row) {
  const hint = `确认删除「${row.question_text.slice(0, 20)}」？`
  if (!window.confirm(hint)) return

  try {
    await adminApi.deleteQuestion(row.id)
    await load()
  } catch (error) {
    // 409 表示被历史会话引用，需要二次确认强制删除
    if (error.response?.status === 409) {
      if (window.confirm(`${errorMessage(error)}\n\n仍要强制删除吗？`)) {
        try {
          await adminApi.deleteQuestion(row.id, true)
          await load()
        } catch (inner) {
          message.value = errorMessage(inner, '强制删除失败')
        }
      }
      return
    }
    message.value = errorMessage(error, '删除失败')
  }
}

load()
</script>

<template>
  <div>
    <PageHeader title="知识库" subtitle="维护面试题目、参考答案与评分要点。">
      <template #actions>
        <BaseButton size="sm" variant="ghost" @click="showForm = !showForm">
          {{ showForm ? '收起表单' : '新增题目' }}
        </BaseButton>
        <BaseButton size="sm" variant="ghost" @click="load">刷新</BaseButton>
        <BaseButton size="sm" @click="importOpen = !importOpen">
          {{ importOpen ? '收起导入' : '导入文件' }}
        </BaseButton>
      </template>
    </PageHeader>

    <p v-if="message" class="alert">{{ message }}</p>

    <GlassPanel v-if="importOpen" padding="24px" class="form-panel">
      <p class="import-title">导入题目文件</p>
      <p class="import-desc">
        支持 JSON / CSV / Markdown，单文件最多 500 条、5MB。系统会自动去重，已保存的题目可立即在「自建与导入」中查看。
      </p>
      <div class="import-row">
        <input
          ref="fileInput"
          class="file"
          type="file"
          accept=".json,.csv,.md,.markdown,.txt"
          @change="onFileChange"
        />
        <BaseButton :loading="importing" :disabled="importing" @click="runImport">
          {{ importing ? '正在导入…' : '开始导入' }}
        </BaseButton>
      </div>
      <div class="import-links">
        <span>不确定格式？下载模板：</span>
        <button type="button" class="link-btn" @click="downloadTemplate('json')">JSON 模板</button>
        <button type="button" class="link-btn" @click="downloadTemplate('csv')">CSV 模板</button>
        <span class="import-note">必填：question_text、answer_text；可选：dimension、difficulty、reference_points</span>
      </div>

      <div v-if="importResult" class="import-result">
        <p class="result-line">
          解析 <b>{{ importResult.parsed }}</b> 条，成功入库
          <b class="ok">{{ importResult.imported }}</b> 条，重复跳过
          <b>{{ importResult.skipped_duplicate }}</b> 条，校验未通过
          <b>{{ importResult.skipped_invalid }}</b> 条，耗时 {{ importResult.elapsed_ms }}ms。
        </p>
        <p v-if="importResult.rejected.length" class="result-detail">
          <span v-for="(line, i) in importResult.rejected" :key="i">{{ line }}</span>
        </p>
        <p v-if="importResult.warnings.length" class="result-detail warn">
          <span v-for="(line, i) in importResult.warnings" :key="i">{{ line }}</span>
        </p>
      </div>
    </GlassPanel>

    <GlassPanel v-if="showForm" padding="24px" class="form-panel">
      <div class="form-grid">
        <BaseField v-model="form.question_text" label="题干" placeholder="一题只问一个具体知识点" />
        <div class="row">
          <label class="mini">
            <span>维度</span>
            <select v-model="form.dimension">
              <option v-for="d in DIMENSIONS" :key="d" :value="d">{{ d }}</option>
            </select>
          </label>
          <label class="mini">
            <span>难度</span>
            <select v-model="form.difficulty">
              <option v-for="(text, key) in DIFFICULTY_LABEL" :key="key" :value="key">
                {{ text }}
              </option>
            </select>
          </label>
        </div>
        <BaseField
          v-model="form.answer_text"
          label="参考答案"
          textarea
          :rows="4"
          placeholder="评分时作为参考标准，写清判断依据"
        />
        <BaseField
          v-model="form.reference_points"
          label="评分要点（每行一条，最多 6 条）"
          textarea
          :rows="3"
          placeholder="要点一&#10;要点二"
        />
        <BaseButton :loading="creating" @click="create">提交入库</BaseButton>
      </div>
    </GlassPanel>

    <GlassPanel padding="0">
      <div class="toolbar">
        <input
          v-model="keyword"
          class="search"
          placeholder="按语义搜索题目，例如：工具调用失败"
          @keyup.enter="load"
        />
        <select v-model="dimension" class="select" @change="load">
          <option value="">全部维度</option>
          <option v-for="d in DIMENSIONS" :key="d" :value="d">{{ d }}</option>
        </select>
        <select v-model="sourceFilter" class="select" @change="load">
          <option value="">全部来源</option>
          <option value="admin">自建与导入</option>
          <option value="external">外部题库</option>
        </select>
        <BaseButton size="sm" variant="ghost" @click="load">搜索</BaseButton>
      </div>

      <DataTable
        :columns="columns"
        :rows="rows"
        :loading="loading"
        :empty="!loading && rows.length === 0"
        empty-text="没有匹配的题目"
      >
        <template #cell-question_text="{ row }">
          <span class="q">{{ row.question_text }}</span>
          <span v-if="row.index_status === 'pending'" class="index-pending">语义索引同步中</span>
        </template>
        <template #cell-dimension="{ row }">
          <StatusTag tone="progress">{{ row.dimension }}</StatusTag>
        </template>
        <template #cell-difficulty="{ row }">
          <span class="diff">{{ DIFFICULTY_LABEL[row.difficulty] || row.difficulty }}</span>
        </template>
        <template #cell-source="{ row }">
          <span class="src" :class="{ own: row.source === 'admin' }">
            {{ row.source === 'admin' ? '自建 / 导入' : '外部题库' }}
          </span>
        </template>
        <template #cell-actions="{ row }">
          <button
            class="del"
            :disabled="row.source !== 'admin'"
            :title="row.source === 'admin' ? '删除这道自建题' : '外部导入题不在可管理范围'"
            @click="remove(row)"
          >
            删除
          </button>
        </template>
      </DataTable>
    </GlassPanel>
  </div>
</template>

<style scoped>
.index-pending {
  display: block;
  margin-top: 4px;
  color: var(--warn);
  font-size: 12px;
}
.alert {
  margin-bottom: 14px;
  padding: 8px 10px;
  font-size: 12px;
  color: var(--danger);
  background: rgba(154, 68, 72, .08);
  border-radius: var(--r-input);
}

.form-panel {
  margin-bottom: 18px;
}

.form-grid {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.row {
  display: flex;
  gap: 14px;
}

.mini {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
  color: var(--ink-58);
}

.mini select,
.select {
  min-height: 40px;
  padding: 0 8px;
  font-size: 12px;
  color: var(--ink);
  background: rgba(255, 255, 255, .72);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-input);
  outline: none;
}

.toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
}

.search {
  flex: 1 1 230px;
  min-width: 0;
  min-height: 40px;
  padding: 0 10px;
  font-size: 12px;
  background: rgba(255, 255, 255, .72);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-input);
  outline: none;
}

.search:focus {
  border-color: var(--accent);
  background: #fff;
}

.q {
  display: block;
  min-width: 160px;
  max-width: 460px;
  overflow-wrap: anywhere;
}

.del {
  font-size: 12px;
  color: var(--danger);
  white-space: nowrap;
}

.del:hover:not(:disabled) {
  text-decoration: underline;
}

.del:disabled {
  color: var(--ink-24);
  cursor: not-allowed;
}

.diff,
.src {
  font-size: 11px;
  color: var(--ink-58);
}

.src {
  padding: 2px 7px;
  border-radius: var(--r-pill);
  background: rgba(42, 36, 56, .06);
  white-space: nowrap;
}

.src.own {
  color: var(--accent);
  background: rgba(110, 92, 158, .12);
}

.import-title {
  font-size: 14px;
  font-weight: 500;
  color: var(--ink);
}

.import-desc {
  margin-top: 8px;
  max-width: 760px;
  font-size: 12px;
  line-height: 1.75;
  color: var(--ink-58);
}

.import-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
}

.file {
  flex: 0 1 auto;
  min-width: 0;
  font-size: 12px;
  color: var(--ink-72);
}

.file::file-selector-button {
  height: 30px;
  padding: 0 12px;
  margin-right: 12px;
  font-size: 12px;
  color: var(--ink-72);
  background: rgba(255, 255, 255, .8);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-pill);
  cursor: pointer;
}

.import-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 14px;
  font-size: 11px;
  color: var(--ink-40);
}

.link-btn {
  font-size: 11px;
  color: var(--accent);
  text-decoration: underline;
}

.import-note {
  width: 100%;
  color: var(--ink-40);
}

.import-result {
  margin-top: 16px;
  padding: 12px 14px;
  border-radius: var(--r-input);
  background: var(--surface);
  border: 1px solid var(--line);
}

.result-line {
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-72);
}

.result-line b {
  color: var(--ink);
}

.result-line b.ok {
  color: #2F7D5B;
}

.result-detail {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 8px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--danger);
}

.result-detail.warn {
  color: var(--warn, #9A6A2C);
}
</style>
