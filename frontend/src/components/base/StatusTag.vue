<script setup>
defineProps({
  tone: { type: String, default: 'progress' }, // done | progress | error | warn
  text: { type: String, default: '' },
})
</script>

<template>
  <span :class="['tag', `tag-${tone}`]">
    <slot>{{ text }}</slot>
  </span>
</template>

<style scoped>
.tag {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  font-size: 11px;
  line-height: 1;
  white-space: nowrap;
}

/* 完成状态使用品牌强调色 */
.tag-done {
  color: var(--accent);
  background: var(--accent-wash);
}

.tag-progress {
  color: var(--ink-58);
  background: rgba(42, 36, 56, .06);
}

.tag-error {
  color: var(--danger);
  background: rgba(154, 68, 72, .10);
}

.tag-warn {
  color: var(--warn);
  background: rgba(138, 106, 47, .12);
}
</style>
