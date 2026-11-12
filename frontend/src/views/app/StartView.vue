<script setup>
import { computed, nextTick, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { errorMessage } from '../../api/client'
import { createSession, uploadResume } from '../../api/sessions'

const router = useRouter()

const RESUME_TYPES = ['pdf', 'doc', 'docx', 'txt']
const MAX_RESUME_MB = 10
const MB = 1024 * 1024
const resumeAccept = RESUME_TYPES.map((type) => `.${type}`).join(',')
const resumeFormats = RESUME_TYPES.join('、').toUpperCase()

const form = reactive({ job_title: '', jd_text: '', resume_text: '' })
const file = ref(null)
const fileInput = ref(null)
const chooseButton = ref(null)
const fileError = ref('')
const dragDepth = ref(0)
const error = ref('')
const submitting = ref(false)
const stage = ref('')
const uploadPercent = ref(null)

const stageLabel = computed(() => ({
  creating: '正在创建面试…',
  uploading: '正在上传简历…',
  parsing: '正在解析简历…',
}[stage.value] || ''))

const fileSize = computed(() => {
  const bytes = file.value?.size ?? 0
  if (bytes < 1024) return `${bytes} B`
  if (bytes < MB) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / MB).toFixed(1)} MB`
})

function selectResume(files) {
  if (submitting.value || !files?.length) return
  if (files.length > 1) {
    fileError.value = '一次只能导入一份简历，请重新选择。'
    return
  }

  const chosen = files[0]
  const dot = chosen.name.lastIndexOf('.')
  const extension = dot > 0 ? chosen.name.slice(dot + 1).toLowerCase() : ''
  if (!RESUME_TYPES.includes(extension)) {
    fileError.value = `请选择 ${resumeFormats} 格式的简历。`
    return
  }
  if (!chosen.size) {
    fileError.value = '这份文件是空的，请选择有内容的简历。'
    return
  }
  if (chosen.size > MAX_RESUME_MB * MB) {
    fileError.value = `文件超过 ${MAX_RESUME_MB} MB，请选择较小的简历。`
    return
  }

  file.value = chosen
  fileError.value = ''
}

function pickFile(event) {
  selectResume(event.target.files)
  // 清空原生选择器，允许重新选择同一个文件。
  event.target.value = ''
}

async function dismissFileError() {
  fileError.value = ''
  await nextTick()
  chooseButton.value?.focus()
}

function removeResume() {
  file.value = null
  dismissFileError()
}

function startDragging(event) {
  if (!submitting.value && event.dataTransfer?.types.includes('Files')) {
    dragDepth.value += 1
  }
}

function stopDragging() {
  dragDepth.value = Math.max(0, dragDepth.value - 1)
}

function allowDrop(event) {
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = submitting.value ? 'none' : 'copy'
  }
}

function dropResume(event) {
  dragDepth.value = 0
  selectResume(event.dataTransfer?.files)
}

function updateUploadProgress({ loaded, total }) {
  if (stage.value !== 'uploading' || !total) return
  uploadPercent.value = Math.min(100, Math.floor(loaded / total * 100))
  if (uploadPercent.value === 100) stage.value = 'parsing'
}

async function submit() {
  if (submitting.value) return
  error.value = ''

  if (fileError.value) {
    chooseButton.value?.focus()
    return
  }

  if (!form.job_title.trim()) {
    error.value = '请填写岗位名称'
    return
  }

  const resumeText = form.resume_text.trim()
  const resumeFile = file.value
  dragDepth.value = 0
  uploadPercent.value = null
  submitting.value = true
  try {
    stage.value = 'creating'
    const { data: session } = await createSession({
      job_title: form.job_title.trim(),
      jd_text: form.jd_text.trim() || null,
      resume_text: resumeText || null,
    })

    let warn = ''
    if (resumeFile) {
      stage.value = 'uploading'
      try {
        await uploadResume(session.id, resumeFile, updateUploadProgress)
      } catch (err) {
        const fallback = resumeText ? '已保留手动填写的简历要点。' : '可在准备页手动补充简历要点。'
        warn = `简历导入未完成（${errorMessage(err)}）。${fallback}`
      }
    }

    await router.push({
      path: `/app/prepare/${session.id}`,
      query: warn ? { warn } : {},
    })
  } catch (err) {
    error.value = errorMessage(err, '创建面试失败')
  } finally {
    submitting.value = false
    stage.value = ''
  }
}
</script>

<template>
  <section class="panel" aria-labelledby="start-title">
    <header class="head">
      <h1 id="start-title">开始一场模拟面试</h1>
      <p>填写岗位信息，提交后先做匹配分析，再开始面试。</p>
    </header>

    <form class="form" @submit.prevent="submit">
      <label class="field">
        <span class="label">岗位名称 <span class="required">必填</span></span>
        <input v-model="form.job_title" class="input" placeholder="例如：AI Agent 工程师"
          :readonly="submitting" required />
      </label>

      <div class="grid">
        <label class="field">
          <span class="label">岗位描述（JD）</span>
          <textarea v-model="form.jd_text" class="input area" rows="5" maxlength="8000"
            placeholder="粘贴岗位描述，帮助确定本场考察重点" :readonly="submitting" />
        </label>

        <section class="field" aria-labelledby="resume-title">
          <h2 id="resume-title" class="label">简历 <span class="optional">选填</span></h2>

          <div class="upload" :class="{ dragging: dragDepth > 0, selected: file, invalid: fileError }"
            @dragenter.prevent="startDragging" @dragleave="stopDragging"
            @dragover.prevent="allowDrop" @drop.prevent="dropResume">
            <input ref="fileInput" type="file" :accept="resumeAccept" :disabled="submitting"
              hidden @change="pickFile" />

            <div v-if="file && submitting" class="resume-loading">
              <div class="loading-file">
                <p class="file-name" :title="file.name">{{ file.name }}</p>
                <span class="file-meta">{{ fileSize }}</span>
              </div>
              <ol class="load-steps" aria-label="简历处理步骤">
                <li :class="{ current: stage === 'uploading', complete: stage === 'parsing' }">
                  <div class="step-caption">
                    <span v-if="stage === 'parsing'">文件已上传</span>
                    <span v-else>{{ stage === 'uploading' ? '正在上传' : '上传文件' }}</span>
                    <span v-if="stage === 'uploading' && uploadPercent !== null" class="tabular" aria-hidden="true">
                      {{ uploadPercent }}%
                    </span>
                  </div>
                  <div class="load-track"
                    :role="stage === 'uploading' ? 'progressbar' : undefined"
                    :aria-label="stage === 'uploading' ? '上传简历' : undefined"
                    :aria-valuenow="stage === 'uploading' ? uploadPercent : undefined">
                    <span class="load-fill" aria-hidden="true"
                      :class="{ moving: stage === 'uploading' && uploadPercent === null }"
                      :style="{ width: uploadPercent === null ? undefined : `${uploadPercent}%` }" />
                  </div>
                </li>
                <li :class="{ current: stage === 'parsing' }">
                  <p class="step-caption">{{ stage === 'parsing' ? '正在解析' : '解析内容' }}</p>
                  <div class="load-track"
                    :role="stage === 'parsing' ? 'progressbar' : undefined"
                    :aria-label="stage === 'parsing' ? '解析简历' : undefined">
                    <span v-if="stage === 'parsing'" class="load-fill moving" aria-hidden="true" />
                  </div>
                </li>
              </ol>
            </div>

            <template v-else>
              <div class="upload-details" role="status">
                <p v-if="file" class="file-name" :title="file.name">{{ file.name }}</p>
                <p v-else class="file-name">拖放简历到这里</p>
                <p v-if="file" class="file-meta">已选择 · {{ fileSize }}</p>
              </div>
              <p id="resume-formats" class="file-meta">
                {{ resumeFormats }} · 最大 {{ MAX_RESUME_MB }} MB
              </p>
              <div class="upload-actions">
                <button ref="chooseButton" class="file-button" type="button" :disabled="submitting"
                  :aria-describedby="fileError ? 'resume-formats resume-error' : 'resume-formats'"
                  @click="fileInput.click()">
                  {{ file ? '更换文件' : '选择文件' }}
                </button>
                <button v-if="file" class="file-link" type="button" :disabled="submitting" @click="removeResume">
                  移除
                </button>
              </div>
            </template>
          </div>

          <div v-if="fileError" class="file-error">
            <p id="resume-error" role="alert">{{ fileError }}</p>
            <button class="file-link" type="button" @click="dismissFileError">
              {{ file ? '保留当前文件' : '跳过导入' }}
            </button>
          </div>

          <details class="resume-notes">
            <summary>手动填写简历要点</summary>
            <label class="visually-hidden" for="resume-notes">简历要点</label>
            <textarea id="resume-notes" v-model="form.resume_text" class="input area" rows="4" maxlength="8000"
              placeholder="例如：项目经历、负责的工作和结果" :readonly="submitting"
              :aria-describedby="file ? 'resume-notes-hint' : undefined" />
            <p v-if="file" id="resume-notes-hint" class="file-meta">
              优先使用文件内容，解析失败时使用手动填写的要点。
            </p>
          </details>
        </section>
      </div>

      <ul class="chips" aria-label="面试概况">
        <li>考察维度 3 个</li>
        <li>预计 6–8 轮</li>
        <li>约 20 分钟</li>
      </ul>

      <p v-if="error" class="alert" role="alert">{{ error }}</p>

      <footer class="foot">
        <p class="progress" :class="{ 'visually-hidden': stage === 'uploading' || stage === 'parsing' }" role="status">
          <span v-if="stage === 'creating'" class="spinner" aria-hidden="true" />
          {{ stageLabel }}
        </p>
        <button class="primary" type="submit" :disabled="submitting" :aria-busy="submitting || undefined">
          创建并进入准备
        </button>
      </footer>
    </form>
  </section>
</template>

<style scoped>
.panel {
  padding: 32px 32px 26px;
  border: 1px solid rgba(255, 255, 255, .78);
  border-radius: 16px;
  background: var(--grad-panel);
  box-shadow: var(--shadow-panel);
}
.head { margin-bottom: 20px; }
h1 { font-size: 19px; font-weight: 650; line-height: 1.3; }
.head p { margin-top: 6px; color: var(--ink-58); font-size: 13px; }
.form { display: grid; gap: 14px; }
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.field { display: flex; min-width: 0; flex-direction: column; gap: 6px; }
.label { font-size: 13px; font-weight: 550; }
.required, .optional { margin-left: 4px; font-size: 11px; color: var(--ink-58); font-weight: 400; }
.input {
  width: 100%;
  min-height: 40px;
  padding: 8px 12px;
  font-size: 14px;
  background: var(--surface-strong);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-input);
}
.input::placeholder { color: var(--ink-hint); }
.area { line-height: 1.65; resize: vertical; }
.upload {
  min-height: 134px;
  display: grid;
  align-content: center;
  gap: 4px;
  padding: 14px 16px;
  text-align: center;
  background: var(--surface);
  border: 1px dashed var(--control-line);
  border-radius: var(--r-panel);
}
.upload.dragging {
  background: var(--accent-wash);
  border-color: var(--accent);
}
.upload.selected {
  background: var(--surface-strong);
  border-style: solid;
}
.upload.selected.dragging { background: var(--accent-wash); }
.upload.invalid { border-color: var(--danger); }
.upload-details { min-width: 0; }
.file-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 600;
}
.file-meta { color: var(--ink-58); font-size: 12px; }
.resume-loading {
  display: grid;
  gap: 16px;
  text-align: left;
}
.loading-file, .step-caption {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.loading-file .file-meta { flex-shrink: 0; }
.load-steps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.step-caption {
  margin-bottom: 6px;
  color: var(--ink-58);
  font-size: 12px;
}
.load-steps .current .step-caption { color: var(--accent); font-weight: 600; }
.load-steps .complete .step-caption { color: var(--accent); }
.load-track {
  height: 6px;
  overflow: hidden;
  background: var(--accent-wash);
  border-radius: var(--r-pill);
}
.load-fill {
  display: block;
  width: 0;
  height: 100%;
  background: var(--accent);
  border-radius: inherit;
  transition: width .2s ease-out;
}
.load-fill.moving {
  width: 38%;
  animation: sweep 1.3s ease-in-out infinite;
}
@keyframes sweep {
  from { transform: translateX(-100%); }
  to { transform: translateX(265%); }
}
@media (prefers-reduced-motion: reduce) {
  .load-fill.moving { animation: none; }
}
.upload-actions { display: flex; align-items: center; justify-content: center; gap: 6px; margin-top: 4px; }
.file-button, .file-link {
  min-height: 32px;
  padding: 0 10px;
  border-radius: var(--r-btn);
  color: var(--accent);
  font-size: 12px;
  white-space: nowrap;
}
.file-button { background: var(--surface-strong); border: 1px solid var(--control-line); font-weight: 600; }
.file-button:hover:not(:disabled), .file-link:hover:not(:disabled) { background: var(--accent-wash); }
.file-button:active:not(:disabled) { background: var(--lilac-surface); }
.file-button:disabled, .file-link:disabled { opacity: .55; cursor: not-allowed; }
.file-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 6px 4px 10px;
  color: var(--danger);
  background: var(--danger-wash);
  border-radius: var(--r-input);
  font-size: 12px;
}
.file-error .file-link { color: inherit; text-decoration: underline; }
.resume-notes summary { width: fit-content; padding-block: 5px; color: var(--accent); font-size: 12px; cursor: pointer; }
.resume-notes textarea { display: block; margin-block: 4px; }
.chips li {
  color: var(--ink-72);
  background: var(--surface);
  border: 1px solid rgba(255, 255, 255, .82);
  border-radius: var(--r-pill);
  font-size: 12px;
}
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chips li { padding: 3px 12px; }
.alert { padding: 8px 10px; font-size: 13px; color: var(--danger); background: var(--danger-wash); border-radius: var(--r-input); }
.foot { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-top: 4px; }
.progress { display: flex; align-items: center; gap: 8px; color: var(--ink-72); font-size: 13px; }
.spinner {
  width: 13px;
  height: 13px;
  border: 2px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
  animation: spin .8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
.primary { min-height: 40px; margin-left: auto; padding: 0 18px; color: #fff; background: var(--action); border-radius: var(--r-btn); font-size: 13px; font-weight: 550; }
.primary:hover:not(:disabled) { background: var(--action-hover); }
.primary:disabled { opacity: .55; cursor: not-allowed; }
</style>
