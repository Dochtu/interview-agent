<script setup>
import { computed, ref } from 'vue'

import { backend, checkBackend } from '../../api/client'

const retrying = ref(false)
const visible = computed(() => backend.state === 'down')

async function retry() {
  if (retrying.value) return
  retrying.value = true
  try {
    await checkBackend()
  } finally {
    retrying.value = false
  }
}
</script>

<template>
  <Transition name="backend-notice">
    <div v-if="visible" class="banner" role="alert" aria-live="polite">
      <span class="mark" aria-hidden="true">!</span>

      <div class="body">
        <p class="title">未连接到后端服务</p>
        <p class="desc">
          前端已启动，但 <code>127.0.0.1:8001</code> 没有响应，登录、注册与面试功能暂不可用。
          <span v-if="backend.reason" class="reason">诊断：{{ backend.reason }}</span>
        </p>
        <p class="cmd">
          在 <code>G:\AgentWork\backend</code> 下执行：
          <code class="line">.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001</code>
        </p>
        <p class="auto">后端启动后每 10 秒自动重连，本提示会自动消失。</p>
      </div>

      <button class="retry" type="button" :disabled="retrying" @click="retry">
        {{ retrying ? '检测中…' : '重试连接' }}
      </button>
    </div>
  </Transition>
</template>

<style scoped>
.banner {
  position: fixed;
  top: 14px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 9999;
  box-sizing: border-box;
  width: min(620px, calc(100vw - 32px));
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 16px;
  border: 1px solid #e6c9c9;
  border-radius: var(--r-card);
  background: #fffaf9;
  box-shadow: 0 18px 44px -22px rgba(122, 62, 66, .5);
  color: var(--ink);
}

.mark {
  flex: 0 0 22px;
  width: 22px;
  height: 22px;
  margin-top: 1px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--danger);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
}

.body { flex: 1; min-width: 0; }

.title { font-size: 13px; font-weight: 600; color: var(--danger); }

.desc {
  margin-top: 5px;
  font-size: 11px;
  line-height: 1.7;
  color: var(--ink-72);
}

.reason { display: block; margin-top: 3px; color: var(--danger); }

.cmd {
  margin-top: 9px;
  padding: 8px 10px;
  font-size: 10px;
  line-height: 1.7;
  color: var(--ink-72);
  background: var(--danger-wash);
  border-radius: var(--r-input);
}

.line {
  display: block;
  margin-top: 4px;
  white-space: normal;
  word-break: break-all;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  color: var(--ink);
}

code { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }

.auto { margin-top: 7px; font-size: 10px; color: var(--ink-40); }

.retry {
  flex: 0 0 auto;
  align-self: center;
  height: 30px;
  padding: 0 12px;
  font-size: 11px;
  color: #fff;
  background: var(--danger);
  border: none;
  border-radius: var(--r-btn);
  white-space: nowrap;
  transition: opacity .15s;
}

.retry:hover:not(:disabled) { opacity: .86; }
.retry:disabled { opacity: .55; cursor: not-allowed; }

.backend-notice-enter-active, .backend-notice-leave-active { transition: opacity .2s, transform .2s; }
.backend-notice-enter-from, .backend-notice-leave-to { opacity: 0; transform: translate(-50%, -8px); }

@media (max-width: 640px) {
  .banner { flex-wrap: wrap; }
  .retry { margin-left: 34px; }
}
</style>
