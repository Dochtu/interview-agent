<script setup>
import InterviewerIdentity from './InterviewerIdentity.vue'

defineProps({
  entries: { type: Array, default: () => [] },
  pending: { type: String, default: '' },
})
</script>

<template>
  <ul v-if="entries.length || pending" class="thread" aria-label="题意澄清">
    <li v-for="(entry, index) in entries" :key="index" class="exchange">
      <div class="bubble candidate">
        <p class="speaker">你</p>
        <p>{{ entry.request_text }}</p>
      </div>
      <div class="bubble agent">
        <InterviewerIdentity compact />
        <p class="explanation">{{ entry.explanation }}</p>
        <ol>
          <li v-for="(part, partIndex) in entry.parts" :key="partIndex">{{ part }}</li>
        </ol>
      </div>
    </li>
    <li v-if="pending" class="exchange">
      <div class="bubble candidate">
        <p class="speaker">你</p>
        <p>{{ pending }}</p>
      </div>
      <p class="waiting" role="status">面试官正在整理说明…</p>
    </li>
  </ul>
</template>

<style scoped>
.thread, .exchange { display: grid; gap: 10px; }
.thread { margin-top: 16px; }
.bubble {
  max-width: 88%;
  padding: 10px 14px;
  border-radius: var(--r-panel);
  font-size: 14px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.bubble p { white-space: pre-wrap; }
.speaker { margin-bottom: 3px; color: var(--accent); font-size: 12px; font-weight: 600; }
.candidate { justify-self: end; background: var(--accent-wash); }
.agent { justify-self: start; background: var(--lilac-surface); }
.explanation { margin-top: 6px; }
.agent ol { margin-top: 6px; padding-left: 1.3em; list-style: decimal; }
.agent li + li { margin-top: 4px; }
.waiting { color: var(--ink-58); font-size: 13px; }
</style>
